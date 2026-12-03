"""Bounded simulation trajectories; drawing coordinates are fixtures, not application calibration."""
import argparse
import json
import math
import numpy as np
from kinematics import Arm, ROOT


def strokes(pattern,x,y):
    if pattern=='lines':
        return [[[x-.02,y-.018],[x+.02,y-.018]],[[x+.02,y+.018],[x-.02,y+.018]]]
    if pattern=='x':
        return [[[x-.018,y-.018],[x+.018,y+.018]],[[x-.018,y+.018],[x+.018,y-.018]]]
    if pattern=='o':
        return [[[x+.018*math.cos(a),y+.018*math.sin(a)] for a in np.linspace(0,2*math.pi,65)]]
    if pattern=='handwriting':
        paths=[[[x-.025,y-.02],[x-.025,y+.02]],[[x-.005,y-.02],[x-.005,y+.02]],
                [[x-.025,y],[x-.005,y]],[[x+.015,y-.015],[x+.015,y+.015]],
                [[x+.015,y+.024],[x+.016,y+.024]]]
        return [[[2*x-px,2*y-py] for px,py in path] for path in paths]
    raise ValueError(pattern)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--pattern',choices=['lines','x','o','handwriting'],default='lines')
    parser.add_argument('--reset',action='store_true')
    parser.add_argument('--output',default='demo')
    parser.add_argument('--empirical-scaling',type=float,default=None,
                        help='Optional measured H/V trajectory-error replay; lines only')
    args=parser.parse_args()
    if args.empirical_scaling is not None and args.pattern!='lines':
        parser.error('Empirical replay is bounded to straight-line evidence')
    if not args.output.replace('-','').isalnum():
        raise ValueError('Output must be a simple name')
    arm=Arm()
    scene=json.loads((ROOT/'simulation/generated/scene.json').read_text())
    b=scene['board']
    q=np.array(scene['initial_joints'])
    position=arm.fk(q)[:3,3]
    rows=[q.copy() for _ in range(40)]
    clear = np.array(scene['clear_joints'])
    # A bounded smooth joint-space intro preserves zero startup without an
    # instantaneous orientation jump into the downward drawing fixture.
    count = max(1, math.ceil(1.875 * float(np.max(np.abs(clear-q))) / .3 / .05))
    for step in range(1, count+1):
        t = step/count
        blend = 10*t**3-15*t**4+6*t**5
        rows.append(q+(clear-q)*blend)
    q = clear.copy()
    position = arm.fk(q)[:3,3]
    stages=[]

    def move(goal,speed,name):
        nonlocal q,position
        goal=np.array(goal)
        begin=len(rows)
        count=max(5,math.ceil(np.linalg.norm(goal-position)/speed/.05))
        for index in range(1,count+1):
            xyz=position+(goal-position)*index/count
            if args.empirical_scaling is not None and name.endswith('_draw'):
                from empirical import residual
                axis=int(abs(goal[1]-position[1])>abs(goal[0]-position[0]))
                xyz=xyz+residual(args.empirical_scaling,axis,index/count)
            q=arm.ik(xyz,q)
            rows.append(q.copy())
        stages.append(dict(name=name,start_sample=begin,end_sample=len(rows),target_link6=goal.tolist()))
        position=goal

    x,y=b['center_x'],b['center_y']
    up,down=b['hover_link6_z'],b['drawing_link6_z']
    paths=strokes(args.pattern,x,y)
    if args.empirical_scaling is not None:
        # Same directions and near-full lengths as the original LR/TB experiments.
        paths=[[[x+b['width']/2-.003,y],[x-b['width']/2+.003,y]],
               [[x,y-b['height']/2+.003],[x,y+b['height']/2-.003]]]
    for index,path in enumerate(paths,1):
        move([*path[0],up],.02,f'{index}_approach')
        move([*path[0],down],.008,f'{index}_lower')
        rows.extend([q.copy() for _ in range(10)])
        for point in path[1:]:
            move([*point,down],.008,f'{index}_draw')
        rows.extend([q.copy() for _ in range(10)])
        move([*path[-1],up],.008,f'{index}_lift')
    if args.reset:
        rx,ry,rz=b['reset_xyz']
        move([rx,ry,up],.02,'reset_approach')
        move([rx,ry,rz+b['tip_offset']],.005,'reset_press')
        rows.extend([q.copy() for _ in range(20)])
        move([rx,ry,up],.008,'reset_lift')
    move([x,y,up],.02,'park_center')
    side=q.copy()
    side[0]=.9
    for step in range(1,81):
        rows.append(q+(side-q)*step/80)
    rows.extend([side.copy() for _ in range(40)])
    out=ROOT/'simulation/generated'
    np.savetxt(out/f'{args.output}-joints.txt',rows,fmt='%.9f')
    (out/f'{args.output}-stages.json').write_text(json.dumps(stages,indent=2))
    print(json.dumps(dict(pattern=args.pattern,reset=args.reset,samples=len(rows),
                         wall_duration_s=len(rows)*.05,
                         max_joint_step_rad=float(np.max(np.abs(np.diff(rows,axis=0)))))))


if __name__=='__main__':
    main()
