#!/usr/bin/env bash
# WSL/Linux: Gazebo GUI + PX4 + RGB-D + capture validation + navigation + MP4 export.
# No onboard defect inference: photos are analysed after the flight in AppDrone.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [[ ${1:-} == --help ]]; then
  cat <<'EOF'
Usage: bash scripts/run_full_inspection.sh [environment.glb] [SPEED=n]
SPEED defaults to 1; accepts positive decimals (e.g. SPEED=1.5 or SPEED=2).
Without a GLB path, selects Residence Saada directly (the only selectable environment).
Runs a simulated flight, stops after coverage/revisits, then exports the RGB camera MP4.
Ctrl+C also stops and exports the recording. The NVIDIA GPU (RTX 4060 by default) renders Gazebo.
Environment: HEADLESS=0 MISSION_TIMEOUT=0 STARTUP_TIMEOUT=600 TEXTURE_SIZE=4096 COLLISION_MESH_RATIO=0.03
  CAMERA_PROFILE=inspection|exploration|reference PERFORMANCE_PROFILE=fluide|qualite
  MISSION_PROFILE=complete|short|targeted (targeted uses an explicit Saada mission config)
  UAS_RECORD_RAW_CAMERA=0 omits continuous RGB from the bag (telemetry/captures remain; no MP4 export).
  UAS_ENABLE_SLAM=true enables optional RTAB-Map (Saada campaigns default false; navigation uses GLB + live OctoMap).
  SAADA_TEST_MODE=1 SORTIE_MAX_POINTS=2 CAMPAIGN_MAX_SORTIES=1 (explicit test only)
  Normal Saada campaign: route/time budget per sortie, all remaining points after H landing.
  Simulation resets PX4/Gazebo and battery between confirmed sorties.
  Saada defaults to the Gazebo GPS height reference; override with
  SAADA_HEIGHT_REFERENCE=firmware_default|barometric|gps for comparison.
  SAADA_BARO_NOISE=0.5 (Saada-only experiment; requires SAADA_HEIGHT_REFERENCE=barometric).
  UAS_GZ_GUI_RENDERER=software (WSL default); gpu enables GPU GUI rendering too.
  resources.jsonl records WSL memory/load, Docker usage and NVIDIA utilization every 10 seconds.
  UAS_GZ_RENDERER loads from the map profile (shipped maps=gpu).
  auto uses software OpenGL on WSL; gpu or software to override; CUDA unchanged.
  Geometry defaults come from the selected environment profile (inspection distance: 4 m).
  FACADE_X_MIN/FACADE_X_MAX/WALL_Y/STANDOFF_D/ALT_MIN/ALT_MAX/TAKEOFF_X/Y/Z override that profile.
Navigation bounds, mission geometry and map placement load from config/environments/<GLB stem>.yaml.
ENVIRONMENT_CONFIG overrides the profile path; geometry overrides are saved in the effective run profile.
Override geometry for other maps; survey with scripts/simulation/survey_glb.py.
Requires Docker, docker compose, tmux, npm, and a working graphical display (WSLg on WSL).
EOF
  exit 0
fi
# Select before checking simulation dependencies so the menu is always available.
source "$ROOT/scripts/simulation/simulation_speed.sh"
parse_simulation_arguments "$@"
source "$ROOT/scripts/simulation/saada_px4_profile.sh"
configure_saada_px4_profile || exit 1
if [[ -n ${SAADA_BARO_NOISE:-} ]]; then
  python3 - "${SAADA_BARO_NOISE}" <<'PYBARONOISE'
import math,sys
v=float(sys.argv[1])
if not math.isfinite(v) or not .01<=v<=15: raise SystemExit('SAADA_BARO_NOISE must be in EKF2_BARO_NOISE range [0.01, 15]')
PYBARONOISE
fi
source "$ROOT/scripts/simulation/select_environment.sh"
select_inspection_environment "${ENVIRONMENT_ARGS[@]}"
UAS_ENABLE_SLAM=${UAS_ENABLE_SLAM:-true}
case $UAS_ENABLE_SLAM in
  true|false) ;;
  *) echo 'UAS_ENABLE_SLAM must be true or false' >&2; exit 1 ;;
esac
if [[ -n ${SAADA_BARO_NOISE:-} && $(basename "$MAP") != residence_saada.glb ]]; then
  echo 'SAADA_BARO_NOISE is Saada-only' >&2; exit 1
fi
# Validate configuration before Docker/GPU startup. No eval of YAML/shell text.
profile_args=("$MAP" --shell --prepare-metadata)
if [[ -n ${ENVIRONMENT_CONFIG:-} ]]; then profile_args+=(--config "$ENVIRONMENT_CONFIG"); fi
profile_output=$(python3 "$ROOT/scripts/navigation/environment_config.py" "${profile_args[@]}")
mapfile -t profile <<< "$profile_output"
NAV_CONFIG=${profile[0]}
if [[ $(basename "$MAP") == residence_saada.glb && ( ${MISSION_PROFILE:-complete} == complete || ${MISSION_PROFILE:-complete} == targeted ) && ${UAS_SORTIE_CHILD:-0} != 1 && ${SITL_TEST_REVISITS:-0} != 1 && ${SAADA_GROUND_DIAGNOSTIC:-0} != 1 ]]; then
  exec python3 "$ROOT/scripts/navigation/saada_sorties.py" "$MAP" --config "$NAV_CONFIG"
fi
MAP_POSE=${MAP_POSE:-${profile[1]}}
export MAP_POSE
PX4_GZ_MODEL_POSE=${PX4_GZ_MODEL_POSE:-${profile[2]}}
TAKEOFF_X=${TAKEOFF_X:-${profile[3]}}
TAKEOFF_Y=${TAKEOFF_Y:-${profile[4]}}
TAKEOFF_Z=${TAKEOFF_Z:-${profile[5]}}
FACADE_X_MIN=${FACADE_X_MIN:-${profile[6]}}
FACADE_X_MAX=${FACADE_X_MAX:-${profile[7]}}
WALL_Y=${WALL_Y:-${profile[8]}}
ALT_MIN=${ALT_MIN:-${profile[9]}}
ALT_MAX=${ALT_MAX:-${profile[10]}}
STANDOFF_D=${STANDOFF_D:-${profile[11]}}
export UAS_GZ_RENDERER=${UAS_GZ_RENDERER:-${profile[12]}}
echo "[NAV] Navigation config: $NAV_CONFIG"
echo "[RENDER] UAS_GZ_RENDERER=$UAS_GZ_RENDERER"
SITL_TEST_REVISITS=${SITL_TEST_REVISITS:-0}
[[ $SITL_TEST_REVISITS == 0 || $SITL_TEST_REVISITS == 1 ]] || { echo 'SITL_TEST_REVISITS must be 0 or 1' >&2; exit 1; }
if [[ $SITL_TEST_REVISITS == 1 ]]; then
  DETECTOR_OUTPUT_TOPIC=/inspection/test_detector_output
else
  DETECTOR_OUTPUT_TOPIC=${DETECTOR_OUTPUT_TOPIC:-/inspection/detections}
fi
[[ $DETECTOR_OUTPUT_TOPIC =~ ^/[a-zA-Z0-9_/]+$ ]] || { echo 'Invalid detector output topic' >&2; exit 1; }
for command in docker tmux python3 npm; do
  command -v "$command" >/dev/null || { echo "Commande manquante : $command" >&2; exit 1; }
done
python3 - "${COLLISION_MESH_RATIO:-${MESH_RATIO:-0.03}}" <<'PY'
import sys
ratio = float(sys.argv[1])
if not 0 < ratio <= 1:
    raise SystemExit('COLLISION_MESH_RATIO doit être compris entre 0 (exclu) et 1.')
PY
docker info >/dev/null
docker compose version >/dev/null
# Select the physical RTX by UUID before Docker remaps it to CUDA device zero.
if [[ -z ${NVIDIA_GPU_ID:-} ]]; then
  if command -v nvidia-smi >/dev/null; then
    gpu_query=(nvidia-smi --query-gpu=uuid,name --format=csv,noheader)
  elif docker exec uas_sim sh -lc 'command -v nvidia-smi >/dev/null 2>&1' 2>/dev/null; then
    # The executor container has Docker access but does not inherit WSL's
    # /usr/lib/wsl/lib in its own filesystem. Query the already GPU-enabled
    # simulator container, where NVIDIA's runtime exposes nvidia-smi.
    gpu_query=(docker exec uas_sim nvidia-smi --query-gpu=uuid,name --format=csv,noheader)
  elif docker exec uas_sim test -x /usr/lib/wsl/lib/nvidia-smi 2>/dev/null; then
    # The WSL host GPU is exposed to uas_sim, not to the lightweight executor
    # sidecar. Query it through the actual CUDA/render container instead of
    # silently accepting an unverified GPU or software fallback.
    gpu_query=(docker exec uas_sim sh -lc 'LD_LIBRARY_PATH=/usr/lib/wsl/lib /usr/lib/wsl/lib/nvidia-smi --query-gpu=uuid,name --format=csv,noheader')
  else
    echo 'nvidia-smi absent côté WSL et dans uas_sim : RTX 4060 non vérifiable.' >&2
    exit 1
  fi
  NVIDIA_GPU_ID=$("${gpu_query[@]}" |
    python3 -c 'import sys; matches=[line.split(",", 1)[0].strip() for line in sys.stdin if "RTX 4060" in line]; print(matches[0] if matches else "")')
  [[ -n $NVIDIA_GPU_ID ]] || { echo 'Aucune RTX 4060 détectée.' >&2; exit 1; }
  export NVIDIA_GPU_ID
fi
echo "[GPU] NVIDIA_GPU_ID=$NVIDIA_GPU_ID (rendu Gazebo ; aucune inférence embarquée)"
[[ ${HEADLESS:-0} == 1 || -n ${DISPLAY:-} ]] || { echo 'DISPLAY absent : lance ce script dans Ubuntu WSL avec WSLg actif.' >&2; exit 1; }
# The weights actually deployed (inspection_params.yaml), not a hard-coded file.
export UAS_SIM_CONTAINER=uas_sim
export UAS_OBSTACLE_TMUX_SESSION=uas_obstacle
if tmux has-session -t uas_obstacle 2>/dev/null; then
  echo 'Une simulation existe déjà. Arrête-la avec bash scripts/simulation/stop_simulation.sh.' >&2
  exit 1
