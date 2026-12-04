#!/bin/bash
# 12 ground cycles with the candidate image without torch/YOLO (4 Dec. 2026),
# before any change of uas/sim_stack:latest. Usage: bash run_series_capture_only.sh [CYCLES] [DIR]
M=cc43ea51-62aa-4deb-9344-054cbceef3aa; S=/home/amine/Project/PROJECT_FINALIZATION/evidence/ros_startup
N=${1:-12}; D=${2:-series_12_capture_only}
cd /home/amine/Project/Autonomous-Drone-Inspection
trap 'systemctl --user start appdrone-executor' EXIT
systemctl --user stop appdrone-executor
export UAS_SIM_IMAGE=${UAS_SIM_IMAGE:-uas/sim_stack:no_onboard_ai_20261204}
# 12 cycles x ~1.5 GB + the 15 GB flight floor (resource_preflight): same intent as the 60 GB default sized for 50 cycles.
export MIN_FREE_C_GB=${MIN_FREE_C_GB:-35}
STARTUP_CYCLES_ID=$M bash scripts/analysis/startup_cycles.sh "$N" "$S/$D" "$PWD/rosbags/app_missions/$M/navigation_config.json" > "$S/$D.log" 2>&1
