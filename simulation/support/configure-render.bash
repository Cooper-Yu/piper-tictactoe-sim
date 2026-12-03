# Sourced by the independent stack after its log directory is created.
# Software remains the portable default. WSLg mode must prove real hardware use.
render_args=(-s -r --headless-rendering)
render_world=simulation/generated/drawing_lab.sdf
case "${PIPER_RENDER_BACKEND:-software}" in
  software)
    export LIBGL_ALWAYS_SOFTWARE=1
    ;;
  software-ogre1)
    [[ -S /tmp/.X11-unix/X0 ]] || { echo 'Ogre1 X11 socket missing'; exit 2; }
    export LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=x11 DISPLAY="${DISPLAY:-:0}"
    python3 support/probe-egl.py > "$logs/render-context.json"
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); assert not r["hardware"] and r["pixel_passed"], r' "$logs/render-context.json"
    sed 's|<render_engine>ogre2</render_engine>|<render_engine>ogre</render_engine>|' \
      simulation/generated/drawing_lab.sdf > "$logs/drawing_lab_cpu_ogre1.sdf"
    render_world="$logs/drawing_lab_cpu_ogre1.sdf"
    render_args=(-s -r --render-engine-server ogre)
    ;;
  wslg-ogre)
    [[ -c /dev/dxg && -S /tmp/.X11-unix/X0 ]] || { echo 'WSLg GPU device/X11 socket missing'; exit 2; }
    export LIBGL_ALWAYS_SOFTWARE=0 EGL_PLATFORM=x11
    export MESA_D3D12_DEFAULT_ADAPTER_NAME="${MESA_D3D12_DEFAULT_ADAPTER_NAME:-NVIDIA}"
    export LD_LIBRARY_PATH="/usr/lib/wsl/lib:${LD_LIBRARY_PATH:-}"
    export DISPLAY="${DISPLAY:-:0}"
    python3 support/probe-egl.py > "$logs/render-context.json"
    python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); assert r["hardware"] and r["pixel_passed"], r' "$logs/render-context.json"
    sed 's|<render_engine>ogre2</render_engine>|<render_engine>ogre</render_engine>|' \
      simulation/generated/drawing_lab.sdf > "$logs/drawing_lab_gpu.sdf"
    render_world="$logs/drawing_lab_gpu.sdf"
    render_args=(-s -r --render-engine-server ogre)
    ;;
  *) echo 'PIPER_RENDER_BACKEND must be software, software-ogre1 or wslg-ogre'; exit 2 ;;
esac
printf '%s\n' "${PIPER_RENDER_BACKEND:-software}" > "$logs/render-backend.txt"