fi
# Phase 10: refuse a sortie the machine cannot finish (memory, disks, GPU,
# training in progress) instead of ending it on the in-flight memory guard.
if ! python3 "$ROOT/scripts/navigation/resource_preflight.py" "$ROOT/rosbags"; then
  echo '[RESOURCE_PREFLIGHT] ressources insuffisantes : aucun démarrage (voir la ligne JSON ci-dessus).' >&2
  exit 2
fi
[[ ${MISSION_TIMEOUT:-0} =~ ^[0-9]+$ ]] || { echo "MISSION_TIMEOUT doit être un entier >= 0" >&2; exit 1; }
for value in "${STARTUP_TIMEOUT:-600}" "${FINISH_GRACE:-20}" "${TEXTURE_SIZE:-4096}"; do
  [[ $value =~ ^[1-9][0-9]*$ ]] || { echo 'Les délais doivent être des entiers positifs.' >&2; exit 1; }
done
RUN="full_inspection_$(date +%Y%m%d_%H%M%S)_$$"
OUT="$ROOT/rosbags/$RUN"
COUT="/home/uas/rosbags/$RUN"
mkdir -p "$OUT"
# The executor runs as root while PX4/ROS run as `uas` (UID 1000). Make this
# run's output directory writable before Docker tools create files in it.
chown 1000:1000 "$OUT"
record_stage() {
  python3 - "$OUT/stages.jsonl" "$1" <<'PYSTAGE'
import json,sys,time
with open(sys.argv[1], 'a') as stream:
    stream.write(json.dumps(dict(stage=sys.argv[2], wall_time=time.time(), monotonic=time.monotonic()))+'\n')
PYSTAGE
}
export MISSION_PROFILE=${MISSION_PROFILE:-complete}
[[ $MISSION_PROFILE == complete || $MISSION_PROFILE == short || $MISSION_PROFILE == targeted ]] || { echo "MISSION_PROFILE must be complete, short or targeted" >&2; exit 1; }
UAS_RECORD_RAW_CAMERA=${UAS_RECORD_RAW_CAMERA:-0}
[[ $UAS_RECORD_RAW_CAMERA == 0 || $UAS_RECORD_RAW_CAMERA == 1 ]] || { echo 'UAS_RECORD_RAW_CAMERA must be 0 or 1' >&2; exit 1; }
export CAMERA_PROFILE=${CAMERA_PROFILE:-inspection}
export PERFORMANCE_PROFILE=${PERFORMANCE_PROFILE:-fluide}
SAADA_TEST_MODE=${SAADA_TEST_MODE:-0}
[[ $SAADA_TEST_MODE == 0 || $SAADA_TEST_MODE == 1 ]] || { echo 'SAADA_TEST_MODE must be 0 or 1' >&2; exit 1; }
export SAADA_TEST_MODE
python3 scripts/simulation/camera_profiles.py --camera "$CAMERA_PROFILE" --quality "$PERFORMANCE_PROFILE" > "$OUT/camera_profile.json"
record_stage selected
if [[ ${MISSION_PROFILE} == targeted ]]; then
  [[ ${APP_MISSION_ID:-} =~ ^[0-9a-f-]{36}$ ]] || { echo 'APP_MISSION_ID must be a UUID for targeted missions' >&2; exit 1; }
  mkdir -p "$ROOT/rosbags/app_missions/$APP_MISSION_ID"
  python3 - "$OUT/app_mission.json" "$APP_MISSION_ID" "$ROOT/rosbags/app_missions/$APP_MISSION_ID/stop.request" <<'PYMISSION'
import json,sys,time
json.dump({'mission_id':sys.argv[2],'run_id':sys.argv[1].split('/')[-2],
           'stop_request_file':sys.argv[3],'created_at':time.time()},open(sys.argv[1],'w'),indent=2)
PYMISSION
fi
# Preserve the executable policy for each flight (including uncommitted work).
python3 - "$OUT" <<'PYSOURCE'
import hashlib,json,shutil,sys
from pathlib import Path
out=Path(sys.argv[1])/'source_snapshot'
files=['scripts/navigation/'+name+'.py' for name in ('frame_sync','simulation_clock','navigation_frames','tf_bridge_node','path_follower','depth_cloud_sanitizer','safety/ros_guard','safety/obstacle_freshness')]
files+=['scripts/simulation/gazebo_pose_bridge.py','scripts/simulation/gazebo_clock_bridge.py','scripts/simulation/camera_bridge_native.sh','scripts/simulation/run_mavros.sh','docker/mavros_sim_time.yaml','scripts/simulation/prepare_px4_startup.py','scripts/simulation/run_obstacle_flight.sh','docker/launch_obstacle_stack.sh','scripts/run_full_inspection.sh']
manifest={}
for name in files:
    target=out/name;target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(name,target);manifest[name]=hashlib.sha256(target.read_bytes()).hexdigest()
