#!/bin/bash
# Usage: gpu_watch.sh <log.csv> <pid>
# Records temperature, VRAM and RAM every 5 s while <pid> lives, and stops the
# training before the machine, which also hosts the public site, is in danger.
set -euo pipefail
log=$1 pid=$2
max_temperature=${MAX_GPU_TEMPERATURE:-87} min_ram_mb=${MIN_RAM_MB:-2000}
echo "time,temperature_c,vram_used_mb,gpu_percent,power_w,ram_available_mb" > "$log"
hot=0
while kill -0 "$pid" 2> /dev/null; do
  gpu=$(nvidia-smi --query-gpu=temperature.gpu,memory.used,utilization.gpu,power.draw --format=csv,noheader,nounits | tr -d ' ')
  ram=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
  echo "$(date +%T),$gpu,$ram" >> "$log"
  # Three readings in a row: a single peak is not a reason to lose the training.
  if ((${gpu%%,*} >= max_temperature || ram < min_ram_mb)); then hot=$((hot + 1)); else hot=0; fi
  if ((hot >= 3)); then
    echo "Training stopped: GPU ${gpu%%,*} C, $ram MB of RAM available" | tee -a "$log.stopped" >&2
    kill "$pid"
    exit 1
  fi
  sleep 5
done
