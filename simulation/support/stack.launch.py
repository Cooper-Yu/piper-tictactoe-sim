"""Original MoveIt/TF/trajectory stack for the isolated Fortress simulation."""
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from launch import LaunchDescription
from launch.actions import ExecuteProcess
from launch_ros.actions import Node

ROOT = Path(__file__).resolve().parents[1]


def parameters():
    scene=json.loads((ROOT/'simulation/generated/scene.json').read_text())
    urdf=(ROOT/'simulation/generated/piper-tool.urdf').read_text()
    robot=ET.fromstring(urdf)
    names={link.get('name') for link in robot.findall('link')}
    # Keep the MIT upstream's arm collision matrix, excluding absent gripper links.
    upstream=ET.parse(ROOT/'vendor/piper_ros/src/piper_moveit/piper_with_gripper_moveit/config/piper.srdf').getroot()
    semantic=ET.Element('robot',name='piper')
    group=ET.SubElement(semantic,'group',name='arm')
    ET.SubElement(group,'chain',base_link='base_link',tip_link='link6')
    for element in upstream.findall('disable_collisions'):
        if element.get('link1') in names and element.get('link2') in names:
            semantic.append(element)
    ET.SubElement(semantic,'disable_collisions',link1='link6',link2='pen_tip',reason='Adjacent')
    joints=[f'joint{i}' for i in range(1,7)]
    clear=scene['clear_joints']
    side=list(clear)
    side[0]=.9
    for name,values in [('zero',[0.]*6),('clear',clear),('clear2',side)]:
        state=ET.SubElement(semantic,'group_state',name=name,group='arm')
        for joint,value in zip(joints,values):
            ET.SubElement(state,'joint',name=joint,value=str(value))
    limits={joint:dict(has_velocity_limits=True,max_velocity=.6,
                       has_acceleration_limits=True,max_acceleration=.8) for joint in joints}
    return dict(robot_description=urdf,
                robot_description_semantic=ET.tostring(semantic,encoding='unicode'),
                robot_description_kinematics={'arm':{'kinematics_solver':'kdl_kinematics_plugin/KDLKinematicsPlugin',
                  'kinematics_solver_search_resolution':.005,'kinematics_solver_timeout':.2}},
                robot_description_planning={'joint_limits':limits},
                planning_pipelines=['ompl'],default_planning_pipeline='ompl',
                ompl={'planning_plugin':'ompl_interface/OMPLPlanner',
                      'request_adapters':'default_planner_request_adapters/AddTimeOptimalParameterization '
                       'default_planner_request_adapters/FixWorkspaceBounds '
                       'default_planner_request_adapters/FixStartStateBounds '
                       'default_planner_request_adapters/FixStartStateCollision '
                       'default_planner_request_adapters/FixStartStatePathConstraints',
                      'start_state_max_bounds_error':.1,
                      'planner_configs':{'RRTConnect':{'type':'geometric::RRTConnect','range':0.0}},
                      'arm':{'planner_configs':['RRTConnect'],'longest_valid_segment_fraction':.005}},
                moveit_controller_manager='moveit_simple_controller_manager/MoveItSimpleControllerManager',
                moveit_manage_controllers=False,
                moveit_simple_controller_manager={'controller_names':['arm_controller'],
                  'arm_controller':{'type':'FollowJointTrajectory','action_ns':'follow_joint_trajectory',
                                    'default':True,'joints':joints}},
                trajectory_execution={'allowed_execution_duration_scaling':6.0,
                                      'allowed_goal_duration_margin':8.0,'allowed_start_tolerance':.01},
                publish_robot_description=True,publish_robot_description_semantic=True,
                publish_planning_scene=True,publish_geometry_updates=True,
                publish_state_updates=True,publish_transforms_updates=True,use_sim_time=True)


def generate_launch_description():
    config=parameters()
    actions=[
        Node(package='robot_state_publisher',executable='robot_state_publisher',
             parameters=[{'robot_description':config['robot_description'],'use_sim_time':True}],output='log'),
        ExecuteProcess(cmd=[str(ROOT/'build/command_bridge')],output='log'),
        ExecuteProcess(cmd=[sys.executable,str(ROOT/'simulation/trajectory_controller.py'),
                            '--ros-args','-p','use_sim_time:=true'],output='log'),
        Node(package='moveit_ros_move_group',executable='move_group',parameters=[config],output='log')]
    if os.environ.get('PIPER_WITH_APPS')=='1':
        output=Path(os.environ['PIPER_RUN_OUTPUT'])
        common=ROOT/'app/tictactoe_motion/config/common.yaml'
        sim=ROOT/'app/tictactoe_motion/config/sim.yaml'
        for executable,port,folder in [('localization_gui','18880','workbench'),('canvas_gui','18881','canvas')]:
            arguments=['--port',port,'--output',str(output/folder)]
            if executable=='canvas_gui':
                arguments+=['--preview-weights',str(ROOT/'app/tictactoe_perception/models/xo_newest.pt')]
                if os.environ.get('PIPER_FAST_GAME')=='1':
                    arguments+=['--fast-game']
            actions.append(Node(package='tictactoe_gui',executable=executable,output='log',
                                arguments=arguments,parameters=[str(common),str(sim),
                                  {'poses_file':str(output/folder/'poses_sim.json'),
                                   'state_log_period':0.0,'use_sim_time':True}]))
    return LaunchDescription(actions)