(out/'sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
PYSOURCE
if [[ $DETECTOR_OUTPUT_TOPIC != /inspection/detections ]]; then
  printf 'DIAGNOSTIC: detector output redirected to %s; requires an explicit relay.\n' "$DETECTOR_OUTPUT_TOPIC" | tee "$OUT/detector_topic_override.txt"
fi
[[ $SITL_TEST_REVISITS == 0 ]] || echo 'SYNTHETIC TEST: TEST_* hypotheses are injected; this is not a real defect survey.' | tee "$OUT/synthetic_test.txt"
# Keep the selected source with this run; do not overwrite the original map.
# Phase 2 ground diagnostics (SAADA_GROUND_DIAGNOSTIC_LIGHT=1, only with
# SAADA_GROUND_DIAGNOSTIC=1): hard-link the read-only map instead of copying
# 290 MB per start/stop cycle; same bytes, verified by the same SHA-256.
LIGHT_DIAGNOSTIC=0
if [[ ${SAADA_GROUND_DIAGNOSTIC_LIGHT:-0} == 1 ]]; then
  [[ ${SAADA_GROUND_DIAGNOSTIC:-0} == 1 ]] || { echo 'SAADA_GROUND_DIAGNOSTIC_LIGHT requires SAADA_GROUND_DIAGNOSTIC=1' >&2; exit 1; }
  LIGHT_DIAGNOSTIC=1
fi
if (( LIGHT_DIAGNOSTIC )) && cp -l -- "$MAP" "$OUT/environment.glb" 2>/dev/null; then
  echo 'environment.glb: lien physique (diagnostic au sol léger)'
else
  cp -- "$MAP" "$OUT/environment.glb"
fi
printf '%s\n' "$MAP" > "$OUT/environment_source.txt"
python3 - "$NAV_CONFIG" "$OUT/navigation_config.yaml" "$MAP_POSE" "$PX4_GZ_MODEL_POSE" \
  "$TAKEOFF_X" "$TAKEOFF_Y" "$TAKEOFF_Z" "$FACADE_X_MIN" "$FACADE_X_MAX" "$WALL_Y" "$ALT_MIN" "$ALT_MAX" "$STANDOFF_D" <<'PYCONFIG'
import sys, json, os
sys.path.insert(0, 'scripts/navigation')
from safety.config import load_config
cfg = load_config(sys.argv[1])
from sortie_budget import resolve_sortie_flight_budget
cfg['navigation']['sortie_flight_budget_s'] = resolve_sortie_flight_budget(
    cfg['environment'].get('id'),
    test_mode=os.environ.get('SAADA_TEST_MODE') == '1',
    configured=cfg['navigation'].get('sortie_flight_budget_s'),
    override=os.environ.get('SAADA_SORTIE_FLIGHT_BUDGET_S'))
print(f"[SORTIE_BUDGET] {cfg['navigation']['sortie_flight_budget_s']:.1f}s "
      f"(mode={'test' if os.environ.get('SAADA_TEST_MODE') == '1' else 'normal'}; "
      "battery return threshold remains 15% and return reserve is preserved)", flush=True)
cfg['simulation'] = dict(speed_factor=float(os.environ['UAS_SIM_SPEED']))
if cfg['environment'].get('id') == 'residence_saada':
    cfg['simulation']['px4_height_reference'] = os.environ['SAADA_HEIGHT_REFERENCE']
    cfg['simulation']['px4_battery_drain_s'] = float(os.environ.get('SAADA_SIM_BAT_DRAIN_S','1200'))
    cfg['simulation']['px4_battery_min_pct'] = float(os.environ.get('SAADA_SIM_BAT_MIN_PCT','0'))
    if cfg['simulation']['px4_battery_drain_s'] <= 0 or not 0 <= cfg['simulation']['px4_battery_min_pct'] < 100:
        raise SystemExit('SAADA_SIM_BAT_DRAIN_S must be positive and SAADA_SIM_BAT_MIN_PCT in [0,100)')
    if os.environ.get('SAADA_BARO_NOISE'):
        cfg['simulation']['px4_baro_noise'] = float(os.environ['SAADA_BARO_NOISE'])
from pathlib import Path
cfg.setdefault('rendering', {})['camera'] = json.loads(Path(sys.argv[2]).with_name('camera_profile.json').read_text())
cfg['map_pose'] = list(map(float, sys.argv[3].split()))
cfg['spawn_pose'] = list(map(float, sys.argv[4].split(',')))
cfg['mission']['takeoff'] = list(map(float, sys.argv[5:8]))
for key, value in zip(('facade_x_min', 'facade_x_max', 'wall_y', 'alt_min', 'alt_max'), sys.argv[8:13]):
    cfg['mission'][key] = float(value)
cfg['navigation']['inspection_distance'] = float(sys.argv[13])
if os.environ.get('MISSION_PROFILE') == 'targeted':
    mission = cfg.setdefault('mission', {})
    mission['app_mission_id'] = os.environ['APP_MISSION_ID']
    mission['app_live_status_file'] = f"/home/uas/rosbags/app_missions/{os.environ['APP_MISSION_ID']}/live.json"
    mission['app_stop_request_file'] = f"/home/uas/rosbags/app_missions/{os.environ['APP_MISSION_ID']}/stop.request"
if cfg['environment'].get('id') == 'residence_saada' and os.environ['MISSION_PROFILE'] == 'short':
    cfg['mission'].update(id='saada_h_two_heights',coverage_scope='short',
        building_ids=['preview_B012'],facade_ids=['right'],facade_samples=[.5],
        inspection_altitudes=[4.5,6.5])
# The wider view needs a real observation pose, not just a GUI zoom.
# Stay inside the existing Saada fence; all planner collision checks remain on.
if (cfg['environment'].get('id') == 'residence_saada'
        and cfg['rendering']['camera']['camera'] == 'exploration'
        and os.environ['MISSION_PROFILE'] != 'short'):
    cfg['navigation']['inspection_distance'] = 9.7
    cfg['navigation']['max_wall_distance'] = 10.5
# Snapshot the associated source inventory alongside the selected GLB.
from pathlib import Path
import hashlib
import shutil
cfg['source_json_sha256'] = os.environ.get('UAS_SOURCE_JSON_SHA256')
cfg['source_configuration_sha256'] = hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest()
cfg['environment']['asset_sha256'] = hashlib.sha256(Path(sys.argv[2]).with_name('environment.glb').read_bytes()).hexdigest()
metadata = cfg['environment'].get('metadata')
if metadata:
    shutil.copyfile(Path('gazebo_simulation/worlds') / metadata,
                    Path(sys.argv[2]).with_name('environment.metadata.json'))

with open(sys.argv[2], 'w') as stream:
    json.dump(cfg, stream, indent=2)
load_config(sys.argv[2])
PYCONFIG
# The container's `uas` user realigns this copy after PX4 starts. The host
# executor wrote it as root, so transfer ownership of the mutable config only.
chown 1000:1000 "$OUT/navigation_config.yaml"
# Phase 3 experimental profile 3: RTAB-Map visual odometry fused by EKF2.
VISUAL_ODOMETRY=$(python3 - "$OUT/navigation_config.yaml" <<'PYVO'
import json, sys
text = open(sys.argv[1]).read()
try:
    cfg = json.loads(text)
except json.JSONDecodeError:
    import yaml
    cfg = yaml.safe_load(text)
experimental = cfg.get('experimental') or {}
truth = (cfg.get('navigation') or {}).get('ground_truth_navigation', True)
print('true' if experimental.get('visual_odometry') is True and truth is False else 'false')
PYVO
)
export VISUAL_ODOMETRY
echo "[NAV_PROFILE] visual_odometry=$VISUAL_ODOMETRY"
if [[ $VISUAL_ODOMETRY == true ]]; then
  # EKF2 starts external vision only when samples are < 200 ms apart.
  export UAS_CAMERA_RATE_HZ=${UAS_CAMERA_RATE_HZ:-6}
  python3 scripts/simulation/camera_profiles.py --camera "$CAMERA_PROFILE" --quality "$PERFORMANCE_PROFILE" --rate-hz "$UAS_CAMERA_RATE_HZ" > "$OUT/camera_profile.json"
fi
if [[ $CAMERA_PROFILE == exploration && $MISSION_PROFILE != short && $(basename "$MAP") == residence_saada.glb ]]; then
  STANDOFF_D=9.7
fi
touch "$OUT/Xauthority"
[[ ! -f ${XAUTHORITY:-$HOME/.Xauthority} ]] || cp -- "${XAUTHORITY:-$HOME/.Xauthority}" "$OUT/Xauthority"
# Override the Xauthority mount without creating files in the user's home.
# Docker Desktop's Windows docker.exe does not reliably inherit arbitrary WSL
# shell exports for Compose interpolation, so write the concrete run-local
# path into the override instead of `${UAS_GUI_AUTH}`.
OVERRIDE="$OUT/gui.compose.yml"
printf 'services:\n  sim_stack:\n    volumes:\n      - %s:/home/uas/.Xauthority:ro\n' "$OUT/Xauthority" > "$OVERRIDE"
if [[ -d /mnt/wslg ]]; then
  cat >> "$OVERRIDE" <<'EOF'
      - /mnt/wslg:/mnt/wslg
EOF
fi
if [[ -c /dev/dxg && -d /usr/lib/wsl/lib ]]; then
  cat >> "$OVERRIDE" <<'EOF'
      - /usr/lib/wsl/lib:/usr/lib/wsl/lib:ro
      - /usr/lib/wsl/drivers:/usr/lib/wsl/drivers:ro
    devices:
      - /dev/dxg:/dev/dxg
    environment:
      LD_LIBRARY_PATH: /usr/lib/wsl/lib:/usr/lib/wsl/drivers
      MESA_LOADER_DRIVER_OVERRIDE: d3d12
      MESA_D3D12_DEFAULT_ADAPTER_NAME: NVIDIA GeForce RTX 4060
      LIBGL_ALWAYS_SOFTWARE: "0"
      QT_QPA_PLATFORM: xcb
EOF
fi
# Optional candidate image (e.g. uas/sim_stack:capture_only_20261204) for a
# validation series; the default stays uas/sim_stack:latest. Appended last (after the
# volume list items) to the per-run override, because docker.exe does not see WSL variables.
if [[ -n ${UAS_SIM_IMAGE:-} ]]; then
  [[ $UAS_SIM_IMAGE =~ ^uas/sim_stack:[A-Za-z0-9_.-]+$ ]] || { echo "UAS_SIM_IMAGE invalide : $UAS_SIM_IMAGE" >&2; exit 2; }
  printf '    image: %s\n' "$UAS_SIM_IMAGE" >> "$OVERRIDE"
fi
SIM_SERVICE=sim_stack
if [[ ${UAS_EXECUTOR_DOCKER_SIDELOAD:-0} == 1 ]]; then
  docker exec uas_source_files test -f /home/uas/scripts/simulation/patch_px4_workqueue_diagnostics.py || {
    echo 'WSL-translated simulator source mounts are unavailable in the executor files container.' >&2
    exit 1
  }
else
  docker compose --project-directory "$ROOT" -f docker/docker-compose.yml --profile source-files up -d source_files
fi
docker inspect uas_source_files >/dev/null 2>&1 || {
  echo 'Simulator source files container is missing.' >&2; exit 1;
}
COMPOSE=(docker compose --project-directory "$ROOT" -f docker/docker-compose.yml -f "$OVERRIDE" --profile sim)
STARTED=0
RESOURCE_MONITOR_PID=
DOCKER_EVENTS_PID=
NAVIGATION_EXEC_PID=
NAVIGATION_FAILURE_REASON=
stop_depth_chain_capture() {
  local pid_file="$1" pid
  [[ -s "$pid_file" ]] || return 0
  pid=$(cat "$pid_file" 2>/dev/null || true)
  [[ $pid =~ ^[0-9]+$ ]] || return 0
  docker exec uas_sim kill -INT "$pid" 2>/dev/null || true
  for _ in {1..30}; do
    docker exec uas_sim kill -0 "$pid" 2>/dev/null || break
    sleep 0.1
  done
  docker exec uas_sim kill -TERM "$pid" 2>/dev/null || true
}
record_lifecycle() {
  local event="$1" detail="${2:-}"
  python3 - "$OUT/lifecycle.jsonl" "$event" "$detail" "$STARTED" "${BASHPID:-$$}" "${PPID:-}" <<'PYLIFECYCLE' || true
import json,os,sys,time
path,event,detail,started,pid,ppid=sys.argv[1:]
state={"event":event,"detail":detail,"wall_time":time.time(),"monotonic":time.monotonic(),
       "pid":int(pid),"ppid":int(ppid),"started":started=="1"}
try:
    state["host_boot_id"]=open("/proc/sys/kernel/random/boot_id").read().strip()
except OSError:
    state["host_boot_id"]=None
try:
    import subprocess
    proc=subprocess.run(["timeout","3","docker","inspect","-f","{{.Id}} {{.State.Status}} {{.State.ExitCode}} {{.State.StartedAt}} {{.State.FinishedAt}}","uas_sim"],
        capture_output=True,text=True,check=False)
    state["docker_inspect_rc"]=proc.returncode
    state["container_state"]=proc.stdout.strip() or proc.stderr.strip()[-300:]
except Exception as exc:
    state["docker_inspect_error"]=type(exc).__name__
with open(path,"a") as stream:
    stream.write(json.dumps(state,separators=(",",":"))+"\n");stream.flush();os.fsync(stream.fileno())
PYLIFECYCLE
}
record_lifecycle exit_handler_installed
on_signal() {
  local signal="$1" code="$2"
  record_lifecycle signal_received "$signal"
  exit "$code"
}
finish() {
  local result=$?
  local original_result=$result export_status=not_attempted
  record_stage cleanup_started || true
  record_lifecycle exit_trap_entered "status=$original_result"
  trap - EXIT
  # Repeated Ctrl+C must not interrupt rosbag's writer during finalization.
  trap '' INT TERM
  if (( STARTED )); then
    local safe_stop=0
    # Keep PX4, MAVROS, camera and recorder alive throughout landing.
    record_lifecycle landing_requested
    if docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash; export FASTRTPS_DEFAULT_PROFILES_FILE=/home/uas/docker/fastdds_udp_only.xml; exec timeout -k 10 160 python3 /home/uas/scripts/navigation/land_and_wait.py --timeout 120 --config '$COUT/navigation_config.yaml' --reason 'run_full_inspection EXIT trap; original_exit=$original_result' --launcher-exit-code '$original_result'" > "$OUT/landing.log" 2>&1; then
      safe_stop=1
      record_lifecycle landing_confirmed "$(tail -n 5 "$OUT/landing.log" 2>/dev/null | tr '\\n' ' ' | cut -c1-500)"
    else
      record_lifecycle landing_unconfirmed "$(tail -n 5 "$OUT/landing.log" 2>/dev/null | tr '\\n' ' ' | cut -c1-500)"
      if grep -q 'Communication preflight did not pass; refusing to arm' "$OUT/navigation.log" 2>/dev/null &&
         ! grep -qE 'Drone ARMED and in OFFBOARD mode|"armed": true' "$OUT/navigation.log" 2>/dev/null; then
        # ISS-50: arming was refused and the vehicle never armed: nothing to
        # recover. Stop the session so a clean host lets the operator close
        # the mission. The landing stays UNCONFIRMED (no flight evidence).
        echo "Atterrissage non confirmé : armement refusé au prévol, session arrêtée (aucun vol)." >&2
        record_lifecycle simulation_stopped_never_armed
        safe_stop=1
      elif ! grep -q '"stage": "navigation_launch_ready"' "$OUT/stages.jsonl" 2>/dev/null &&
           [[ ! -s $OUT/navigation.log ]]; then
        # 1 Dec 2026 (f005501d): the run stopped before the navigation stack
        # started (frame alignment failed). Only path_follower can arm the
        # vehicle, so it never armed: stop the session instead of locking the
        # mission. The landing stays UNCONFIRMED (no flight evidence).
        echo "Atterrissage non confirmé : arrêt avant le démarrage de la navigation, session arrêtée (aucun armement possible)." >&2
        record_lifecycle simulation_stopped_before_navigation
        safe_stop=1
      elif [[ $NAVIGATION_FAILURE_REASON == px4_sitl_lost ]]; then
        # ISS-47: PX4 itself is gone (watchdog, 3 probes): no vehicle remains to
        # recover. Stop the navigation/Gazebo session so the SITL-loss recovery
        # can verify a clean host. The landing stays UNCONFIRMED.
        echo "Atterrissage non confirmé : PX4 perdu, session de simulation arrêtée pour la procédure de récupération SITL." >&2
        record_lifecycle simulation_stopped_after_px4_loss
        safe_stop=1
      else
        echo "Atterrissage non confirmé : simulation conservée pour récupération. Voir $OUT/landing.log" >&2
      fi
      result=1
    fi
    if [[ -s $OUT/gps_chain_capture.pid ]]; then
      gps_capture_pid=$(cat "$OUT/gps_chain_capture.pid")
      if [[ $gps_capture_pid =~ ^[0-9]+$ ]]; then
        docker exec uas_sim kill -INT "$gps_capture_pid" 2>/dev/null || true
        for _ in {1..20}; do
          docker exec uas_sim kill -0 "$gps_capture_pid" 2>/dev/null || break
          sleep 0.1
        done
      fi
    fi
    docker cp uas_sim:/tmp/gz_server.log "$OUT/gazebo.log" 2>/dev/null || true
    docker cp uas_sim:/tmp/gz_gui.log "$OUT/gazebo_gui.log" 2>/dev/null || true
    docker cp uas_sim:/home/uas/.gz/rendering/ogre2.log "$OUT/ogre2.log" 2>/dev/null || true
    docker cp uas_sim:/tmp/gz_server_glxinfo.log "$OUT/server_glxinfo.log" 2>/dev/null || true
    for window in px4_gz mavros camera_bridge; do
      tmux capture-pane -p -S -200 -t "uas_obstacle:$window" > "$OUT/${window}_tmux.log" 2>/dev/null || true
    done
    echo 'Arrêt de l’enregistrement et export vidéo…'
    # Phase 4: keep the map reconstructed by the drone's sensors (OctoMap
    # occupied-voxel centres, odom frame) with the run. Read-only, bounded.
    if docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash; timeout -k 5 25 python3 /home/uas/scripts/analysis/octomap_to_ply.py '$COUT/analysis/octomap.ply' --timeout 15" > "$OUT/octomap_export.log" 2>&1; then
      record_lifecycle octomap_exported
    else
      record_lifecycle octomap_export_failed
    fi
    record_lifecycle recorder_cleanup_started
    if docker exec uas_sim bash /home/uas/scripts/simulation/cleanup_runtime.sh --recorders-only; then
      record_lifecycle recorder_cleanup_finished
      # The video recorder finalizes (remux + decode check) after SIGINT; give
      # it its own bounded wait so the bag deadline never depends on it.
      docker exec uas_sim pkill -INT -f '/home/uas/scripts/analysis/flight_video_recorder.py' 2>/dev/null || true
      for _ in $(seq 1 90); do
        docker exec uas_sim pgrep -f '/home/uas/scripts/analysis/flight_video_recorder.py' >/dev/null 2>&1 || break
        sleep 1
      done
      python3 "$ROOT/scripts/analysis/video_status_check.py" "$OUT" > "$OUT/video_check.log" 2>&1 || true
      if (( safe_stop )); then bash scripts/simulation/stop_simulation.sh || true; fi
      docker exec uas_sim python3 /home/uas/scripts/analysis/archive_px4_log.py "$COUT" > "$OUT/px4_archive.log" 2>&1 || result=1
      if [[ -s $OUT/px4_archive.log ]]; then
        if ! python3 - "$OUT/px4_archive.log" "$OUT/px4_reset_audit.json" "$ROOT" "$OUT" <<'PYAUDIT'
import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[3]+'/scripts/analysis')
from audit_estimator_reset import audit
records=[json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines() if line.strip()]
if records:
    # archive_px4_log.py runs in uas_sim and records its container path.
    # The EXIT trap runs on WSL, where that path does not exist; resolve the
    # archived basename through the bind-mounted host run directory instead.
    archived=Path(records[0]['copy'])
    source=Path(sys.argv[4])/'px4'/archived.name
    if not source.is_file():
        raise FileNotFoundError(f'host PX4 archive missing: {source}')
    result=audit(source)
    Path(sys.argv[2]).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'reset_count':len(result['resets']),'gps_streams':result['gps_streams'],
                      'mag_stream':result['mag_stream']}))
