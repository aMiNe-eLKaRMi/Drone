#!/bin/bash
set -euo pipefail
if [[ -n ${UAS_RUN_LOG_DIR:-} ]]; then
  mkdir -p "$UAS_RUN_LOG_DIR"
  exec > >(tee -a "$UAS_RUN_LOG_DIR/px4_gz.log") 2>&1
fi

DOCKER_EXEC_FLAGS=()
if [[ -t 0 ]]; then
  DOCKER_EXEC_FLAGS=(-it)
fi

CONTAINER="${UAS_SIM_CONTAINER:-uas_sim}"
PX4_GZ_WORLD="${PX4_GZ_WORLD:-earthen_heritage_wall}"
PX4_GZ_MODEL_TARGET="${PX4_GZ_MODEL_TARGET:-gz_x500_mono_cam}"
PX4_GZ_MODEL_POSE="${PX4_GZ_MODEL_POSE:-}"
HEADLESS="${HEADLESS:-1}"

docker exec -i \
  -e PX4_STARTUP_SCRIPT="${PX4_STARTUP_SCRIPT:-}" \
  -e UAS_SIM_SPEED="${UAS_SIM_SPEED:-1}" \
  -e PX4_SIM_SPEED_FACTOR="${UAS_SIM_SPEED:-1}" \
  -e PX4_GZ_WORLD="$PX4_GZ_WORLD" \
  -e PX4_GZ_MODEL_TARGET="$PX4_GZ_MODEL_TARGET" \
  -e PX4_GZ_MODEL_POSE="$PX4_GZ_MODEL_POSE" \
  -e HEADLESS="$HEADLESS" \
  -e CAMERA_PROFILE="${CAMERA_PROFILE:-inspection}" \
  -e PERFORMANCE_PROFILE="${PERFORMANCE_PROFILE:-fluide}" \
  -e UAS_GZ_RENDERER="${UAS_GZ_RENDERER:-auto}" \
  -e UAS_GZ_GUI_RENDERER="${UAS_GZ_GUI_RENDERER:-software}" \
  "$CONTAINER" bash -s <<'GZ_RUNTIME'
set -e
if [ ! -f /home/uas/PX4-Autopilot/Makefile ]; then
  echo "[run_obstacle_flight] PX4-Autopilot not found or incomplete — running bootstrap_px4.sh..."
  /home/uas/docker/bootstrap_px4.sh
fi
cd /home/uas/PX4-Autopilot
PX4_GZ_WORLD="${PX4_GZ_WORLD:-earthen_heritage_wall}"
PX4_GZ_MODEL_TARGET="${PX4_GZ_MODEL_TARGET:-gz_x500_mono_cam}"
HEADLESS="${HEADLESS:-0}"

# Ensure worlds and models are accessible
mkdir -p /home/uas/PX4-Autopilot/Tools/simulation/gz/worlds \
         /home/uas/PX4-Autopilot/Tools/simulation/gz/models
