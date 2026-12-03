#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/humble/setup.bash
timeout 6 ros2 topic echo /joint_states sensor_msgs/msg/JointState --once > /dev/null