else:
    raise RuntimeError('PX4 archive log contains no archived record')
PYAUDIT
        then
          printf '%s\n' 'PX4 estimator audit failed; see px4_archive.log and px4_reset_audit_error.log. Continuing safe run finalization.' | tee "$OUT/px4_reset_audit_error.log" >&2
        fi
      fi
      if [[ -f $OUT/bag/metadata.yaml ]]; then
        local analysis_status=1 video="$OUT/analysis/camera_color_image_raw.mp4"
        if [[ $UAS_RECORD_RAW_CAMERA == 1 ]]; then
          if docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash && python3 /home/uas/scripts/analysis/analyze_rosbags.py --bag '$COUT/bag' --export-dir '$COUT/analysis' --export-csv --export-video --video-topic /camera/color/image_raw" > "$OUT/export.log" 2>&1; then
            analysis_status=0
          fi
        elif docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash && python3 /home/uas/scripts/analysis/analyze_rosbags.py --bag '$COUT/bag' --export-dir '$COUT/analysis' --export-csv" > "$OUT/export.log" 2>&1; then
          analysis_status=0
        fi
        if (( analysis_status == 0 )); then
          if [[ $UAS_RECORD_RAW_CAMERA == 1 ]]; then
            if [[ -s $video ]]; then
              export_status=succeeded
              record_stage video_exported
              echo "VIDÉO : $video"
              printf '%s\n' "$video" > "$OUT/video_path.txt"
              if command -v wslpath >/dev/null; then wslpath -w "$video"; fi
            else
              export_status=failed
              echo "MP4 absent. Consulte $OUT/export.log" >&2
              result=1
            fi
          else
            export_status=csv_only
            record_stage csv_exported
          fi
          if [[ $export_status == succeeded || $export_status == csv_only ]]; then
            docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/analysis/validate_inspection_run.py '$COUT'" > "$OUT/validation.log" 2>&1 || result=1
            if [[ -f $OUT/anomalies/inspection_report.json ]]; then
              echo "RAPPORT : $OUT/anomalies/inspection_report.md"
              python3 - "$OUT/anomalies/inspection_report.json" <<'PYREPORT'
import json, sys
r = json.load(open(sys.argv[1]))
print('Mission summary')
summary = dict(r.get('navigation',{}), **{k:v for k,v in r.items() if k not in ('navigation','anomalies')})
for k in ('inspection_waypoints_generated','inspection_waypoints_completed','inspection_waypoints_failed',
          'buildings_planned','buildings_inspected','frames_captured','frames_valid',
          'raw_detections','candidate_anomalies','merged_observations','revisits_completed',
          'false_positives','unique_confirmed_anomalies','unresolved','battery_start','battery_end','mission_status','stop_reason'):
    print(f'{k}: {summary.get(k,"unknown")}')
PYREPORT
            fi
          fi
        else
          export_status=failed
          echo "Échec de l’export : consulte $OUT/export.log" >&2
          result=1
        fi
      else
        export_status=no_finalized_bag
        echo "Pas d’enregistrement finalisé. Journaux : $OUT" >&2
        result=1
      fi
    else
      if (( safe_stop )); then bash scripts/simulation/stop_simulation.sh || true; fi
      export_status=recorder_close_failed
      echo "Enregistrement non finalisé ; données conservées dans $OUT" >&2
      result=1
    fi
  fi
  # Observers are bounded and also stopped on startup/preflight failures.
  stop_depth_chain_capture "$COUT/ros_depth_chain.jsonl.pid"
  stop_depth_chain_capture "$COUT/ros_depth_image_chain.jsonl.pid"
  stop_depth_chain_capture "$COUT/gz_depth_chain.jsonl.pid"
  stop_depth_chain_capture "$COUT/gz_depth_image_chain.jsonl.pid"
  if [[ -n $RESOURCE_MONITOR_PID ]]; then
    kill "$RESOURCE_MONITOR_PID" 2>/dev/null || true
    wait "$RESOURCE_MONITOR_PID" 2>/dev/null || true
  fi
  if [[ -n $DOCKER_EVENTS_PID ]]; then
    kill "$DOCKER_EVENTS_PID" 2>/dev/null || true
    wait "$DOCKER_EVENTS_PID" 2>/dev/null || true
    DOCKER_EVENTS_PID=
  fi
  if [[ -n $NAVIGATION_EXEC_PID ]]; then
    # ISS-47: bounded. With an unconfirmed landing the session is kept for
    # recovery and the controller never exits; waiting forever left the app
    # showing a « running » mission. The run status must still be written.
    for _ in $(seq 1 60); do
      kill -0 "$NAVIGATION_EXEC_PID" 2>/dev/null || break
      sleep 1
    done
    if kill -0 "$NAVIGATION_EXEC_PID" 2>/dev/null; then
      record_lifecycle navigation_kept_running_for_recovery "pid=$NAVIGATION_EXEC_PID"
    else
      wait "$NAVIGATION_EXEC_PID" 2>/dev/null || true
    fi
    NAVIGATION_EXEC_PID=
  fi
  record_lifecycle exit_trap_finished "status=$result; export=$export_status"
  status_args=(--exit-code "$original_result" --export-status "$export_status")
  if [[ -n $NAVIGATION_FAILURE_REASON ]]; then status_args+=(--failure-reason "$NAVIGATION_FAILURE_REASON"); fi
  python3 "$ROOT/scripts/analysis/write_run_status.py" "$OUT" "${status_args[@]}" || true
  if [[ -s $OUT/simulation_time.json ]]; then
    python3 - "$OUT/simulation_time.json" <<'PYSPEED'
