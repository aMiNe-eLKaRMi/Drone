#!/bin/bash
# Phase 6: independent evaluation of yolo_saada_ft1.pt on real crack patches.
W='\\wsl.localhost\FedoraLinux-44\home\amine\Project'
docker run --rm --gpus all \
  -v "$W\\ai_evaluation\\datasets\\ozgenel_concrete_crack_v2\\extracted:/data:ro" \
  -v "$W\\Autonomous-Drone-Inspection\\models\\yolo:/models:ro" \
  -v "$W\\Autonomous-Drone-Inspection\\scripts\\evaluation:/code:ro" \
  -v "$W\\ai_evaluation\\real_world:/out" \
  --entrypoint bash uas/sim_stack:latest -lc \
  "python3 -I /code/eval_real_crack_patches.py --data /data --weights /models/yolo_saada_ft1.pt --out /out/ozgenel_ft1 --batch 64" \
  > /home/amine/Project/ai_evaluation/real_world/ozgenel_ft1.log 2>&1
echo "exit=$?" >> /home/amine/Project/ai_evaluation/real_world/ozgenel_ft1.log
