#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
source /opt/ros/humble/setup.bash
source app_install/setup.bash
set -u
# Fail before launching ROS if direct Docker public-port settings are invalid.
python3 -c 'from tictactoe_gui.navigation import public_ports; public_ports()'
export PIPER_PLATFORM_SIM=1 PIPER_PLATFORM_ROOT="$PWD"
export PIPER_CONTAINER=1
export PIPER_RUN_OUTPUT="$PWD/runtime_logs/application"
export PIPER_CAMERA_CALIBRATION="$PWD/runtime_logs/calibration/camera.json"
mkdir -p "$PIPER_RUN_OUTPUT"
exec ros2 launch "$PWD/support/apps.launch.py"