import json,sys
d=json.load(open(sys.argv[1]))
print(f"[SIM] Bilan : demandé ×{d['requested_factor']:g}, moyenne obtenue ×{d['average_factor']:.3f}")
PYSPEED
  fi
  echo "Dossier de cette exécution : $OUT"
  exit "$result"
}
trap finish EXIT
trap 'on_signal INT 130' INT
trap 'on_signal TERM 143' TERM
record_lifecycle launcher_started
timeout 8h docker events --filter type=container --filter container=uas_sim --format '{{json .}}' \
  > "$OUT/docker_events.jsonl" 2>&1 &
DOCKER_EVENTS_PID=$!
record_lifecycle docker_event_capture_started "pid=$DOCKER_EVENTS_PID"
python3 "$ROOT/scripts/analysis/monitor_resources.py" "$OUT/resources.jsonl" \
  --container uas_sim \
  > "$OUT/resources_monitor.log" 2>&1 &
RESOURCE_MONITOR_PID=$!
echo "Carte : $MAP"
echo "Journaux et résultats : $OUT"
echo 'Préparation Docker/PX4/ROS (la première compilation peut être longue)…'
"${COMPOSE[@]}" up -d "$SIM_SERVICE"
record_stage container_ready
px4_patch_result=$(docker exec uas_sim python3 \
  /home/uas/scripts/simulation/patch_px4_workqueue_diagnostics.py \
  --px4-root /home/uas/PX4-Autopilot \
  --backup-dir "$COUT/px4_vendor_source_before")
echo "$px4_patch_result" | tee "$OUT/px4_workqueue_patch.log"
if [[ $px4_patch_result == PX4_WORKQUEUE_PATCH=applied:* ]]; then
  echo 'Recompilation du PX4 SITL avec diagnostic borné des tâches capteurs…'
  if ! docker exec uas_sim bash -lc 'cd /home/uas/PX4-Autopilot && make px4_sitl_default' \
      > "$OUT/px4_sensor_diagnostics_build.log" 2>&1; then
    tail -100 "$OUT/px4_sensor_diagnostics_build.log" >&2
    exit 1
  fi
fi
if docker exec uas_sim test -x /home/uas/PX4-Autopilot/build/px4_sitl_default/bin/px4; then
  echo 'PX4 déjà compilé : réutilisation du binaire.'
else
  docker exec uas_sim bash /home/uas/docker/bootstrap_px4.sh
fi
# PASSTHROUGH is valid only when PX4 HRT is the Gazebo lockstep clock.
docker exec uas_sim python3 -c 'import json; p="/home/uas/PX4-Autopilot/build/px4_sitl_default/compile_commands.json"; entries=[e for e in json.load(open(p)) if e["file"].endswith("GZBridge.cpp")]; assert entries and all("-DENABLE_LOCKSTEP_SCHEDULER" in e["command"] for e in entries), "PX4 lockstep required for simulation clock identity"; print("PX4 HRT = Gazebo simulation time; MAVROS PASSTHROUGH required")' > "$OUT/clock_contract.log"
docker exec uas_sim bash /home/uas/scripts/build_workspace.sh
docker exec uas_sim bash -lc 'gz sim --versions; git -C /home/uas/PX4-Autopilot describe --tags --always' > "$OUT/simulation_versions.log"
docker inspect uas_sim --format '{{json .HostConfig.DeviceRequests}}' > "$OUT/gpu_docker.json"
echo 'Préparation visuelle haute fidélité : géométrie originale, UV et normales conservés…'
texture_size=${TEXTURE_SIZE:-4096}
cache_key=$(sha256sum "$OUT/environment.glb")
cache_key=${cache_key%% *}
cache_name="custom_map_${cache_key}_quality_v5_${texture_size}.glb"
if [[ ! -s $ROOT/rosbags/map_cache/$cache_name ]]; then
  docker exec uas_sim python3 /home/uas/scripts/simulation/prepare_glb.py \
    "$COUT/environment.glb" "/home/uas/rosbags/map_cache/$cache_name" \
    --texture-size "$texture_size" --deduplicate-ground --deduplicate-identical --orient-roads-up > "$OUT/visual_preparation.log" 2>&1
fi
if [[ -f $ROOT/rosbags/map_cache/${cache_name%.glb}.dedup.json ]]; then
  cp "$ROOT/rosbags/map_cache/${cache_name%.glb}.dedup.json" "$OUT/visual_deduplication.json"
fi
if [[ -f $ROOT/rosbags/map_cache/${cache_name%.glb}.roads.json ]]; then
  cp "$ROOT/rosbags/map_cache/${cache_name%.glb}.roads.json" "$OUT/visual_road_orientation.json"
fi
# Collisions have their own simplified asset; never decimate the rendered facade.
collision_mode=$(python3 - "$OUT/navigation_config.yaml" <<'PYMODE'
import json,sys
print(json.load(open(sys.argv[1])).get('physics',{}).get('collision_mode','mesh'))
PYMODE
)
collision_name=""
if [[ $collision_mode == mesh ]]; then
  collision_source="custom_map_${cache_key}_quality_v2_1024.glb"
  if [[ ! -s $ROOT/rosbags/map_cache/$collision_source ]]; then
    docker exec uas_sim python3 /home/uas/scripts/simulation/prepare_glb.py \
      "$COUT/environment.glb" "/home/uas/rosbags/map_cache/$collision_source" \
      --texture-size 1024 --deduplicate-ground > "$OUT/collision_preparation.log" 2>&1
  fi
  collision_name="custom_map_${cache_key}_collision_v2_${COLLISION_MESH_RATIO:-${MESH_RATIO:-0.03}}.glb"
  if [[ ! -s $ROOT/rosbags/map_cache/$collision_name ]]; then
    npm exec --cache /tmp/uas-npm-cache --yes --package gltfpack@1.3.0 -- gltfpack \
      -i "$ROOT/rosbags/map_cache/$collision_source" \
      -o "$ROOT/rosbags/map_cache/${collision_name%.glb}.partial.glb" \
      -si "${COLLISION_MESH_RATIO:-${MESH_RATIO:-0.03}}" -se 0.01 -noq -kn -km -v > "$OUT/map_preparation.log" 2>&1
    mv -- "$ROOT/rosbags/map_cache/${collision_name%.glb}.partial.glb" "$ROOT/rosbags/map_cache/$collision_name"
  fi
fi
python3 "$ROOT/scripts/simulation/prepare_world.py" "$OUT/navigation_config.yaml" "$OUT/environment.glb" \
  --template "$ROOT/gazebo_simulation/worlds/custom_inspection.sdf" \
  --output "$ROOT/gazebo_simulation/worlds/custom_inspection_runtime.sdf" \
  --visual-uri "file:///home/uas/rosbags/map_cache/$cache_name" \
  --collision-uri "file:///home/uas/rosbags/map_cache/$collision_name" \
  --report "$OUT/world_preparation.json"
cp "$ROOT/gazebo_simulation/worlds/custom_inspection_runtime.sdf" "$OUT/world.sdf"
python3 - "$OUT/navigation_config.yaml" "$OUT/world.sdf" <<'PYSDFHASH'
import hashlib,json,sys
from pathlib import Path
profile=Path(sys.argv[1]);cfg=json.loads(profile.read_text())
cfg['environment']['collision_sdf_sha256']=hashlib.sha256(Path(sys.argv[2]).read_bytes()).hexdigest()
profile.write_text(json.dumps(cfg,indent=2)+'\n')
PYSDFHASH
record_stage assets_ready
# The Saada profile selects GPS height by default because archived PX4
# barometric height diverged from synchronized Gazebo truth during flight.
export PX4_STARTUP_SCRIPT=""
if [[ $(basename "$MAP") == residence_saada.glb ]]; then
  mapfile -t startup_args < <(saada_px4_startup_args)
  docker exec uas_sim python3 /home/uas/scripts/simulation/prepare_px4_startup.py "$COUT/px4_startup.sh" "${startup_args[@]}"
  export PX4_STARTUP_SCRIPT="$COUT/px4_startup.sh"
fi
STARTED=1
GZ_DISPLAY_MODE=--gui
[[ ${HEADLESS:-0} != 1 ]] || GZ_DISPLAY_MODE=--headless
# The source road at (0,0) reaches Z=.266 m; clear it with the .227 m skids.
UAS_RUN_LOG_DIR="$OUT" PX4_GZ_MODEL_POSE="${PX4_GZ_MODEL_POSE:-0,0,0.55,0,0,1.5707963267948966}" PX4_GZ_WORLD=custom_inspection_runtime PX4_GZ_MODEL_TARGET=gz_x500_depth \
  bash docker/launch_obstacle_stack.sh --no-attach --no-fly --no-recorder "$GZ_DISPLAY_MODE"
echo 'Chargement réel de Gazebo et de la caméra… (jusqu’à 10 minutes pour une carte lourde)'
deadline=$((SECONDS + ${STARTUP_TIMEOUT:-600}))
until docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; timeout -k 3 10 ros2 topic echo /camera/color/image_raw sensor_msgs/msg/Image --once --no-daemon --field width --qos-reliability best_effort' > "$OUT/camera_ready.log" 2>&1; do
  if bash "$ROOT/scripts/simulation/check_gazebo_health.sh" /dev/null /dev/null "$OUT/px4_gz.log" \
       > "$OUT/gazebo_health.log" 2>&1 && \
     docker exec uas_sim bash /home/uas/scripts/simulation/check_gazebo_health.sh >> "$OUT/gazebo_health.log" 2>&1; then
    :
  else
    cat "$OUT/gazebo_health.log" >&2
    echo "Démarrage interrompu : consulte $OUT/gazebo.log et $OUT/gazebo_gui.log" >&2
    exit 1
  fi
  if (( SECONDS >= deadline )); then
    echo "Aucune image caméra reçue. Consulte les journaux Gazebo dans $OUT" >&2
    exit 1
  fi
  echo "En attente des images RGB… ($((deadline - SECONDS)) s restantes)"
  sleep 2
