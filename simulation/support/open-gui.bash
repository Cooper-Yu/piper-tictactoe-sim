#!/usr/bin/env bash
set -eo pipefail
cd /opt/piper-platform
partition_file="$(cat runtime_logs/latest-stack.txt)/partition.txt"
if [[ ! -r "$partition_file" ]]; then
  echo 'Start the simulation server before opening the GUI.' >&2
  exit 2
fi
export IGN_PARTITION="$(cat "$partition_file")"
export LIBGL_ALWAYS_SOFTWARE=1 QT_QPA_PLATFORM=xcb QSG_RENDER_LOOP=basic
export XDG_RUNTIME_DIR="/tmp/piper-gui-${UID}"
mkdir -p "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
exec ign gazebo -g --render-engine-gui ogre2 --gui-config /opt/piper-platform/config/gui-cpu.config
