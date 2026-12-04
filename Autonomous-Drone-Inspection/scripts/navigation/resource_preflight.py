#!/usr/bin/env python3
"""Refuse to start a flight (or a training) when the machine cannot finish it.

Phase 10 / ISS-02-03: flights stopped on the in-flight memory guard
(MemAvailable < 3500 MB) and PX4 froze under memory or I/O pressure. This
check runs BEFORE Docker/GPU startup and refuses (exit 2) instead of
starting a sortie that would end on a safety return. It never frees or
deletes anything; it only measures.

Checks (thresholds overridable by environment, never disabled):
  * MemAvailable >= RESOURCE_MIN_MEM_MB (default 10500 = in-flight guard
    3500 + 6600 measured consumption of a sortie + 400 margin. Measured
    30 Nov 2026, software rendering, run full_inspection_20261130_024349_31023:
    MemAvailable 10232 -> min 3613 MB; Gazebo then flat at 3.6 GB, YOLO +0.8 GB
    once at its first inference. With GPU rendering the growth is unbounded
    (~320 MB/min, ISS-02) and no start threshold is sufficient);
  * free space on the run directory filesystem >= RESOURCE_MIN_RUN_DISK_GB (10);
  * free space on the Windows drive that holds the WSL/Docker virtual disks
    (/mnt/c) >= RESOURCE_MIN_HOST_DISK_GB (15): the VHDX grow there;
  * free NVIDIA memory >= RESOURCE_MIN_GPU_MB (2000) when nvidia-smi exists;
  * no YOLO training process running (`ultralytics`/`yolo train`).
Prints one JSON line with every measurement.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path


def mem_available_mb(meminfo=Path('/proc/meminfo')):
    for line in meminfo.read_text().splitlines():
        if line.startswith('MemAvailable:'):
            return int(line.split()[1])//1024
    raise RuntimeError('MemAvailable missing')


def free_gb(path):
    return shutil.disk_usage(path).free/1024**3


def gpu_free_mb():
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    values = [int(v) for v in out.stdout.split() if v.strip().isdigit()]
    return max(values) if out.returncode == 0 and values else None


def training_running():
    try:
        out = subprocess.run(['pgrep', '-af', 'yolo .*train|ultralytics.*train|train_ft'], capture_output=True, text=True, timeout=5)
    except OSError:
        return False
    return any('resource_preflight' not in line for line in out.stdout.splitlines())


def evaluate(measured, limits):
    refusals = []
    if measured['mem_available_mb'] < limits['mem_mb']:
        refusals.append(f"mémoire disponible {measured['mem_available_mb']} Mo < {limits['mem_mb']} Mo")
    if measured['run_disk_free_gb'] < limits['run_disk_gb']:
        refusals.append(f"disque des runs {measured['run_disk_free_gb']:.1f} Go < {limits['run_disk_gb']} Go")
    if measured['host_disk_free_gb'] is not None and measured['host_disk_free_gb'] < limits['host_disk_gb']:
        refusals.append(f"disque Windows C: {measured['host_disk_free_gb']:.1f} Go < {limits['host_disk_gb']} Go")
    if measured['gpu_free_mb'] is not None and measured['gpu_free_mb'] < limits['gpu_mb']:
        refusals.append(f"mémoire GPU libre {measured['gpu_free_mb']} Mo < {limits['gpu_mb']} Mo")
    if measured['training_running']:
        refusals.append('un entraînement YOLO est en cours (pas de vol pendant un entraînement)')
    return refusals


def main(run_dir):
    limits = dict(mem_mb=int(os.environ.get('RESOURCE_MIN_MEM_MB', 10500)),
                  run_disk_gb=float(os.environ.get('RESOURCE_MIN_RUN_DISK_GB', 10)),
                  host_disk_gb=float(os.environ.get('RESOURCE_MIN_HOST_DISK_GB', 15)),
                  gpu_mb=int(os.environ.get('RESOURCE_MIN_GPU_MB', 2000)))
    measured = dict(mem_available_mb=mem_available_mb(), run_disk_free_gb=round(free_gb(run_dir), 1),
                    host_disk_free_gb=round(free_gb('/mnt/c'), 1) if Path('/mnt/c').is_dir() else None,
                    gpu_free_mb=gpu_free_mb(), training_running=training_running())
    refusals = evaluate(measured, limits)
    print(json.dumps(dict(ok=not refusals, measured=measured, limits=limits, refusals=refusals), ensure_ascii=False))
    return 2 if refusals else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else '.'))