done
# Check Ogre's active GL renderer (the GPU now serves rendering only).
# after the camera has initialized; EGL device enumeration alone is not proof.
# Explicit software rendering (ISS-02 mitigation) must really be llvmpipe;
# every other request keeps requiring the RTX 4060.
renderer_mode=gpu; [[ $UAS_GZ_RENDERER == software ]] && renderer_mode=software
renderer_rc=0
docker exec uas_sim python3 /home/uas/scripts/analysis/check_gazebo_renderer.py --mode "$renderer_mode" \
  /home/uas/.gz/rendering/ogre2.log > "$OUT/gazebo_renderer_check.log" 2>&1 || renderer_rc=$?
if (( renderer_rc != 0 )); then
  cat "$OUT/gazebo_renderer_check.log" >&2
  # 30 Nov 2026 (11:47): WSL powered off during startup; `docker exec` failed
  # silently (empty log, docker rc 66) and the run blamed the renderer. Only a
  # verdict written by check_gazebo_renderer.py proves a renderer mismatch.
  if ! grep -q '^\[GAZEBO_GPU_RENDERER\]' "$OUT/gazebo_renderer_check.log"; then
    echo "[GAZEBO_GPU_RENDERER] UNVERIFIED: docker exec rc=$renderer_rc without verdict" >> "$OUT/gazebo_renderer_check.log"
    echo "Contrôle du rendu Gazebo impossible : Docker/WSL injoignable (docker exec rc=$renderer_rc, aucun verdict) ; arrêt avant lancement de la navigation." >&2
    exit 1
  fi
  docker exec uas_sim tail -80 /home/uas/.gz/rendering/ogre2.log >&2 || true
  echo "Gazebo caméra n’utilise pas le rendu demandé ($renderer_mode) ; arrêt avant lancement de la navigation." >&2
  exit 1
fi
cat "$OUT/gazebo_renderer_check.log"
# Start recording as soon as real frames arrive, even if telemetry startup fails.
record_stage rgb_ready
# Phase 2 (1 Dec 2026, sortie 5 of campaign 3348e5b1 and run 204455): RGB
# arrived but NOT ONE depth image, so the communication preflight refused to
# arm 120 s later. Wait for a real depth image now (readiness, not a sleep).
# If none comes, restart the image bridge (its loop in camera_bridge_native
# re-creates the Gazebo subscriptions), at most twice, before any arming.
if docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; ros2 topic list --no-daemon 2>/dev/null' | grep -qx /camera/depth/image_raw; then
  depth_restarts=0
  while :; do
    depth_deadline=$((SECONDS + 30))
    depth_ok=0
    while (( SECONDS < depth_deadline )); do
      if docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; timeout -k 3 8 ros2 topic echo /camera/depth/image_raw sensor_msgs/msg/Image --once --no-daemon --field width --qos-reliability best_effort' >/dev/null 2>&1; then
        depth_ok=1; break
      fi
    done
    (( depth_ok )) && { record_lifecycle depth_ready "restarts=$depth_restarts"; break; }
    if (( depth_restarts >= 2 )); then
      echo "[STARTUP_FAILED] depth_unavailable: aucune image de profondeur après ${depth_restarts} relances du pont caméra" >&2
      record_lifecycle depth_unavailable
      exit 1
    fi
    depth_restarts=$((depth_restarts+1))
    echo "[DEPTH_BRIDGE_RESTART] aucune image de profondeur en 30 s ; relance du pont caméra (${depth_restarts}/2)"
    record_lifecycle depth_bridge_restart "attempt=$depth_restarts"
    docker exec uas_sim pkill -INT -f '/opt/ros_gz_harmonic/lib/ros_gz_bridge/parameter_bridge' 2>/dev/null || true
    sleep 3
  done
fi
# Keep a small, timestamped source-to-consumer trace for GNSS and magnetic
# data. The rosbag contains MAVROS outputs and /clock, but not Gazebo's native
# NavSat source; this probe closes that evidence gap without changing control.
(( LIGHT_DIAGNOSTIC )) && echo 'Diagnostic léger : capture GNSS native omise (aucun vol).' || \
docker exec -d uas_sim bash -lc '
source /opt/ros/humble/setup.bash
source /opt/ros_gz_harmonic/local_setup.bash
source /home/uas/ros2_ws/install/setup.bash
python3 /home/uas/scripts/analysis/capture_gps_chain.py --output "$1/gps_chain" \
  --discover-timeout 30 --duration 900 > "$1/gps_chain_capture.log" 2>&1 &
pid=$!
echo "$pid" > "$1/gps_chain_capture.pid"
wait "$pid"
' bash "$COUT"
# Capture the native Gazebo point-cloud acquisition/arrival times without
# deserializing the 22 MiB payload. Probe /clock separately; the sanitizer
# records the actual ROS depth-image -> /points consumer receipt and age.
# An extra ROS observer remains opt-in so it cannot change load behavior.
# The native point-cloud probe subscribes to /rgbd_camera/points (~22 MiB per
# message at 4 Hz), which no navigation component consumes. In every 27 Nov
# sortie the Gazebo server grew ~300 MB/min (2 GB -> 7.8 GB), exhausted swap
# near the end of the sortie and starved pose streams during the return
# (AUTO.LAND 32.8 m and 25.2 m from H). Keep the probe opt-in.
if [[ ${SAADA_CAPTURE_GZ_POINTS_CHAIN:-0} == 1 ]]; then
  docker exec -d uas_sim bash -lc '
  source /opt/ros/humble/setup.bash
  source /opt/ros_gz_harmonic/local_setup.bash
  python3 /home/uas/scripts/analysis/capture_gz_points_chain.py \
    --output "$1/gz_points_chain.jsonl" --duration 900 > "$1/gz_points_chain_capture.log" 2>&1 &
  echo $! > "$1/gz_points_chain.jsonl.pid"
  ' bash "$COUT"
fi
docker exec -d uas_sim bash -lc '
source /opt/ros/humble/setup.bash
source /opt/ros_gz_harmonic/local_setup.bash
exec python3 /home/uas/scripts/analysis/capture_gz_frequency.py \
  --output "$1/gz_depth_chain.jsonl" --duration 900 --topics /clock
' bash "$COUT"
if [[ ${SAADA_CAPTURE_GZ_DEPTH_CHAIN:-0} == 1 ]]; then
  docker exec -d uas_sim bash -lc '
  source /opt/ros/humble/setup.bash
  source /opt/ros_gz_harmonic/local_setup.bash
  python3 /home/uas/scripts/analysis/capture_gz_depth_chain.py \
    --output "$1/gz_depth_image_chain.jsonl" --duration 900 > "$1/gz_depth_image_chain_capture.log" 2>&1 &
  pid=$!
  echo "$pid" > "$1/gz_depth_image_chain.jsonl.pid"
  wait "$pid"
  ' bash "$COUT"
fi
if [[ ${SAADA_CAPTURE_ROS_DEPTH_CHAIN:-0} == 1 ]]; then
  # Keep the additional ROS observer opt-in so it cannot change the
  # delivery behavior being measured.
  docker exec -d uas_sim bash -lc '
  source /opt/ros/humble/setup.bash
  source /home/uas/ros2_ws/install/setup.bash
  exec python3 /home/uas/scripts/analysis/capture_ros_depth_chain.py \
    --output "$1/ros_depth_chain.jsonl" --duration 900
  ' bash "$COUT"
else
  echo 'ROS depth tap disabled: the converter, sanitizer and communication preflight provide consumer-side timing without an extra subscriber.' \
    | tee "$OUT/ros_depth_chain_capture.log"
fi
if [[ ${SAADA_CAPTURE_ROS_DEPTH_IMAGE_CHAIN:-0} == 1 ]]; then
  # Observe the bridge output independently of the projection callback. The
  # subscriber records Image metadata and timing without decoding pixels.
  docker exec -d uas_sim bash -lc '
  source /opt/ros/humble/setup.bash
  source /home/uas/ros2_ws/install/setup.bash
  python3 /home/uas/scripts/analysis/capture_ros_depth_image_chain.py \
    --output "$1/ros_depth_image_chain.jsonl" --duration 900 > "$1/ros_depth_image_chain_capture.log" 2>&1 &
  pid=$!
  echo "$pid" > "$1/ros_depth_image_chain.jsonl.pid"
  wait "$pid"
  ' bash "$COUT"
fi
docker exec -d uas_sim bash -lc "source /opt/ros/humble/setup.bash; exec python3 /home/uas/scripts/analysis/monitor_simulation_time.py --requested '$UAS_SIM_SPEED' --output '$COUT/simulation_time.json' > '$COUT/simulation_time.log' 2>&1"
# Validate the real published calibration, not merely the generated XML.
docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/analysis/probe_rgb.py '$COUT/startup_rgb' --settings '$COUT/camera_profile.json' --duration 5" > "$OUT/calibration_check.log" 2>&1 || {
  cat "$OUT/calibration_check.log" >&2
  exit 1
}
BAG_TOPICS=(/clock /navigation/gazebo_pose_timing /navigation/frame_diagnostics /uas1/timesync_status /uas1/estimator_status /uas1/mavlink_source /gazebo/dynamic_pose /navigation/vehicle_pose /navigation/vehicle_velocity /inspection/coverage_plan /camera/color/camera_info /uas1/state /uas1/extended_state /uas1/imu/data /uas1/global_position/global /uas1/battery /path_follower/status /planner/revisit_status /planner/revisit_waypoints /planner/revisit_inspection_pairs /navigation/inspection_target_pair /inspection/processed_stamp /inspection/captured_frame /inspection/captured_depth /uas1/local_position/pose /uas1/local_position/velocity_local /uas1/setpoint_position/local /planned_path /planner/coverage_path /navigation/geofence /navigation/validated_path /navigation/actual_path /inspection/detections /inspection/capture_request /inspection/capture_result /inspection/capture_complete /inspection/frame_context /inspection/inference_result /inspection/work_status /inspection/navigation_work /inspection/revisit_context /planner/revisit_failed /tf /tf_static)
if [[ $UAS_RECORD_RAW_CAMERA == 1 ]]; then BAG_TOPICS+=(/camera/color/image_raw); fi
printf '{"record_raw_camera":%s}\n' "$([[ $UAS_RECORD_RAW_CAMERA == 1 ]] && echo true || echo false)" > "$OUT/recorder_profile.json"
sortie_checkpoint=""
if [[ -n ${SAADA_CHECKPOINT:-} ]]; then
  [[ $SAADA_CHECKPOINT == "$ROOT/"* ]] || { echo 'Checkpoint must be inside repository' >&2; exit 1; }
  sortie_checkpoint="/home/uas/${SAADA_CHECKPOINT#"$ROOT/"}"
