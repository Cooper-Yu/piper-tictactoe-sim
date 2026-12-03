"""Persist user-recorded TF/feedback calibration; never reads simulation scene truth."""
import copy
import json
import math
import threading
from datetime import datetime, timezone
from pathlib import Path
import yaml

LOCK=threading.Lock()


def load(session):
    path=session.output/'calibration.json'
    return json.loads(path.read_text()) if path.exists() else dict(schema=1,corners={},height=None)


def update(session,request):
    with LOCK:
        data=load(session)
        action=request.get('action')
        state=session.status()
        if action in ('height','corner'):
            if state.get('busy') or not state.get('fresh') or not state.get('stationary') or not state.get('pose'):
                raise ValueError('Record only while stationary with fresh robot feedback')
            pose=copy.deepcopy(state['pose'])
            if not all(math.isfinite(pose[k]) for k in ['x','y','z']):
                raise ValueError('Invalid current pose')
            # q and -q represent the same desired down-facing orientation.
            q = pose.get('quaternion', [])
            if len(q) != 4 or not all(math.isfinite(v) for v in q) or abs(q[1]) < math.cos(.03/2):
                raise ValueError('Record with the stylus pointing vertically down')
            if action=='height':
                data['height']=pose['z']
            else:
                name=request.get('name')
                if name not in ('TL','TR','BR','BL'):
                    raise ValueError('Corner must be TL/TR/BR/BL')
                data['corners'][name]=pose
            data['recorded_at']=datetime.now(timezone.utc).isoformat()
            data['saved'] = False
        elif action=='camera':
            quad=request.get('quad', [])
            if (len(quad)!=4 or any(len(p)!=2 or not all(isinstance(v,(int,float)) and
                    not isinstance(v,bool) and math.isfinite(v) and 0<=v<=1 for v in p) for p in quad)):
                raise ValueError('Select four normalized RGB corners TL, TR, BR, BL')
            turns=[]
            for i in range(4):
                a,b,c=quad[i],quad[(i+1)%4],quad[(i+2)%4]
                turns.append((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]))
            if not all(v>.0001 for v in turns):
                raise ValueError('RGB corners must form a clockwise convex quadrilateral')
            data['camera_quad']=quad
            destination=Path(__import__('os').environ.get('PIPER_CAMERA_CALIBRATION',
                             str(session.output/'camera-calibration.json')))
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary=destination.with_suffix('.tmp')
            temporary.write_text(json.dumps(dict(quad=quad, source='USER_RGB_SELECTION')))
            temporary.replace(destination)
        elif action=='save':
            if set(data['corners'])!={'TL','TR','BR','BL'} or data['height'] is None:
                raise ValueError('Record height and all four corners first')
            corners=[data['corners'][n] for n in ['TL','TR','BR','BL']]
            height=data['height']
            if any(abs(p['z']-height)>.001 for p in corners):
                raise ValueError('Record each corner at the chosen drawing height')
            tl,tr,br,bl=corners
            if not (tl['x']>tr['x'] and bl['x']>br['x'] and bl['y']>tl['y'] and br['y']>tr['y']):
                raise ValueError('Use real-style screen axes: TL high-X low-Y, then TR, BR, BL')
            x0=sum(p['x'] for p in [tr,br])/2
            x1=sum(p['x'] for p in [tl,bl])/2
            y0=sum(p['y'] for p in [tl,tr])/2
            y1=sum(p['y'] for p in [br,bl])/2
            expected=[[x1,y0],[x0,y0],[x0,y1],[x1,y1]]
            if any(math.dist([p['x'],p['y']],e)>.001 for p,e in zip(corners,expected)):
                raise ValueError('This adapter requires an axis-aligned rectangle within 1 mm')
            if not .02<x1-x0<.4 or not .02<y1-y0<.4 or not .20<=height<=.30:
                raise ValueError('Calibration extent or height outside accepted range')
            profile=dict(environment='sim',frame_id='base_link',canvas_axes='negative_x_positive_y',
                         geometry_status='USER_RECORDED_FROM_FRESH_FEEDBACK',
                         safe_corners=[[*xy,height] for xy in expected],grid_spacing_m=.0005,
                         drawing_link6_z_m=height,hover_link6_z_m=height+.01,
                         required_orientation_xyzw=[0.,1.,0.,0.],orientation_tolerance_rad=.03,
                         max_velocity_scaling=.3,travel_velocity_scaling=.3,pen_vertical_velocity_scaling=.3,
                         calibration_axes_note='Screen negative-X / positive-Y; no camera extrinsics used')
            exported=session.output/'calibration-profile.yaml'
            temporary=exported.with_suffix('.tmp')
            temporary.write_text(yaml.safe_dump(profile,sort_keys=False))
            temporary.replace(exported)
            data['profile_file']=str(session.output/'calibration-profile.yaml')
            data['saved']=True
        else:
            raise ValueError('Action must be height, corner or save')
        path=session.output/'calibration.json'
        temporary=path.with_suffix('.tmp')
        temporary.write_text(json.dumps(data,indent=2))
        temporary.replace(path)
        return data
