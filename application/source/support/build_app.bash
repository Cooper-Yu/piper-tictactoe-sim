#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
source /opt/ros/humble/setup.bash
colcon --log-base runtime_logs/colcon build --base-paths app \
  --build-base app_build --install-base app_install --executor sequential
