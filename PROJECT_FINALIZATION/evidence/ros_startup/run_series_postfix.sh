#!/bin/bash
# 50 ground cycles after ISS-60/63/64 fixes (the 16 old cycles are not comparable).
M=cc43ea51-62aa-4deb-9344-054cbceef3aa; S=/home/amine/Project/PROJECT_FINALIZATION/evidence/ros_startup
cd /home/amine/Project/Autonomous-Drone-Inspection
trap 'systemctl --user start appdrone-executor' EXIT
systemctl --user stop appdrone-executor
STARTUP_CYCLES_ID=$M bash scripts/analysis/startup_cycles.sh 50 $S/series_50_postfix $PWD/rosbags/app_missions/$M/navigation_config.json > $S/series_50_postfix.log 2>&1
