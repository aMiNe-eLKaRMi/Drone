#!/usr/bin/env bash
# WSL/Linux: Gazebo GUI + PX4 + RGB-D + YOLO + navigation + MP4 export.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [[ ${1:-} == --help ]]; then
  cat <<'EOF'
Usage: bash scripts/run_full_inspection.sh [environment.glb] [SPEED=n]
SPEED defaults to 1; accepts positive decimals (e.g. SPEED=1.5 or SPEED=2).
Without a GLB path, selects Residence Saada directly (the only selectable environment).
Runs a simulated flight, stops after coverage/revisits, then exports the RGB camera MP4.
Ctrl+C also stops and exports the recording. YOLO requires CUDA on the configured NVIDIA GPU (RTX 4060 by default).
Environment: HEADLESS=0 MISSION_TIMEOUT=0 STARTUP_TIMEOUT=600 TEXTURE_SIZE=4096 COLLISION_MESH_RATIO=0.03
  CAMERA_PROFILE=inspection|exploration|reference PERFORMANCE_PROFILE=fluide|qualite
  MISSION_PROFILE=complete|short (Saada: two heights near H for short)
  UAS_RECORD_RAW_CAMERA=0 omits continuous RGB from the bag (telemetry/captures remain; no MP4 export).
  SAADA_TEST_MODE=1 SORTIE_MAX_POINTS=2 CAMPAIGN_MAX_SORTIES=1 (explicit test only)
  Normal Saada campaign: route/time budget per sortie, all remaining points after H landing.
  Simulation resets PX4/Gazebo and battery between confirmed sorties.
  SAADA_HEIGHT_REFERENCE=firmware_default|barometric|gps (explicit estimator comparison only).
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
case ${SAADA_HEIGHT_REFERENCE:-firmware_default} in
  firmware_default|barometric|gps) ;;
  *) echo 'Invalid SAADA_HEIGHT_REFERENCE' >&2; exit 1 ;;
esac
if [[ -n ${SAADA_BARO_NOISE:-} ]]; then
  [[ ${SAADA_HEIGHT_REFERENCE:-firmware_default} == barometric ]] || { echo 'SAADA_BARO_NOISE requires SAADA_HEIGHT_REFERENCE=barometric' >&2; exit 1; }
  python3 - "${SAADA_BARO_NOISE}" <<'PYBARONOISE'
import math,sys
v=float(sys.argv[1])
if not math.isfinite(v) or not .01<=v<=15: raise SystemExit('SAADA_BARO_NOISE must be in EKF2_BARO_NOISE range [0.01, 15]')
PYBARONOISE
fi
source "$ROOT/scripts/simulation/select_environment.sh"
select_inspection_environment "${ENVIRONMENT_ARGS[@]}"
if [[ -n ${SAADA_BARO_NOISE:-} && $(basename "$MAP") != residence_saada.glb ]]; then
  echo 'SAADA_BARO_NOISE is Saada-only' >&2; exit 1
fi
# Validate configuration before Docker/GPU startup. No eval of YAML/shell text.
profile_args=("$MAP" --shell --prepare-metadata)
if [[ -n ${ENVIRONMENT_CONFIG:-} ]]; then profile_args+=(--config "$ENVIRONMENT_CONFIG"); fi
profile_output=$(python3 "$ROOT/scripts/navigation/environment_config.py" "${profile_args[@]}")
mapfile -t profile <<< "$profile_output"
NAV_CONFIG=${profile[0]}
if [[ $(basename "$MAP") == residence_saada.glb && ${MISSION_PROFILE:-complete} == complete && ${UAS_SORTIE_CHILD:-0} != 1 && ${SITL_TEST_REVISITS:-0} != 1 ]]; then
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
  command -v nvidia-smi >/dev/null || { echo 'nvidia-smi absent : accès NVIDIA WSL requis.' >&2; exit 1; }
  NVIDIA_GPU_ID=$(nvidia-smi --query-gpu=uuid,name --format=csv,noheader |
    python3 -c 'import sys; matches=[line.split(",", 1)[0].strip() for line in sys.stdin if "RTX 4060" in line]; print(matches[0] if matches else "")')
  [[ -n $NVIDIA_GPU_ID ]] || { echo 'Aucune RTX 4060 détectée.' >&2; exit 1; }
  export NVIDIA_GPU_ID
