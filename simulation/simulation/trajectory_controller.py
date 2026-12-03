"""Simulation-only FollowJointTrajectory adapter with real Gazebo feedback and cancellation."""
import math
import threading
import time

import numpy as np
import rclpy
from control_msgs.action import FollowJointTrajectory
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray, String

NAMES = [f'joint{i}' for i in range(1, 7)]
LOWER = np.array([-2.618, 0, -2.967, -1.745, -1.22, -2.0944])
UPPER = np.array([2.618, 3.14, 0, 1.745, 1.22, 2.0944])


def seconds(duration):
    return duration.sec + duration.nanosec*1e-9


def interpolate(a, b, elapsed):
    """Match ROS trajectory linear/cubic/quintic position interpolation."""
    total = seconds(b.time_from_start)-seconds(a.time_from_start)
    t = min(total, max(0., elapsed-seconds(a.time_from_start)))
    p0, p1 = np.array(a.positions), np.array(b.positions)
    if not a.velocities or not b.velocities:
        return p0+(p1-p0)*t/total
    v0, v1 = np.array(a.velocities), np.array(b.velocities)
    if not a.accelerations or not b.accelerations:
        delta = p1-p0
        return p0+v0*t+(3*delta/total**2-(2*v0+v1)/total)*t**2+(
            -2*delta/total**3+(v0+v1)/total**2)*t**3
    a0, a1 = np.array(a.accelerations), np.array(b.accelerations)
    matrix = np.array([[total**3,total**4,total**5],
                       [3*total**2,4*total**3,5*total**4],
                       [6*total,12*total**2,20*total**3]])
    coefficients = np.linalg.solve(matrix,np.array([p1-p0-v0*total-.5*a0*total**2,
                                                    v1-v0-a0*total,a1-a0]))
    return p0+v0*t+.5*a0*t*t+sum(coefficients[i]*t**(i+3) for i in range(3))


