#!/bin/bash
# Export the champion of the registry: usage export_model.sh <output folder>
set -euo pipefail
home=$HOME/.local/share/residia-mlops
export MLFLOW_TRACKING_URI=${MLFLOW_TRACKING_URI:-http://127.0.0.1:5000} YOLO_CONFIG_DIR=$home
cd "$(dirname "${BASH_SOURCE[0]}")/../../mlops"
rm -rf "$1"
"$home/train-env/bin/python" -m training.export --out "$1" --cache "$home/handoff/exports" \
  --photos "${SIMULATOR_DATA:-$HOME/Project/Drone/Autonomous-Drone-Inspection}/data/reference_defects/images"
