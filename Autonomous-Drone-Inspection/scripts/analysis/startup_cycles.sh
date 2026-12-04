#!/usr/bin/env bash
# Phase 2 (ISS-03/41/50): controlled start/stop cycles of the full simulation
# stack WITHOUT arming. Each cycle runs run_full_inspection.sh in ground
# diagnostic mode (SAADA_GROUND_DIAGNOSTIC=1: communication preflight, never
# arms), lightweight evidence (SAADA_GROUND_DIAGNOSTIC_LIGHT=1), then stops the
# simulation and checks the host is clean. Results: one JSON line per cycle.
#
# Usage: startup_cycles.sh CYCLES OUT_DIR CONFIG_JSON
# Safety: refuses to start (or stops) when an AppDrone mission is active, when
# the executor service is running (it could launch a mission concurrently),
# or when C: (the WSL virtual disk host) has less than MIN_FREE_C_GB free.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CYCLES=${1:?cycles}; OUT=${2:?out dir}; CONFIG=${3:?navigation config json}
MIN_FREE_C_GB=${MIN_FREE_C_GB:-60}
mkdir -p "$OUT" "$ROOT/rosbags/app_missions/${STARTUP_CYCLES_ID:?STARTUP_CYCLES_ID requis}"
RESULTS="$OUT/cycles.jsonl"
GLB="$ROOT/gazebo_simulation/worlds/environments/residence_saada.glb"

free_c_gb() { df -BG --output=avail /mnt/c 2>/dev/null | tail -1 | tr -dc 0-9; }
clean_host() {
  UAS_SIM_CONTAINER=uas_sim UAS_OBSTACLE_TMUX_SESSION=uas_obstacle bash "$ROOT/scripts/simulation/stop_simulation.sh" >> "$OUT/stop.log" 2>&1 || true
  for _ in $(seq 1 30); do
    docker exec uas_sim pgrep -x px4 >/dev/null 2>&1 || docker exec uas_sim pgrep -x ruby >/dev/null 2>&1 || return 0
    sleep 2
  done
  return 1
}

# Evidence at the moment of a blocked preflight (the stack is gone afterwards).
probe_when_blocked() {
  local cycle=$1 before=$2 deadline=$((SECONDS+900)) run="" first=""
  while (( SECONDS < deadline )); do
    run=$(ls -d "$ROOT"/rosbags/full_inspection_* 2>/dev/null | sort | tail -1)
    if [[ -n $run && $run != "$before" && -f $run/navigation.log ]]; then
      grep -q 'COMMUNICATION PREFLIGHT PASSED' "$run/navigation.log" && return 0
      if [[ -z $first ]] && grep -q -e 'Preflight blocked' -e 'Waiting for communication preflight' "$run/navigation.log"; then first=$SECONDS; fi
      if [[ -n $first ]] && (( SECONDS - first > 30 )); then
        {
          echo "== $(date -u +%FT%TZ) cycle $cycle : prévol non validé après 30 s"
          tail -n 3 "$run/navigation.log" | cut -c1-600
          docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; source /opt/ros_gz_harmonic/local_setup.bash 2>/dev/null;
            echo "-- gz topics (camera)"; timeout 10 gz topic -l | grep -i -E "rgbd|depth|image"
            echo "-- gz depth info"; timeout 10 gz topic -i -t /rgbd_camera/depth_image
            echo "-- gz depth 1 message"; timeout 8 gz topic -e -n 1 -t /rgbd_camera/depth_image | head -c 300; echo
            echo "-- ros nodes"; timeout 15 ros2 node list
            echo "-- ros depth"; timeout 15 ros2 topic info -v /camera/depth/image_raw | head -40
            echo "-- ros hz depth"; timeout 12 ros2 topic hz /camera/depth/image_raw --window 5 2>&1 | head -6
            echo "-- processes"; ps -eo pid,etimes,pcpu,rss,args | grep -E "python3|parameter_bridge|px4|mavros" | grep -v grep | cut -c1-200' 2>&1
        } > "$OUT/probe_cycle_$(printf %02d "$cycle").txt"
        return 0
      fi
    fi
    sleep 3
  done
}

# Resumable: continue after the cycles already recorded (WSL may be shut down).
first=$(( $( [[ -f $RESULTS ]] && wc -l < "$RESULTS" || echo 0 ) + 1 ))
for i in $(seq "$first" "$CYCLES"); do
  if systemctl --user is-active --quiet appdrone-executor; then
    echo "cycle $i: exécuteur actif, arrêt de la série (aucune mission ne doit pouvoir démarrer en parallèle)" | tee -a "$OUT/series.log"; break
  fi
  free=$(free_c_gb)
  if [[ -z $free || $free -lt $MIN_FREE_C_GB ]]; then
    echo "cycle $i: espace libre C: ${free:-?} Go < ${MIN_FREE_C_GB} Go, arrêt de la série" | tee -a "$OUT/series.log"; break
  fi
  clean_host || { echo "cycle $i: hôte non propre avant démarrage, arrêt" | tee -a "$OUT/series.log"; break; }
  before=$(ls -d "$ROOT"/rosbags/full_inspection_* 2>/dev/null | sort | tail -1)
  started=$(date +%s)
  probe_when_blocked "$i" "$before" &
  probe_pid=$!
  env MISSION_PROFILE=targeted ENVIRONMENT_CONFIG="$CONFIG" SAADA_GROUND_DIAGNOSTIC=1 SAADA_GROUND_DIAGNOSTIC_LIGHT=1 \
      HEADLESS=1 UAS_SIM_SPEED=1 UAS_GZ_RENDERER=software UAS_EXECUTOR_DOCKER_SIDELOAD=1 MISSION_TIMEOUT=420 \
      SAADA_CHECKPOINT="$ROOT/rosbags/app_missions/$STARTUP_CYCLES_ID/checkpoint.json" APP_MISSION_ID="${STARTUP_CYCLES_ID:?}" APP_STOP_REQUEST_FILE="$OUT/stop.request" \
      timeout 1200 bash "$ROOT/scripts/run_full_inspection.sh" "$GLB" > "$OUT/cycle_$(printf %02d "$i").log" 2>&1
  code=$?
  ended=$(date +%s)
  kill "$probe_pid" 2>/dev/null; wait "$probe_pid" 2>/dev/null
  run=$(ls -d "$ROOT"/rosbags/full_inspection_* 2>/dev/null | sort | tail -1)
  [[ $run == "$before" ]] && run=""
  clean_host; clean=$?
  python3 "$ROOT/scripts/analysis/classify_startup_cycle.py" --cycle "$i" --exit-code "$code" \
      --duration "$((ended-started))" --run "${run:-none}" --host-clean "$((clean==0))" \
      --free-c-gb "$(free_c_gb)" >> "$RESULTS"
  tail -1 "$RESULTS"
done
echo "série terminée : $(wc -l < "$RESULTS") cycles" | tee -a "$OUT/series.log"
