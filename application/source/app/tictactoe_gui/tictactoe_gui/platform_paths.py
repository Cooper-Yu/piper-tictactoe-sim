"""Split only pre-execution joint-excursion rejections, retaining nib contact."""
import copy


def execute(driver, renderer, original, poses, speed, depth=0):
    result=original(poses,excursion_limit=.75,speed=speed,allow_plan_retry=True)
    if result is not None:
        renderer.paint(driver.results[-1]['samples'])
        return result
    reason=(driver.node.cartesian_planner.last_report or {}).get('reason','')
    if not reason.startswith('Joint excursion ') or depth>=8 or len(poses)<2:
        raise RuntimeError('Contact path rejected before execution: '+reason)
    if len(poses)==2:
        middle=copy.deepcopy(poses[0])
        for axis in ('x','y','z'):
            setattr(middle.position,axis,(getattr(poses[0].position,axis)+getattr(poses[1].position,axis))/2)
        parts=[[poses[0],middle],[middle,poses[1]]]
    else:
        middle=len(poses)//2
        parts=[poses[:middle+1],poses[middle:]]
    print('CONTACT_PATH_SPLIT pre_execution_only',reason,flush=True)
    results=[execute(driver,renderer,original,part,speed,depth+1) for part in parts]
    return dict(passed=all(r.get('passed') is True for r in results),segments=results)