fi
docker exec -d -e "SAADA_CHECKPOINT=$sortie_checkpoint" uas_sim bash -lc '
source /opt/ros/humble/setup.bash
source /home/uas/ros2_ws/install/setup.bash
export PYTHONUNBUFFERED=1 PYTHONFAULTHANDLER=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
bag=$1; log=$2; shift 2
exec ros2 bag record --use-sim-time --storage sqlite3 -o "$bag" "$@" > "$log" 2>&1
' bash "$COUT/bag" "$COUT/recorder.log" "${BAG_TOPICS[@]}"
# Lightweight flight video (downscaled, encoded while flying, low priority):
# the raw RGB stream stays out of the bag. video_status.json tells AppDrone
# whether a checked MP4 exists; nothing is announced otherwise.
mkdir -p "$OUT/analysis"
printf '{"state":"starting","updated_at":%s}\n' "$(date +%s)" > "$OUT/analysis/video_status.json"
docker exec -d uas_sim bash -lc '
source /opt/ros/humble/setup.bash
exec python3 /home/uas/scripts/analysis/flight_video_recorder.py --output "$1/analysis/flight_video.mp4" --status "$1/analysis/video_status.json" > "$1/video_recorder.log" 2>&1
' bash "$COUT"
PX4_RESTARTED=0
if ! docker exec uas_sim pgrep -x px4 >/dev/null; then
  PX4_RESTARTED=1
  echo 'Relance de PX4 sur le drone chargé après expiration du premier démarrage…'
  docker exec -d uas_sim bash -lc '
cd /home/uas/PX4-Autopilot/build/px4_sitl_default
export PX4_GZ_WORLD=custom_inspection_runtime PX4_SIM_MODEL=gz_x500_depth PX4_GZ_MODEL_NAME=x500_depth_0
extra=()
if [[ -r "$2" ]]; then extra=(-s "$2"); fi
exec bin/px4 -d "${extra[@]}" > "$1" 2>&1
' bash "$COUT/px4_restart.log" "$COUT/px4_startup.sh"
fi
until docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; timeout -k 3 10 ros2 topic echo /uas1/local_position/pose geometry_msgs/msg/PoseStamped --once --no-daemon --qos-reliability best_effort --field pose.position' > "$OUT/pose_ready.log" 2>&1; do
  if (( SECONDS >= deadline )); then
    echo "Télémétrie PX4 absente. Consulte $OUT/px4_gz.log et $OUT/mavros.log" >&2
    exit 1
  fi
  # Phase 2: PX4 can exit while we wait (gz_bridge clock timeout, cycle 2 of
  # the 1 Dec series waited the full 600 s). Fail fast with the real cause
  # once PX4 has been absent for three consecutive checks.
  if docker exec uas_sim pgrep -x px4 >/dev/null 2>&1; then
    px4_absent_checks=0
  else
    px4_absent_checks=$(( ${px4_absent_checks:-0} + 1 ))
    if (( px4_absent_checks >= 3 )); then
      echo "[STARTUP_FAILED] px4_exited_during_startup: PX4 absent pendant l'attente de sa position. Consulte $OUT/px4_gz.log" >&2
      record_lifecycle px4_exited_during_startup
      exit 1
    fi
  fi
  echo 'Images reçues ; attente de la position PX4…'
  sleep 2
done
if [[ $PX4_RESTARTED == 1 && ${PX4_ATTACH_RESTART:-0} != 1 ]]; then
  # Runs 134009 and 201543: after "gz_bridge timed out waiting for clock",
  # the PX4 attached to the existing model never became armable (201543:
  # "Preflight Fail: barometer 0 missing", 15x "Arming denied"). The restart
  # is kept only so the EXIT trap can confirm contact/disarm on H; the sortie
  # stops here, before navigation, and is retried in a fresh session.
  NAVIGATION_FAILURE_REASON="px4_first_start_failed: $(grep -m1 -E 'timed out waiting for clock|failed to start' "$OUT/px4_gz.log" 2>/dev/null | tr -d '\r' | cut -c1-200)"
  echo "PX4 : premier démarrage en échec ; arrêt avant navigation, nouvelle session requise." >&2
  exit 1
fi
# PX4's local height origin can differ from Gazebo's ground origin. Translate
# the map, fence and mission together before any obstacle checks or arming.
# Phase 2 (1 Dec 2026, f005501d): alignment needs live Gazebo poses. Wait for
# a real /gazebo/dynamic_pose sample of the vehicle (readiness, not a sleep);
# the bridge re-creates a silent Gazebo subscription by itself.
pose_gate_deadline=$((SECONDS + 60))
until docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash; timeout -k 3 8 ros2 topic echo /gazebo/dynamic_pose tf2_msgs/msg/TFMessage --once --no-daemon --qos-reliability best_effort --field transforms" 2>/dev/null | grep -q x500_depth_0; do
  if (( SECONDS >= pose_gate_deadline )); then
    echo "[STARTUP_FAILED] gazebo_pose_unavailable: aucune pose Gazebo du drone sur /gazebo/dynamic_pose en 60 s" >&2
    record_lifecycle gazebo_pose_unavailable
    exit 1
  fi
  echo 'Attente des poses Gazebo du drone…'
done
record_lifecycle gazebo_pose_ready
docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/simulation/align_navigation_frame.py '$COUT/navigation_config.yaml'" > "$OUT/frame_alignment.log" 2>&1 || {
  cat "$OUT/frame_alignment.log" >&2
  exit 1
}
cat "$OUT/frame_alignment.log"
record_stage alignment_ready
docker exec -e "SAADA_TEST_MODE=${SAADA_TEST_MODE:-0}" -e "SAADA_CHECKPOINT=$sortie_checkpoint" -e "SORTIE_MAX_POINTS=${SORTIE_MAX_POINTS:-}" uas_sim python3 /home/uas/scripts/navigation/preflight_city_coverage.py \
  "$COUT/navigation_config.yaml" --output "$COUT/coverage_preflight.json" --plan-output "$COUT/coverage_plan.json" > "$OUT/coverage_preflight.log" 2>&1 || {
  cat "$OUT/coverage_preflight.log" >&2
  # Keep the preflight verdict (no arming) as the run failure, instead of a
  # generic navigation_launch_not_started in run_status.json.
  NAVIGATION_FAILURE_REASON="coverage_preflight_failed: $(tail -n 1 "$OUT/coverage_preflight.log" | tr -d '\r' | cut -c1-300)"
  exit 1
}
cat "$OUT/coverage_preflight.log"
aligned_output=$(python3 - "$OUT/navigation_config.yaml" <<'PYALIGN'
import json, sys
cfg = json.load(open(sys.argv[1]))
m = cfg['mission']
print('\n'.join(map(str, [*m['takeoff'], m['facade_x_min'], m['facade_x_max'], m['wall_y'], m['alt_min'], m['alt_max'], cfg['ground_z']+7.0])))
PYALIGN
)
mapfile -t aligned <<< "$aligned_output"
TAKEOFF_X=${aligned[0]}; TAKEOFF_Y=${aligned[1]}; TAKEOFF_Z=${aligned[2]}
FACADE_X_MIN=${aligned[3]}; FACADE_X_MAX=${aligned[4]}; WALL_Y=${aligned[5]}
ALT_MIN=${aligned[6]}; ALT_MAX=${aligned[7]}
MAX_FLIGHT_Z=${aligned[8]}
# Audit actual sensor publishers and frequencies before arming.
docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/analysis/audit_sensor_topics.py" > "$OUT/sensor_topics.log" 2>&1
# Record RGB, telemetry and sparse capture-time depth, avoiding continuous depth/cloud growth.
docker exec -d uas_sim bash -lc "source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; export PYTHONUNBUFFERED=1 PYTHONFAULTHANDLER=1; export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2; exec ros2 launch uas_earthen_inspection inspection_pipeline.launch.py flight_strategy:=revisit navigation_config:=$COUT/navigation_config.yaml run_dir:=$COUT explicit_capture_control:=true detector_output_topic:=$DETECTOR_OUTPUT_TOPIC > '$COUT/perception.log' 2>&1"
echo 'Démarrage de la validation des captures…'
deadline=$((SECONDS + ${STARTUP_TIMEOUT:-600}))
until grep -q 'Capture validation ready' "$OUT/perception.log" 2>/dev/null; do
  if grep -qE 'Traceback|process has died' "$OUT/perception.log" 2>/dev/null || (( SECONDS >= deadline )); then
    tail -n 40 "$OUT/perception.log" >&2
    docker exec uas_sim bash -lc 'ps -eo pid,ppid,stat,pcpu,pmem,args; free -h' > "$OUT/perception_startup_diagnostics.log" 2>&1 || true
    echo "Validation des captures indisponible : consulte $OUT/perception.log" >&2; exit 1
  fi
  sleep 2
done
record_stage capture_validation_ready
if [[ $SITL_TEST_REVISITS == 1 ]]; then
  docker exec -d uas_sim bash -lc "source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; exec python3 /home/uas/scripts/analysis/test_managed_revisit_sitl.py --report '$COUT/anomalies/inspection_report.json' > '$COUT/synthetic_relay.log' 2>&1"