fi
echo "[GPU] NVIDIA_GPU_ID=$NVIDIA_GPU_ID ; YOLO=cuda:0 (RTX 4060 vérifiée au démarrage)"
[[ ${HEADLESS:-0} == 1 || -n ${DISPLAY:-} ]] || { echo 'DISPLAY absent : lance ce script dans Ubuntu WSL avec WSLg actif.' >&2; exit 1; }
[[ -s models/yolo/yolo_earthen_v11.pt ]] || { echo 'Poids YOLO manquants.' >&2; exit 1; }
export UAS_SIM_CONTAINER=uas_sim
export UAS_OBSTACLE_TMUX_SESSION=uas_obstacle
if tmux has-session -t uas_obstacle 2>/dev/null; then
  echo 'Une simulation existe déjà. Arrête-la avec bash scripts/simulation/stop_simulation.sh.' >&2
  exit 1
fi
[[ ${MISSION_TIMEOUT:-0} =~ ^[0-9]+$ ]] || { echo "MISSION_TIMEOUT doit être un entier >= 0" >&2; exit 1; }
for value in "${STARTUP_TIMEOUT:-600}" "${FINISH_GRACE:-20}" "${TEXTURE_SIZE:-4096}"; do
  [[ $value =~ ^[1-9][0-9]*$ ]] || { echo 'Les délais doivent être des entiers positifs.' >&2; exit 1; }
done
RUN="full_inspection_$(date +%Y%m%d_%H%M%S)_$$"
OUT="$ROOT/rosbags/$RUN"
COUT="/home/uas/rosbags/$RUN"
mkdir -p "$OUT"
record_stage() {
  python3 - "$OUT/stages.jsonl" "$1" <<'PYSTAGE'
import json,sys,time
with open(sys.argv[1], 'a') as stream:
    stream.write(json.dumps(dict(stage=sys.argv[2], wall_time=time.time(), monotonic=time.monotonic()))+'\n')
PYSTAGE
}
export MISSION_PROFILE=${MISSION_PROFILE:-complete}
[[ $MISSION_PROFILE == complete || $MISSION_PROFILE == short ]] || { echo "MISSION_PROFILE must be complete or short" >&2; exit 1; }
UAS_RECORD_RAW_CAMERA=${UAS_RECORD_RAW_CAMERA:-1}
[[ $UAS_RECORD_RAW_CAMERA == 0 || $UAS_RECORD_RAW_CAMERA == 1 ]] || { echo 'UAS_RECORD_RAW_CAMERA must be 0 or 1' >&2; exit 1; }
export CAMERA_PROFILE=${CAMERA_PROFILE:-inspection}
export PERFORMANCE_PROFILE=${PERFORMANCE_PROFILE:-fluide}
python3 scripts/simulation/camera_profiles.py --camera "$CAMERA_PROFILE" --quality "$PERFORMANCE_PROFILE" > "$OUT/camera_profile.json"
record_stage selected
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
cp -- "$MAP" "$OUT/environment.glb"
printf '%s\n' "$MAP" > "$OUT/environment_source.txt"
python3 - "$NAV_CONFIG" "$OUT/navigation_config.yaml" "$MAP_POSE" "$PX4_GZ_MODEL_POSE" \
  "$TAKEOFF_X" "$TAKEOFF_Y" "$TAKEOFF_Z" "$FACADE_X_MIN" "$FACADE_X_MAX" "$WALL_Y" "$ALT_MIN" "$ALT_MAX" "$STANDOFF_D" <<'PYCONFIG'
import sys, json, os
sys.path.insert(0, 'scripts/navigation')
from safety.config import load_config
cfg = load_config(sys.argv[1])
cfg['simulation'] = dict(speed_factor=float(os.environ['UAS_SIM_SPEED']))
if cfg['environment'].get('id') == 'residence_saada':
    cfg['simulation']['px4_height_reference'] = os.environ.get('SAADA_HEIGHT_REFERENCE','firmware_default')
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
if [[ $CAMERA_PROFILE == exploration && $MISSION_PROFILE != short && $(basename "$MAP") == residence_saada.glb ]]; then
  STANDOFF_D=9.7