class Controller(Node):
    def __init__(self):
        super().__init__('piper_sim_trajectory_controller')
        self.declare_parameter('simulation_backend', 'gazebo_fortress')
        self.group = ReentrantCallbackGroup()
        self.lock = threading.Lock()
        self.actual = None
        self.received = 0.
        self.busy = False
        self.stop = threading.Event()
        self.publisher = self.create_publisher(Float64MultiArray, '/piper_sim/joint_targets', 10)
        self.states = self.create_subscription(JointState,'/joint_states',self.state,
                                                qos_profile_sensor_data,callback_group=self.group)
        self.events = self.create_subscription(String,'/trajectory_execution_event',self.event,10,
                                                callback_group=self.group)
        self.action = ActionServer(self,FollowJointTrajectory,'/arm_controller/follow_joint_trajectory',
                                   execute_callback=self.execute,goal_callback=self.goal,
                                   cancel_callback=self.cancel,callback_group=self.group)

    def state(self, message):
        if not set(NAMES).issubset(message.name):
            return
        values = np.array([message.position[message.name.index(name)] for name in NAMES])
        if np.all(np.isfinite(values)):
            with self.lock:
                self.actual, self.received = values, time.monotonic()

    def event(self, message):
        if message.data == 'stop':
            self.stop.set()
            self.hold()

    def hold(self):
        with self.lock:
            values = None if self.actual is None else self.actual.copy()
        if values is not None:
            self.publish(values)

    def publish(self, values):
        if not np.all(np.isfinite(values)) or np.any(values<LOWER) or np.any(values>UPPER):
            raise ValueError('Simulation command outside URDF limits')
        self.publisher.publish(Float64MultiArray(data=values.tolist()))

    def goal(self, request):
        def reject(reason):
            self.get_logger().warning('Trajectory rejected: '+reason)
            return GoalResponse.REJECT

        trajectory = request.trajectory
        if set(trajectory.joint_names) != set(NAMES) or len(trajectory.joint_names) != 6:
            return GoalResponse.REJECT
        if not 1 <= len(trajectory.points) <= 15000:
            return reject('point count outside 1..15000')
        times = [seconds(point.time_from_start) for point in trajectory.points]
        zero_hold = all(t == 0 for t in times)
        if (times[0] < 0 or times[-1]>300 or
                (not zero_hold and (len(times)<2 or any(b<=a for a,b in zip(times,times[1:]))))):
            return reject('trajectory times must increase unless a verified zero-duration hold')
        order = [trajectory.joint_names.index(name) for name in NAMES]
        for point in trajectory.points:
            if len(point.positions)!=6 or any(len(getattr(point,k)) not in (0,6)
                                               for k in ('velocities','accelerations')):
                return GoalResponse.REJECT
            if any(not math.isfinite(value) for key in ('velocities','accelerations')
                   for value in getattr(point, key)):
                return GoalResponse.REJECT
            values=np.array(point.positions)[order]
            if not np.all(np.isfinite(values)) or np.any(values<LOWER) or np.any(values>UPPER):
                return GoalResponse.REJECT
        with self.lock:
            if self.busy or self.actual is None or time.monotonic()-self.received>1.:
                return GoalResponse.REJECT
            if np.max(np.abs(np.array(trajectory.points[0].positions)[order]-self.actual))>.05:
                return GoalResponse.REJECT
            if zero_hold:
                for point in trajectory.points:
                    if (np.max(np.abs(np.array(point.positions)[order]-self.actual))>5e-5
                            or any(abs(v)>1e-9 for v in (*point.velocities,*point.accelerations))):
                        return reject('zero-duration goal is not a stationary hold')
            self.busy=True
        self.stop.clear()
        return GoalResponse.ACCEPT

    def cancel(self, _handle):
        self.stop.set()
        self.hold()
        return CancelResponse.ACCEPT

    def execute(self, handle):
        result = FollowJointTrajectory.Result()
        points = handle.request.trajectory.points
        order = [handle.request.trajectory.joint_names.index(name) for name in NAMES]
        start = self.get_clock().now().nanoseconds*1e-9
        last_clock, last_progress = start, time.monotonic()
        segment = 0
        try:
            while rclpy.ok():
                now = self.get_clock().now().nanoseconds*1e-9
                if now>last_clock:
                    last_clock,last_progress=now,time.monotonic()
                with self.lock:
                    actual=self.actual.copy()
                    age=time.monotonic()-self.received
                if handle.is_cancel_requested or self.stop.is_set():
                    self.hold()
                    if handle.is_cancel_requested:
                        handle.canceled()
                    else:
                        handle.abort()
                    result.error_code=result.PATH_TOLERANCE_VIOLATED
                    result.error_string='Simulation trajectory stopped; no recovery move'
                    return result
                if age>1. or time.monotonic()-last_progress>3.:
                    raise RuntimeError('Simulation feedback or clock is stale')
                elapsed=now-start
                if elapsed>=seconds(points[-1].time_from_start):
                    break
                while segment+1<len(points)-1 and seconds(points[segment+1].time_from_start)<elapsed:
                    segment+=1
                desired=interpolate(points[segment],points[segment+1],elapsed)[order]
                self.publish(desired)
                feedback=FollowJointTrajectory.Feedback()
                feedback.header.stamp=self.get_clock().now().to_msg()
                feedback.joint_names=NAMES
                feedback.desired.positions=desired.tolist()
                feedback.actual.positions=actual.tolist()
                feedback.error.positions=(desired-actual).tolist()
                handle.publish_feedback(feedback)
                time.sleep(.01)
            final=np.array(points[-1].positions)[order]
            self.publish(final)
            deadline=time.monotonic()+20
            settle_clock=self.get_clock().now().nanoseconds*1e-9
            settle_previous,settle_progress=settle_clock,time.monotonic()
            while time.monotonic()<deadline:
                if handle.is_cancel_requested or self.stop.is_set():
                    raise RuntimeError('Stopped during settling')
                with self.lock:
                    actual=self.actual.copy()
                    error=float(np.max(np.abs(actual-final)))
                    age=time.monotonic()-self.received
                if age<.5 and error<5e-5:
                    handle.succeed()
                    result.error_code=result.SUCCESSFUL
                    return result
                if age>1.:
                    raise RuntimeError('Joint feedback stale during final hold')
                self.publish(final)
                clock_now=self.get_clock().now().nanoseconds*1e-9
                if clock_now>settle_previous:
                    settle_previous,settle_progress=clock_now,time.monotonic()
                if time.monotonic()-settle_progress>3.:
                    raise RuntimeError('Simulation clock stalled during final hold')
                if clock_now-settle_clock>5.:
                    break
                time.sleep(.05)
            worst=int(np.argmax(np.abs(actual-final)))
            raise RuntimeError(f'Final joint feedback did not settle: {NAMES[worst]} '
                               f'error={error:.9f} rad, age={age:.3f}s, '
                               f'actual={actual[worst]:.9f}, target={final[worst]:.9f}')
        except Exception as error:
            self.hold()
            handle.abort()
            result.error_code=result.GOAL_TOLERANCE_VIOLATED
            result.error_string=str(error)
            return result
        finally:
            with self.lock:
                self.busy=False


def main():
    rclpy.init()
    node=Controller()
    executor=MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt,ExternalShutdownException):
        pass
    finally:
        if rclpy.ok():
            node.hold()
        executor.shutdown(timeout_sec=2.)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__=='__main__':
    main()