fi
# Pass geometry as positional arguments so no shell text is interpolated.
: > "$OUT/navigation.log"
{
set -o pipefail
docker exec -e "SAADA_CHECKPOINT=$sortie_checkpoint" -e "SAADA_DEPTH_TRACE_FILE=$COUT/depth_projection_chain.jsonl" \
  -e "SAADA_DEPTH_SANITIZER_TRACE_FILE=$COUT/depth_sanitizer_chain.jsonl" \
  -e "UAS_ENABLE_SLAM=$UAS_ENABLE_SLAM" uas_sim bash /home/uas/scripts/navigation/launch_navigation.sh "$COUT/navigation.log" "max_flight_z_m:=$MAX_FLIGHT_Z" \
  "environment_config:=$COUT/navigation_config.yaml" "environment_glb:=$COUT/environment.glb" \
  "facade_x_min:=${FACADE_X_MIN:--4.5}" "facade_x_max:=${FACADE_X_MAX:-4.5}" \
  "wall_y:=${WALL_Y:-11.978}" "standoff_d:=${STANDOFF_D:-2.5}" \
  "alt_min:=${ALT_MIN:-2.0}" "alt_max:=${ALT_MAX:-5.5}" \
  "takeoff_x:=${TAKEOFF_X:-0.0}" "takeoff_y:=${TAKEOFF_Y:-9.228}" "takeoff_z:=${TAKEOFF_Z:-2.0}" \
  "diagnostic_no_arm:=$( [[ ${SAADA_GROUND_DIAGNOSTIC:-0} == 1 ]] && echo true || echo false )" \
  "visual_odometry:=$VISUAL_ODOMETRY" "vo_stats_path:=$COUT/vo_bridge.jsonl" \
  2>&1 | tee "$OUT/navigation.log" > "$OUT/navigation_launch_transport.log"
} &
NAVIGATION_EXEC_PID=$!
# Keep the Docker exec attached on a tracked host PID. A detached exec can
# report success while its shell has already exited, losing the real error.
navigation_deadline=$((SECONDS + ${NAVIGATION_LAUNCH_TIMEOUT:-30}))
navigation_pid_file="$OUT/navigation.log.pid"
navigation_pid=
while (( SECONDS < navigation_deadline )); do
  if [[ -s $navigation_pid_file ]]; then
    navigation_pid=$(cat "$navigation_pid_file")
    if [[ $navigation_pid =~ ^[0-9]+$ ]] && docker exec uas_sim kill -0 "$navigation_pid" 2>/dev/null; then
      break
    elif [[ $navigation_pid =~ ^[0-9]+$ ]]; then
      break
    fi
  fi
  if ! kill -0 "$NAVIGATION_EXEC_PID" 2>/dev/null; then
    navigation_exec_rc=0
    wait "$NAVIGATION_EXEC_PID" 2>/dev/null || navigation_exec_rc=$?
    NAVIGATION_EXEC_PID=
    printf 'Navigation docker exec terminé avant confirmation (rc=%s). Bootstrap transport:\n' "$navigation_exec_rc" >&2
    cat "$OUT/navigation_launch_transport.log" >&2 || true
    break
  fi
  sleep 1
done
if [[ -z $navigation_pid ]] || ! [[ $navigation_pid =~ ^[0-9]+$ ]] || ! docker exec uas_sim kill -0 "$navigation_pid" 2>/dev/null; then
  echo 'Échec du lancement navigation : le contrôleur ROS s’est arrêté avant de rester actif.' >&2
  cat "$OUT/navigation.log" >&2 || true
  cat "$OUT/navigation_launch_transport.log" >&2 || true
  exit 1
fi
record_stage navigation_launch_ready
record_stage mission_started
echo 'Images caméra et position PX4 reçues ; mission simulée en cours. Ctrl+C arrête et exporte aussi la vidéo.'
echo "Suivi : tail -f '$OUT/navigation.log' '$OUT/perception.log'"
deadline=0
if (( ${MISSION_TIMEOUT:-0} > 0 )); then deadline=$((SECONDS + MISSION_TIMEOUT)); fi
while (( deadline == 0 || SECONDS < deadline )); do
  # A failed `docker exec` is not proof that the controller process died.
  # Distinguish the inner kill -0 status (42) from Docker/transport errors,
  # and require repeated absent-PID observations before invoking the EXIT
  # landing fallback. This prevents a single transient probe error from
  # converting an active inspection into an operator_or_shutdown_abort.
  # `set -e` is enabled for the whole launcher. A non-zero command
  # substitution must be tested in a conditional, otherwise errexit exits
  # before we can distinguish an absent PID from a transient Docker error.
  if probe_output=$(docker exec uas_sim sh -lc 'kill -0 "$1" 2>/dev/null || exit 42' sh "$navigation_pid" 2>&1); then
    probe_rc=0
  else
    probe_rc=$?
  fi
  if (( probe_rc == 0 )); then
    navigation_absent_probes=0
  elif (( probe_rc == 42 )); then
    navigation_absent_probes=$(( ${navigation_absent_probes:-0} + 1 ))
    if (( navigation_absent_probes >= 3 )); then
      NAVIGATION_FAILURE_REASON=navigation_process_absent_confirmed
      record_lifecycle navigation_process_absent_confirmed "pid=$navigation_pid probes=$navigation_absent_probes"
      echo "Le processus de navigation $navigation_pid est absent après $navigation_absent_probes sondes consécutives." >&2
      if docker exec uas_sim test -s "$OUT/navigation.log.exit.json" 2>/dev/null; then
        printf 'Détail de sortie ROS 2 : ' >&2
        docker exec uas_sim cat "$OUT/navigation.log.exit.json" >&2 || true
      else
        printf 'Aucun statut de sortie ros2 launch n’est disponible; le processus a disparu sans résultat terminal.\n' >&2
      fi
      tail -n 60 "$OUT/navigation.log" >&2 || true
      exit 1
    fi
  else
    record_lifecycle navigation_process_probe_error "pid=$navigation_pid docker_exec_rc=$probe_rc detail=${probe_output:0:240}"
    # If Docker itself is temporarily unavailable, keep the flight session
    # alive and retry. A real loss will be established by a later successful
    # in-container probe or by the explicit mission/container watchdog.
    sleep 1
  fi
  # ISS-47 (30 Nov 2026): a lost PX4 SITL left the controller waiting forever
  # in its failsafe (no FCU, no terminal marker) and the app showed a running
  # mission. Same 3-probe rule as the navigation process; Docker transport
  # errors are retried, never taken as proof.
  # `pgrep -x px4` matches the process NAME: a `-f "bin/px4"` pattern would
  # match this probe's own `sh -c` command line and never report an absence.
  if px4_probe=$(docker exec uas_sim sh -c 'pgrep -x px4 >/dev/null || exit 42' 2>&1); then
    px4_probe_rc=0
  else
    px4_probe_rc=$?
  fi
  if (( px4_probe_rc == 0 )); then
    px4_absent_probes=0
  elif (( px4_probe_rc == 42 )); then
    px4_absent_probes=$(( ${px4_absent_probes:-0} + 1 ))
    if (( px4_absent_probes >= 3 )); then
      NAVIGATION_FAILURE_REASON=px4_sitl_lost
      record_lifecycle px4_process_absent_confirmed "probes=$px4_absent_probes"
      echo "Le simulateur PX4 a disparu en cours de mission ($px4_absent_probes sondes consécutives) ; atterrissage non confirmable." >&2
      exit 1
    fi
  else
    record_lifecycle px4_process_probe_error "docker_exec_rc=$px4_probe_rc detail=${px4_probe:0:200}"
  fi
  # Same rule for MAVROS (link between PX4 and the controller). The vehicle
  # still exists (PX4 applies its own failsafe): the session is KEPT for
  # recovery; the landing stays unconfirmed.
  if mavros_probe=$(docker exec uas_sim sh -c 'pgrep -x mavros_node >/dev/null || exit 42' 2>&1); then
    mavros_probe_rc=0
  else
    mavros_probe_rc=$?
  fi
  if (( mavros_probe_rc == 0 )); then
    mavros_absent_probes=0
  elif (( mavros_probe_rc == 42 )); then
    mavros_absent_probes=$(( ${mavros_absent_probes:-0} + 1 ))
    if (( mavros_absent_probes >= 3 )); then
      NAVIGATION_FAILURE_REASON=mavros_link_lost
      record_lifecycle mavros_process_absent_confirmed "probes=$mavros_absent_probes"
      echo "Liaison MAVROS perdue en cours de mission ($mavros_absent_probes sondes consécutives) ; atterrissage non confirmable." >&2
      exit 1
    fi
  else
    record_lifecycle mavros_process_probe_error "docker_exec_rc=$mavros_probe_rc detail=${mavros_probe:0:200}"
  fi
  if ! kill -0 "$NAVIGATION_EXEC_PID" 2>/dev/null; then
    wait "$NAVIGATION_EXEC_PID" 2>/dev/null || true
    NAVIGATION_EXEC_PID=
    echo 'Le processus Docker du contrôleur de navigation s’est terminé avant le résultat de mission.' >&2
    cat "$OUT/navigation.log" >&2 || true
    cat "$OUT/navigation_launch_transport.log" >&2 || true
    exit 1
  fi
  if [[ -s $OUT/simulation_time.log ]]; then
    sim_report=$(tail -n 1 "$OUT/simulation_time.log")
    if [[ $sim_report != "${last_sim_report:-}" ]]; then echo "$sim_report"; last_sim_report=$sim_report; fi
  fi
  if grep -qE 'process has died|Traceback|Flight envelope violated|refusing to arm|\[REVISIT\] Planning failed' "$OUT/navigation.log" "$OUT/perception.log" 2>/dev/null; then
    tail -n 45 "$OUT/navigation.log" "$OUT/perception.log" >&2
    echo "Erreur critique : consulte $OUT/navigation.log et $OUT/perception.log. Atterrissage avant arrêt." >&2
    exit 1
  fi
  if grep -q '\[MISSION\] Incomplete' "$OUT/navigation.log" 2>/dev/null; then
    echo 'Mission terminée partiellement. Raison exacte :' >&2
    grep -E '\[MISSION\] (Stopping because:|Incomplete:)' "$OUT/navigation.log" | tail -n 3 >&2
    exit 1
  fi
  if grep -q '\[MISSION\] Mission complete' "$OUT/navigation.log" 2>/dev/null; then
    echo 'Couverture, traitement des détections, revisites et atterrissage terminés.'
    exit 0
  fi
  if grep -q '\[DIAGNOSTIC\] Communication preflight passed; diagnostic_no_arm=true' "$OUT/navigation.log" 2>/dev/null; then
    diagnostic_duration=${SAADA_GROUND_DIAGNOSTIC_DURATION:-0}
    if [[ $diagnostic_duration =~ ^[0-9]+$ ]] && (( diagnostic_duration > 0 )); then
      echo "Prévol réussi sans armement; mesure des flux au sol pendant ${diagnostic_duration}s supplémentaires."
      sleep "$diagnostic_duration"
    fi
    echo 'Diagnostic capteur terminé après prévol réussi; aucun armement demandé.'
    exit 0
  fi
  sleep 2
done
echo 'Durée maximale atteinte : atterrissage puis export de la vidéo partielle.' >&2
exit 124