fi
touch "$OUT/Xauthority"
[[ ! -f ${XAUTHORITY:-$HOME/.Xauthority} ]] || cp -- "${XAUTHORITY:-$HOME/.Xauthority}" "$OUT/Xauthority"
# Override the Xauthority mount without creating files in the user's home.
export UAS_GUI_AUTH="$OUT/Xauthority"
OVERRIDE="$OUT/gui.compose.yml"
cat > "$OVERRIDE" <<'EOF'
services:
  sim_stack:
    volumes:
      - ${UAS_GUI_AUTH}:/home/uas/.Xauthority:ro
EOF
if [[ -d /mnt/wslg ]]; then
  cat >> "$OVERRIDE" <<'EOF'
      - /mnt/wslg:/mnt/wslg
EOF
fi
if [[ -c /dev/dxg && -d /usr/lib/wsl/lib ]]; then
  cat >> "$OVERRIDE" <<'EOF'
      - /usr/lib/wsl/lib:/usr/lib/wsl/lib:ro
      - /usr/lib/wsl/drivers:/usr/lib/wsl/drivers:ro
    environment:
      LD_LIBRARY_PATH: /usr/lib/wsl/lib
      MESA_LOADER_DRIVER_OVERRIDE: d3d12
      QT_QPA_PLATFORM: xcb
