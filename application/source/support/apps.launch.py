"""Application-only launch for the separate container; never starts hardware drivers."""
import os
from pathlib import Path
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    root=Path(__file__).resolve().parents[1]
    output=Path(os.environ['PIPER_RUN_OUTPUT'])
    actions=[]
    fast = os.environ.get('PIPER_FAST_GAME') == '1'
    speed = {'velocity_scaling': .45, 'acceleration_scaling': .40,
             'cartesian_speed': .032} if fast else {}
    for executable,port,folder in [('localization_gui','18880','workbench'),('canvas_gui','18881','canvas')]:
        arguments=['--host','0.0.0.0','--port',port,'--output',str(output/folder)]
        if executable=='canvas_gui' and os.environ.get('PIPER_WITH_VISION')=='1':
            arguments+=['--preview-weights',os.environ.get('PIPER_MODEL_PATH', '/opt/models/xo_newest.pt')]
        if executable=='canvas_gui' and os.environ.get('PIPER_FAST_GAME')=='1':
            arguments+=['--fast-game']
        # HTTP services intentionally bind loopback only unless container networking is selected.
        # These arguments are checked against their CLI during container acceptance.
        actions.append(Node(package='tictactoe_gui',executable=executable,output='screen',
            arguments=arguments,parameters=[str(root/'app/tictactoe_motion/config/common.yaml'),
             str(root/'app/tictactoe_motion/config/sim.yaml'),
             {'poses_file':str(output/folder/'poses_sim.json'),'state_log_period':0.,'use_sim_time':True}, speed]))
    return LaunchDescription(actions)