if compgen -G "/home/uas/gz_worlds/*.sdf" >/dev/null; then
  cp -f /home/uas/gz_worlds/*.sdf /home/uas/PX4-Autopilot/Tools/simulation/gz/worlds/
fi
if [ -d /home/uas/inspection/gazebo_simulation/models ]; then
  cp -rf /home/uas/inspection/gazebo_simulation/models/. /home/uas/PX4-Autopilot/Tools/simulation/gz/models/
fi

if [ "$PX4_GZ_MODEL_TARGET" = "gz_x500_depth" ] && {
   ! grep -q "sensor name=\"rgbd_camera\"" /home/uas/PX4-Autopilot/Tools/simulation/gz/models/x500_depth/model.sdf ||
   ! grep -q "child>rgbd_camera_link" /home/uas/PX4-Autopilot/Tools/simulation/gz/models/x500_depth/model.sdf
}; then
  echo "[run_obstacle_flight] x500_depth is missing its synchronized RGB-D camera assembly" >&2
  exit 1
fi

if [ "$PX4_GZ_MODEL_TARGET" = "gz_x500_depth" ]; then
  camera_model=/home/uas/PX4-Autopilot/Tools/simulation/gz/models/x500_depth/model.sdf
  python3 /home/uas/scripts/simulation/camera_profiles.py \
    --camera "$CAMERA_PROFILE" --quality "$PERFORMANCE_PROFILE" \
    --source /home/uas/inspection/gazebo_simulation/models/x500_depth/model.sdf \
    --output "$camera_model"
fi

# WSL D3D12 can lose its device while Ogre uploads large GLB meshes. Keep
# CUDA independent from OpenGL and allow an explicit GPU opt-in on WSL.
renderer="${UAS_GZ_RENDERER:-auto}"
if [ "$renderer" = auto ]; then
  renderer=gpu
  if [ -e /dev/dxg ] || grep -qi microsoft /proc/sys/kernel/osrelease; then
    renderer=software
  fi
fi
unset MESA_GL_VERSION_OVERRIDE GALLIUM_DRIVER
case "$renderer" in
  software)
    export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe
    # Leave CPU time for ROS callbacks and PyTorch imports on WSL.
    export LP_NUM_THREADS=${LP_NUM_THREADS:-4}
    unset MESA_LOADER_DRIVER_OVERRIDE
    ;;
  gpu) export LIBGL_ALWAYS_SOFTWARE=0 ;;
  *) echo "Invalid UAS_GZ_RENDERER: use auto, gpu or software" >&2; exit 1 ;;
esac
echo "[run_obstacle_flight] Gazebo OpenGL renderer=$renderer (requested; CUDA unchanged)"
# An auxiliary GL context is diagnostic, not proof of Ogre's active device.
if command -v glxinfo >/dev/null; then
  timeout 10 glxinfo -B >/tmp/gz_server_glxinfo.log 2>&1 || true
fi
export PX4_GZ_WORLD
export HEADLESS
export FASTRTPS_DEFAULT_PROFILES_FILE=/home/uas/fastdds_udp.xml
export GZ_SIM_RESOURCE_PATH="/home/uas/PX4-Autopilot/Tools/simulation/gz/models:/home/uas/inspection/gazebo_simulation/models:/home/uas/gz_worlds:$HOME/.gz/models:/usr/share/gz/gz-sim8/models"
export PYTHONPATH=${PYTHONPATH:-}:/home/uas/scripts

echo "[run_obstacle_flight] PX4_GZ_WORLD=$PX4_GZ_WORLD target=$PX4_GZ_MODEL_TARGET"
echo "[run_obstacle_flight] GZ_SIM_RESOURCE_PATH=$GZ_SIM_RESOURCE_PATH"
echo "[run_obstacle_flight] Starting Gazebo server in background..."
GZ_SERVER_ARGS=(-r -s)
if [ "$HEADLESS" = "1" ]; then
  GZ_SERVER_ARGS+=(-s --headless-rendering)
fi
gz sim -v 3 "${GZ_SERVER_ARGS[@]}" \
  "/home/uas/PX4-Autopilot/Tools/simulation/gz/worlds/${PX4_GZ_WORLD}.sdf" \
  >/tmp/gz_server.log 2>&1 &
gz_server_pid=$!
echo "$gz_server_pid" >/tmp/uas_gz_server.pid

echo "[run_obstacle_flight] Waiting for Gazebo server to initialize..."
for i in $(seq 1 30); do
  if ! kill -0 "$gz_server_pid" 2>/dev/null; then
    cat /tmp/gz_server.log >&2
    exit 1
  fi
  if gz topic -l 2>/dev/null | grep -q "world/${PX4_GZ_WORLD}"; then
    echo "[run_obstacle_flight] Gazebo world ready (${i}s)"
    break
  fi
  sleep 1
done

if ! gz topic -l 2>/dev/null | grep -q "world/${PX4_GZ_WORLD}"; then
  echo "[run_obstacle_flight] Gazebo world did not become ready" >&2
  cat /tmp/gz_server.log >&2 || true
  exit 1
fi

# Start the GUI only after the server has created the world. Combined
# `gz sim` startup can leave the server waiting for a stuck GUI handshake.
if [ "$HEADLESS" != "1" ]; then
  case "${UAS_GZ_GUI_RENDERER:-software}" in
    gpu|software) ;;
    *) echo 'UAS_GZ_GUI_RENDERER must be gpu or software' >&2; exit 1 ;;
  esac
  if [ "${UAS_GZ_GUI_RENDERER:-software}" = software ]; then
    # Two concurrent Ogre/D3D12 contexts can remove the WSL device while
    # uploading meshes. Keep RGB-D rendering on the RTX; isolate the GUI.
    echo "[run_obstacle_flight] RGB-D requested=$renderer; GUI requested=software"
    env -u MESA_LOADER_DRIVER_OVERRIDE LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe LP_NUM_THREADS=4 \
      gz sim -g >/tmp/gz_gui.log 2>&1 &
  else
    # GUI selection is independent of the server, including software-server runs.
    env -u GALLIUM_DRIVER LIBGL_ALWAYS_SOFTWARE=0 \
      gz sim -g >/tmp/gz_gui.log 2>&1 &
  fi
fi

echo "[run_obstacle_flight] Starting PX4 SITL..."
cd /home/uas/PX4-Autopilot/build/px4_sitl_default
rm -rf parameters* rootfs/fs/microsd/parameters* rootfs/parameters*.bson dataman rootfs/dataman
startup_args=()
if [[ -n ${PX4_STARTUP_SCRIPT:-} ]]; then
  [[ -r $PX4_STARTUP_SCRIPT ]] || { echo 'Run-local PX4 startup missing' >&2; exit 1; }
  startup_args=(-s "$PX4_STARTUP_SCRIPT")
fi
env PX4_SIM_MODEL="$PX4_GZ_MODEL_TARGET" bin/px4 -d "${startup_args[@]}"
echo "[run_obstacle_flight] PX4 SITL daemon started. Monitoring PX4 process..."
while pgrep -f "bin/px4" >/dev/null 2>&1 || pgrep -f "gz sim" >/dev/null 2>&1; do
  if ! kill -0 "$gz_server_pid" 2>/dev/null; then
    echo "[run_obstacle_flight] Gazebo server exited; camera unavailable" >&2
    tail -40 /tmp/gz_server.log >&2
    exit 1
  fi
  sleep 2
done
GZ_RUNTIME