EOF
fi
COMPOSE=(docker compose --project-directory "$ROOT" -f docker/docker-compose.yml -f "$OVERRIDE" --profile sim)
STARTED=0
RESOURCE_MONITOR_PID=
finish() {
  local result=$?
  local original_result=$result export_status=not_attempted
  record_stage cleanup_started || true
  trap - EXIT
  # Repeated Ctrl+C must not interrupt rosbag's writer during finalization.
  trap '' INT TERM
  if (( STARTED )); then
    local safe_stop=0
    # Keep PX4, MAVROS, camera and recorder alive throughout landing.
    if docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/navigation/land_and_wait.py --timeout 120 --config '$COUT/navigation_config.yaml'" > "$OUT/landing.log" 2>&1; then
      safe_stop=1
    else
      echo "Atterrissage non confirmé : simulation conservée pour récupération. Voir $OUT/landing.log" >&2
      result=1
    fi
    docker cp uas_sim:/tmp/gz_server.log "$OUT/gazebo.log" 2>/dev/null || true
    docker cp uas_sim:/tmp/gz_gui.log "$OUT/gazebo_gui.log" 2>/dev/null || true
    docker cp uas_sim:/home/uas/.gz/rendering/ogre2.log "$OUT/ogre2.log" 2>/dev/null || true
    docker cp uas_sim:/tmp/gz_server_glxinfo.log "$OUT/server_glxinfo.log" 2>/dev/null || true
    for window in px4_gz mavros camera_bridge; do
      tmux capture-pane -p -S -200 -t "uas_obstacle:$window" > "$OUT/${window}_tmux.log" 2>/dev/null || true
    done
    echo 'Arrêt de l’enregistrement et export vidéo…'
    if docker exec uas_sim bash /home/uas/scripts/simulation/cleanup_runtime.sh --recorders-only; then
      if (( safe_stop )); then bash scripts/simulation/stop_simulation.sh || true; fi
      docker exec uas_sim python3 /home/uas/scripts/analysis/archive_px4_log.py "$COUT" > "$OUT/px4_archive.log" 2>&1 || result=1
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
          'buildings_planned','buildings_inspected','frames_captured','frames_valid_for_yolo',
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
  if [[ -n $RESOURCE_MONITOR_PID ]]; then
    kill "$RESOURCE_MONITOR_PID" 2>/dev/null || true
    wait "$RESOURCE_MONITOR_PID" 2>/dev/null || true
  fi
  python3 "$ROOT/scripts/analysis/write_run_status.py" "$OUT" --exit-code "$original_result" \
    --export-status "$export_status" || true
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
trap 'exit 130' INT
trap 'exit 143' TERM
python3 "$ROOT/scripts/analysis/monitor_resources.py" "$OUT/resources.jsonl" \
  --container uas_sim \
  > "$OUT/resources_monitor.log" 2>&1 &
RESOURCE_MONITOR_PID=$!
echo "Carte : $MAP"
echo "Journaux et résultats : $OUT"
echo 'Préparation Docker/PX4/ROS (la première compilation peut être longue)…'
"${COMPOSE[@]}" up -d sim_stack
record_stage container_ready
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
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; python3 /home/uas/scripts/analysis/check_gpu_runtime.py' > "$OUT/gpu_check.log" 2>&1 || {
  cat "$OUT/gpu_check.log" >&2
  exit 1
}
cat "$OUT/gpu_check.log"
echo 'Préparation visuelle haute fidélité : géométrie originale, UV et normales conservés…'
texture_size=${TEXTURE_SIZE:-4096}
cache_key=$(sha256sum "$OUT/environment.glb")
cache_key=${cache_key%% *}
cache_name="custom_map_${cache_key}_quality_v4_${texture_size}.glb"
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
# Preserve the firmware default. A reference change is an explicit experiment:
# it did NOT pass acceptance, and must not become a campaign default.
export PX4_STARTUP_SCRIPT=""
if [[ $(basename "$MAP") == residence_saada.glb && ( ${SAADA_HEIGHT_REFERENCE:-firmware_default} != firmware_default || -n ${SAADA_BARO_NOISE:-} ) ]]; then
  height_reference=0
  [[ $SAADA_HEIGHT_REFERENCE != gps ]] || height_reference=1
  startup_args=(--height-reference "$height_reference")
  [[ -z ${SAADA_BARO_NOISE:-} ]] || startup_args+=(--baro-noise "$SAADA_BARO_NOISE")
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
until docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; timeout 10 ros2 topic echo /camera/color/image_raw sensor_msgs/msg/Image --once --no-daemon --field width --qos-reliability best_effort' > "$OUT/camera_ready.log" 2>&1; do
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
# Start recording as soon as real frames arrive, even if telemetry startup fails.
record_stage rgb_ready
# Measure the actual Gazebo point-cloud publisher independently of its ROS
# bridge. This bounded source-side probe lets a preflight failure distinguish
# a silent Gazebo sensor from a GZ->ROS bridge or downstream consumer failure.
docker exec -d uas_sim bash -lc \
  "source /opt/ros/humble/setup.bash; source /opt/ros_gz_harmonic/local_setup.bash; timeout -s INT 20 gz topic --frequency -t /rgbd_camera/points > '$COUT/gz_points_frequency.log' 2>&1"
docker exec -d uas_sim bash -lc "source /opt/ros/humble/setup.bash; exec python3 /home/uas/scripts/analysis/monitor_simulation_time.py --requested '$UAS_SIM_SPEED' --output '$COUT/simulation_time.json' > '$COUT/simulation_time.log' 2>&1"
# Validate the real published calibration, not merely the generated XML.
docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/analysis/probe_rgb.py '$COUT/startup_rgb' --settings '$COUT/camera_profile.json' --duration 5" > "$OUT/calibration_check.log" 2>&1 || {
  cat "$OUT/calibration_check.log" >&2
  exit 1
}
BAG_TOPICS=(/clock /navigation/gazebo_pose_timing /navigation/frame_diagnostics /uas1/timesync_status /uas1/estimator_status /uas1/mavlink_source /gazebo/dynamic_pose /navigation/vehicle_pose /navigation/vehicle_velocity /inspection/coverage_plan /camera/color/camera_info /uas1/state /uas1/extended_state /uas1/imu/data /uas1/global_position/global /uas1/battery /path_follower/status /planner/revisit_status /planner/revisit_waypoints /planner/revisit_inspection_pairs /navigation/inspection_target_pair /inspection/processed_stamp /inspection/captured_frame /inspection/captured_depth /uas1/local_position/pose /uas1/local_position/velocity_local /uas1/setpoint_position/local /planned_path /planner/coverage_path /navigation/geofence /navigation/validated_path /navigation/actual_path /inspection/detections /inspection/capture_request /inspection/capture_result /inspection/capture_complete /inspection/frame_context /inspection/inference_result /inspection/work_status /inspection/navigation_work /inspection/revisit_context /planner/revisit_failed /tf /tf_static)
if [[ $UAS_RECORD_RAW_CAMERA == 1 ]]; then BAG_TOPICS+=(/camera/color/image_raw); fi
printf '{"record_raw_camera":%s}\n' "$([[ $UAS_RECORD_RAW_CAMERA == 1 ]] && echo true || echo false)" > "$OUT/recorder_profile.json"
docker exec -d uas_sim bash -lc '
source /opt/ros/humble/setup.bash
source /home/uas/ros2_ws/install/setup.bash
export PYTHONUNBUFFERED=1 PYTHONFAULTHANDLER=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
bag=$1; log=$2; shift 2
exec ros2 bag record --use-sim-time --storage sqlite3 -o "$bag" "$@" > "$log" 2>&1
' bash "$COUT/bag" "$COUT/recorder.log" "${BAG_TOPICS[@]}"
if ! docker exec uas_sim pgrep -x px4 >/dev/null; then
  echo 'Relance de PX4 sur le drone chargé après expiration du premier démarrage…'
  docker exec -d uas_sim bash -lc '
