"""Fortress contact renderer adapter. It never paints from requested trajectories."""
import math
import os
import subprocess


def verify_scene(profile):
    if os.environ.get('ROS_DOMAIN_ID') not in ('188','189') or not os.environ.get('IGN_PARTITION','').startswith('piper-'):
        raise RuntimeError('Independent simulation isolation is not configured')
    result=subprocess.run(['ign','topic','-l'],capture_output=True,text=True,timeout=5,check=True)
    topics=set(result.stdout.split())
    if not {'/piper_sim/camera/image','/piper_sim/tool_state'} <= topics:
        raise RuntimeError('Fortress sensors/plugin unavailable in this partition')
    return {'backend':'gazebo_fortress','geometry_source':profile['geometry_status']}


class ContactBoard:
    def __init__(self,client,profile,output,result,**options):
        self.profile=profile

    def paint(self,samples):
        # The actual Gazebo nib-contact plugin owns ink. This callback only validates
        # that the caller supplied execution feedback rather than injecting visuals.
        if not samples:
            raise RuntimeError('No executed feedback samples')

    def press_reset(self,samples):
        if not samples:
            return False
        last=samples[-1]['xyz']
        expected=self.profile['reset_center'][:2]+[self.profile['reset_link6_z_m']]
        return math.dist(last,expected)<.001

    def close(self):
        # Leave drawn ink in the world; process exit is not a tablet reset.
        pass
