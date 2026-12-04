#!/bin/bash
# Phase 2: 50 ground start/stop cycles. Executor stopped during the series, restarted at the end.
M=cc43ea51-62aa-4deb-9344-054cbceef3aa
cd /home/amine/Project/Autonomous-Drone-Inspection
systemctl --user stop appdrone-executor
STARTUP_CYCLES_ID=$M bash scripts/analysis/startup_cycles.sh 50 /home/amine/Project/PROJECT_FINALIZATION/evidence/ros_startup/series_50 \
  $PWD/rosbags/app_missions/$M/navigation_config.json > /home/amine/Project/PROJECT_FINALIZATION/evidence/ros_startup/series_50.log 2>&1
systemctl --user start appdrone-executor
echo "series done; executor $(systemctl --user is-active appdrone-executor)" >> /home/amine/Project/PROJECT_FINALIZATION/evidence/ros_startup/series_50.log
