"""Simulation motion driver and isolated Gazebo preflight."""

import json
import os
import time
from pathlib import Path

import rclpy

from tictactoe_driver.motion_driver import MotionDriver
from tictactoe_motion.basic_motion.motion_primitives import JointExcursionError as JointExcursionError


class SimulationDriver(MotionDriver):
    """! @brief Require an isolated simulation graph before running motion."""

    def __init__(self, output, install_signal_handlers=True, client_name='simulation_acceptance'):
        super().__init__(output, install_signal_handlers, client_name=client_name)

    def named(self, name):
        if os.environ.get('PIPER_PLATFORM_SIM') == '1':
            self.check_motion_guard()
            self.until(self.node.feedback_is_fresh, 5)
            target,_=self.named_target(name)
            state=self.node.current_joint_state
            current=dict(zip(state.name,state.position))
            if target and all(joint in current and abs(current[joint]-value)<=
                              min(.00005,self.node.settings['return_joint_tolerance'])
                              for joint,value in target.items()):
                return dict(passed=True,skipped=True,reason='Already at named target with fresh feedback')
        return super().named(name)

    def preflight(self):
        assert os.environ.get('ROS_LOCALHOST_ONLY') == '1'
        assert self.recording.environment == 'sim'
        assert self.node.get_parameter('use_sim_time').value
        assert self.recording.recorder.poses_file.resolve().is_relative_to(self.output)
        self.until(lambda: self.node.feedback_is_fresh() and self.node.tf_buffer.can_transform(
            'base_link', 'link6', rclpy.time.Time()), 45)
        if os.environ.get('PIPER_PLATFORM_SIM') == '1':
            # Independent Fortress adapter: do not pretend this is a Classic controller_manager.
            from control_msgs.action import FollowJointTrajectory
            from rclpy.action import ActionClient
            assert os.environ.get('ROS_DOMAIN_ID') in ('188','189')
            self.until(lambda: {'move_group','piper_sim_trajectory_controller','piper_sim_commands'} <=
                       {name for name,_ in self.client.get_node_names_and_namespaces()},20)
            names={name for name,_ in self.client.get_node_names_and_namespaces()}
            assert not any('zenoh' in name or 'piper_ctrl' in name for name in names)
            action=ActionClient(self.client,FollowJointTrajectory,'/arm_controller/follow_joint_trajectory')
            self.until(action.server_is_ready,10)
            action.destroy()
            return {'arm_controller':'active_simulation_adapter','backend':'gazebo_fortress'}
        self.until(lambda: {'gazebo', 'move_group'}.issubset(
            {name for name, _ in self.client.get_node_names_and_namespaces()}), 15)
        names = {name for name, _ in self.client.get_node_names_and_namespaces()}
        assert 'gazebo' in names and 'move_group' in names, names
        assert not any('zenoh' in n or 'piper_ctrl' in n for n in names), names
        from controller_manager_msgs.srv import ListControllers
        service = self.client.create_client(ListControllers, '/controller_manager/list_controllers')
        self.until(service.service_is_ready)
        deadline = time.monotonic() + 30.0
        while True:
            response = self.result(service.call_async(ListControllers.Request()))
            states = {controller.name: controller.state for controller in response.controller}
            if states.get('arm_controller') == 'active':
                return states
            assert time.monotonic() < deadline, ('arm controller activation timed out', states)
            pause = time.monotonic() + 0.2
            self.until(lambda: time.monotonic() >= pause, 1.0)

def write_report(path, report):
    Path(path).write_text(json.dumps(report, indent=2), encoding='utf-8')