cd /home/uas/PX4-Autopilot/build/px4_sitl_default
export PX4_GZ_WORLD=custom_inspection_runtime PX4_SIM_MODEL=gz_x500_depth PX4_GZ_MODEL_NAME=x500_depth_0
extra=()
if [[ -r "$2" ]]; then extra=(-s "$2"); fi
exec bin/px4 -d "${extra[@]}" > "$1" 2>&1
' bash "$COUT/px4_restart.log" "$COUT/px4_startup.sh"
fi
until docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; timeout 10 ros2 topic echo /uas1/local_position/pose geometry_msgs/msg/PoseStamped --once --no-daemon --qos-reliability best_effort --field pose.position' > "$OUT/pose_ready.log" 2>&1; do
  if (( SECONDS >= deadline )); then
    echo "Télémétrie PX4 absente. Consulte $OUT/px4_gz.log et $OUT/mavros.log" >&2
    exit 1
  fi
  echo 'Images reçues ; attente de la position PX4…'
  sleep 2
done
# PX4's local height origin can differ from Gazebo's ground origin. Translate
# the map, fence and mission together before any obstacle checks or arming.
docker exec uas_sim bash -lc "source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/simulation/align_navigation_frame.py '$COUT/navigation_config.yaml'" > "$OUT/frame_alignment.log" 2>&1 || {
  cat "$OUT/frame_alignment.log" >&2
  exit 1
}
cat "$OUT/frame_alignment.log"
record_stage alignment_ready
sortie_checkpoint=""
if [[ -n ${SAADA_CHECKPOINT:-} ]]; then
  [[ $SAADA_CHECKPOINT == "$ROOT/"* ]] || { echo 'Checkpoint must be inside repository' >&2; exit 1; }
  sortie_checkpoint="/home/uas/${SAADA_CHECKPOINT#"$ROOT/"}"
