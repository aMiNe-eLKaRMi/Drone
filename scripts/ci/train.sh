#!/bin/bash
# Usage: train.sh <quick|full> <output folder>
set -euo pipefail
mode=$1 out=$2
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
home=$HOME/.local/share/residia-mlops
# Flight photos and the 3D model are too large for Git: they stay on this machine.
simulator=${SIMULATOR_DATA:-$HOME/Project/Drone/Autonomous-Drone-Inspection}
reference=$simulator/data/reference_defects
export MLFLOW_TRACKING_URI=${MLFLOW_TRACKING_URI:-http://127.0.0.1:5000} YOLO_CONFIG_DIR=$home
python=$home/train-env/bin/python
export PATH=$PATH:/usr/lib/wsl/lib # nvidia-smi, absent from the PATH of the runner
cd "$repo/mlops"
# One dataset folder per content: changing the annotations builds a new version.
key=$(cat training/build_dataset.py ../ai_evaluation/blender/{defects_world,photos}.json \
  "$reference/inventory.json" | sha256sum | cut -c1-12)
dataset=$home/datasets/saada_$key
if [[ ! -f $dataset/manifest.json ]]; then
  rm -rf "$dataset.partial"
  "$python" -m training.build_dataset --reference "$reference" --output "$dataset.partial" \
    --scene "$simulator/gazebo_simulation/worlds/environments/residence_saada.glb"
  sed -i "s#^path: .*#path: $dataset#" "$dataset.partial/data.yaml"
  mv "$dataset.partial" "$dataset"
fi
free_gpu=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits)
[[ $mode == quick || $free_gpu -ge 5500 ]] || { echo "Only $free_gpu MB of GPU memory free" >&2; exit 1; }
ln -sf "$home/yolo11n.pt" "$home/yolo11s.pt" . 2> /dev/null || true
mkdir -p "$(dirname "$out")"
resources=$out.resources.csv # outside "$out", which the training empties first
"$python" -m training.train --dataset "$dataset" --out "$out" --mode "$mode" &
training=$!
"$repo/scripts/ci/gpu_watch.sh" "$resources" "$training" &
watch=$!
status=0
wait "$training" || status=$?
wait "$watch" || true
mkdir -p "$out" && mv "$resources" "$out/resources.csv"
python3 - "$out/resources.csv" <<'PY'
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1])))
peak = lambda name: max(float(row[name]) for row in rows)
if rows:
    print(f"Resources: GPU {peak('temperature_c'):.0f} C, VRAM {peak('vram_used_mb'):.0f} MB,",
          f"lowest free RAM {min(float(r['ram_available_mb']) for r in rows):.0f} MB")
PY
exit "$status"
