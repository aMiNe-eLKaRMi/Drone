#!/bin/bash
# Real SITL flight (arming, 3 points, return to H) with the image without onboard AI,
# 4 Dec. 2026. Same launcher and parameters as the ground cycles, without diagnostic mode.
# The executor is paused during the flight (no concurrent mission) and restarted at the end.
set -uo pipefail
ROOT=/home/amine/Project/Autonomous-Drone-Inspection; D=/home/amine/Project/PROJECT_FINALIZATION/evidence/ros_startup/flight_no_onboard_ai
# Startup-cycle test mission (not a user mission): its plan.json is sealed to this ID.
M=cc43ea51-62aa-4deb-9344-054cbceef3aa; MD=$ROOT/rosbags/app_missions/$M
cd "$ROOT"
if pgrep -f 'scripts/run_full_inspection.sh' >/dev/null; then echo "un lanceur tourne déjà : abandon" | tee -a "$D/flight.log"; exit 3; fi
# The flight updates the mission state: keep a copy, restore it afterwards (ground cycles expect completed=0).
mkdir -p "$D/mission_state_before" "$D/mission_state_after"
cp -p "$MD/checkpoint.json" "$MD/live.json" "$D/mission_state_before/"
restore() {
  cp -p "$MD/checkpoint.json" "$MD/live.json" "$D/mission_state_after/" 2>/dev/null
  cp -p "$D/mission_state_before/checkpoint.json" "$D/mission_state_before/live.json" "$MD/"
  systemctl --user start appdrone-executor
  echo "mission state restored; executor: $(systemctl --user is-active appdrone-executor)" >> "$D/flight.log"
}
trap restore EXIT
systemctl --user stop appdrone-executor
before=$(ls -d rosbags/full_inspection_* | sort | tail -1)
date -u +"start %FT%TZ" >> "$D/flight.log"
env MISSION_PROFILE=targeted ENVIRONMENT_CONFIG="$ROOT/rosbags/app_missions/$M/navigation_config.json" \
    HEADLESS=1 UAS_SIM_SPEED=1 UAS_GZ_RENDERER=software UAS_EXECUTOR_DOCKER_SIDELOAD=1 MISSION_TIMEOUT=1800 \
    UAS_SIM_IMAGE=uas/sim_stack:no_onboard_ai_20261204 \
    SAADA_CHECKPOINT="$ROOT/rosbags/flight_validation_no_onboard_ai_20261204/coverage_checkpoint.json" APP_MISSION_ID="$M" APP_STOP_REQUEST_FILE="$D/stop.request" \
    timeout 2700 bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb >> "$D/flight.log" 2>&1
code=$?
run=$(ls -d rosbags/full_inspection_* | sort | tail -1); [[ $run == "$before" ]] && run=none
echo "exit=$code run=$run $(date -u +%FT%TZ)" >> "$D/flight.log"
UAS_SIM_CONTAINER=uas_sim UAS_OBSTACLE_TMUX_SESSION=uas_obstacle bash scripts/simulation/stop_simulation.sh >> "$D/stop.log" 2>&1 || true