fi
docker exec -e "SAADA_TEST_MODE=${SAADA_TEST_MODE:-0}" -e "SAADA_CHECKPOINT=$sortie_checkpoint" -e "SORTIE_MAX_POINTS=${SORTIE_MAX_POINTS:-}" uas_sim python3 /home/uas/scripts/navigation/preflight_city_coverage.py \
  "$COUT/navigation_config.yaml" --output "$COUT/coverage_preflight.json" --plan-output "$COUT/coverage_plan.json" > "$OUT/coverage_preflight.log" 2>&1 || {
  cat "$OUT/coverage_preflight.log" >&2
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
docker exec -d uas_sim bash -lc "source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; export PYTHONUNBUFFERED=1 PYTHONFAULTHANDLER=1; export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2; exec ros2 launch uas_earthen_inspection inspection_pipeline.launch.py detector_backend:=yolo flight_strategy:=revisit navigation_config:=$COUT/navigation_config.yaml run_dir:=$COUT explicit_capture_control:=true detector_output_topic:=$DETECTOR_OUTPUT_TOPIC > '$COUT/yolo.log' 2>&1"
echo 'Chargement de YOLO…'
deadline=$((SECONDS + ${STARTUP_TIMEOUT:-600}))
until grep -q 'Successfully loaded YOLOv11 model weights' "$OUT/yolo.log" 2>/dev/null; do
  if grep -qE 'Failed to load YOLO|Weights file not found|Traceback|process has died' "$OUT/yolo.log" 2>/dev/null || (( SECONDS >= deadline )); then
    tail -n 40 "$OUT/yolo.log" >&2
    docker exec uas_sim bash -lc 'ps -eo pid,ppid,stat,pcpu,pmem,args; free -h; nvidia-smi' > "$OUT/yolo_startup_diagnostics.log" 2>&1 || true
    echo "YOLO indisponible : consulte $OUT/yolo.log" >&2; exit 1
  fi
  sleep 2
done
record_stage yolo_ready
if [[ $SITL_TEST_REVISITS == 1 ]]; then
  docker exec -d uas_sim bash -lc "source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; exec python3 /home/uas/scripts/analysis/test_managed_revisit_sitl.py --report '$COUT/anomalies/inspection_report.json' > '$COUT/synthetic_relay.log' 2>&1"
fi
# Pass geometry as positional arguments so no shell text is interpolated.
docker exec -d uas_sim bash -lc '
source /opt/ros/humble/setup.bash
export PYTHONPATH=${PYTHONPATH:-}:/home/uas/scripts
export PYTHONUNBUFFERED=1
export FASTRTPS_DEFAULT_PROFILES_FILE=/home/uas/fastdds_udp.xml
log=$1; shift
exec ros2 launch /home/uas/scripts/navigation/navigation_launch.py has_depth:=true explicit_capture_control:=true land_on_completion:=true "$@" > "$log" 2>&1
' bash "$COUT/navigation.log" "max_flight_z_m:=$MAX_FLIGHT_Z" \
  "environment_config:=$COUT/navigation_config.yaml" "environment_glb:=$COUT/environment.glb" \
  "facade_x_min:=${FACADE_X_MIN:--4.5}" "facade_x_max:=${FACADE_X_MAX:-4.5}" \
  "wall_y:=${WALL_Y:-11.978}" "standoff_d:=${STANDOFF_D:-2.5}" \
  "alt_min:=${ALT_MIN:-2.0}" "alt_max:=${ALT_MAX:-5.5}" \
  "takeoff_x:=${TAKEOFF_X:-0.0}" "takeoff_y:=${TAKEOFF_Y:-9.228}" "takeoff_z:=${TAKEOFF_Z:-2.0}"
record_stage mission_started
echo 'Images caméra et position PX4 reçues ; mission simulée en cours. Ctrl+C arrête et exporte aussi la vidéo.'
echo "Suivi : tail -f '$OUT/navigation.log' '$OUT/yolo.log'"
deadline=0
if (( ${MISSION_TIMEOUT:-0} > 0 )); then deadline=$((SECONDS + MISSION_TIMEOUT)); fi
while (( deadline == 0 || SECONDS < deadline )); do
  if [[ -s $OUT/simulation_time.log ]]; then
    sim_report=$(tail -n 1 "$OUT/simulation_time.log")
    if [[ $sim_report != "${last_sim_report:-}" ]]; then echo "$sim_report"; last_sim_report=$sim_report; fi
  fi
  if grep -qE 'process has died|Traceback|Flight envelope violated|refusing to arm|\[REVISIT\] Planning failed' "$OUT/navigation.log" "$OUT/yolo.log" 2>/dev/null; then
    tail -n 45 "$OUT/navigation.log" "$OUT/yolo.log" >&2
    echo "Erreur critique : consulte $OUT/navigation.log et $OUT/yolo.log. Atterrissage avant arrêt." >&2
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
  sleep 2
done
echo 'Durée maximale atteinte : atterrissage puis export de la vidéo partielle.' >&2
exit 124
