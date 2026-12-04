#!/bin/bash
# Phase 6 experiments (GPU). Do not run during a flight or during the startup-cycle series.
W='\\wsl.localhost\FedoraLinux-44\home\amine\Project'
ONLY=${1:-baseline,det_ft,seg}
docker run --rm --gpus all --shm-size 2g \
  -v "$W\\ai_evaluation\\datasets\\ozgenel_crack_segmentation_v1\\yolo:/data" \
  -v "$W\\ai_evaluation\\datasets\\ozgenel_crack_segmentation_v1\\extracted:/raw:ro" \
  -v "$W\\Autonomous-Drone-Inspection\\models\\yolo:/models:ro" \
  -v "$W\\Autonomous-Drone-Inspection\\scripts\\evaluation:/code:ro" \
  -v "$W\\ai_evaluation\\real_world\\crack_seg_experiments:/out" \
  --entrypoint bash uas/sim_stack:latest -lc "cd /out && python3 -I /code/real_crack_experiments.py --only $ONLY" \
  >> /home/amine/Project/ai_evaluation/real_world/crack_seg_experiments.log 2>&1
echo "exit=$?" >> /home/amine/Project/ai_evaluation/real_world/crack_seg_experiments.log
