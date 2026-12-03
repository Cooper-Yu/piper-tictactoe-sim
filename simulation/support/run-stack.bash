#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
source /opt/ros/humble/setup.bash
if [[ -f app_install/setup.bash ]]; then source app_install/setup.bash; fi
set -u
duration="${1:-0}"
[[ "$duration" =~ ^[0-9]+$ ]] && (( duration==0 || (duration>=30 && duration<=1800) )) || exit 2
run="stack-$(date -u +%Y%m%dT%H%M%SZ)-$$"
logs="$PWD/runtime_logs/$run"
mkdir -p "$logs"
export IGN_PARTITION="${IGN_PARTITION:-piper-$run}"
export IGN_GAZEBO_SYSTEM_PLUGIN_PATH="$PWD/build"
export IGN_GAZEBO_RESOURCE_PATH="$PWD/vendor/piper_ros/src/piper_description"
export LP_NUM_THREADS=2 OMP_NUM_THREADS=2
source support/configure-render.bash
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-188}" ROS_LOCALHOST_ONLY=1
export ROS_LOG_DIR="$logs/ros"
export PIPER_PLATFORM_SIM=1
export PIPER_PLATFORM_ROOT="$PWD"
export PIPER_RUN_OUTPUT="$logs"
export PIPER_CAMERA_CALIBRATION="${PIPER_CAMERA_CALIBRATION:-$PWD/runtime_logs/calibration/camera.json}"
export PIPER_WITH_APPS="${PIPER_WITH_APPS:-1}"
pids=()
launcher=''
cleanup() {
  # Let ROS launch relay one signal; signaling its whole group duplicates SIGINT.
  if [[ -n "$launcher" ]]; then kill -INT "$launcher" 2>/dev/null || true; fi
  sleep 4
  for pid in "${pids[@]}"; do
    [[ "$pid" == "$launcher" ]] || kill -INT -- "-$pid" 2>/dev/null || true
  done
  sleep 2
  for pid in "${pids[@]}"; do kill -TERM -- "-$pid" 2>/dev/null || true; done
  sleep 1
  for pid in "${pids[@]}"; do kill -KILL -- "-$pid" 2>/dev/null || true; done
}
trap cleanup EXIT
printf '%s\n' "$logs" > runtime_logs/latest-stack.txt
printf '%s\n' "$IGN_PARTITION" > "$logs/partition.txt"
setsid timeout --signal=INT --kill-after=8 "$duration" ign gazebo "${render_args[@]}" "$render_world" > "$logs/gazebo.log" 2>&1 &
server=$!
pids+=("$server")
setsid build/observe "$logs" "$duration" > "$logs/observer.log" 2>&1 &
pids+=("$!")
setsid ros2 run ros_gz_bridge parameter_bridge \
  '/piper_sim/camera/image@sensor_msgs/msg/Image[ignition.msgs.Image' \
  '/piper_sim/joint_states@sensor_msgs/msg/JointState[ignition.msgs.Model' \
  '/clock@rosgraph_msgs/msg/Clock[ignition.msgs.Clock' \
  --ros-args -r /piper_sim/camera/image:=/camera1/image_raw \
  -r /piper_sim/joint_states:=/joint_states > "$logs/bridge.log" 2>&1 &
pids+=("$!")
setsid ros2 launch "$PWD/support/stack.launch.py" > "$logs/stack.log" 2>&1 &
launcher=$!
pids+=("$launcher")
sleep 6
python3 support/scene_obstacles.py > "$logs/planning-scene.json" 2> "$logs/scene-errors.log"
if (( duration == 0 )); then session="unlimited (stop with docker stop)"; else session="${duration} seconds"; fi
echo "SIMULATION-ONLY stack; domain${ROS_DOMAIN_ID}; session: $session; $logs"
wait "$server"
