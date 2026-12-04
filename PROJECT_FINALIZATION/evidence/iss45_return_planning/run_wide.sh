#!/bin/bash
# Wide before/after benchmark (ISS-45). Same inputs for both code versions.
E=/home/amine/Project/PROJECT_FINALIZATION/evidence/iss45_return_planning
R=/home/amine/Project/Autonomous-Drone-Inspection/rosbags
# Python with numpy, scipy, PyYAML, pillow, libarchive-c (formerly PROJECT_FINALIZATION/dev_venv, removed 4 Dec. 2026).
PY=${PY:-python3}
RUNS="$R/full_inspection_20261130_213641_45004 $R/full_inspection_20261130_231839_72202 $R/full_inspection_20261130_205715_32648 $R/full_inspection_20261201_015447_100059"
ARGS="--drift 0.3,0.3,0.5 --starts 5 --gil-duty 0.8"
cd /home/amine/Project/Autonomous-Drone-Inspection && nice -n 19 $PY scripts/evaluation/bench_return_planning.py $RUNS $ARGS --worker thread-legacy --out $E/wide_before.json > $E/wide_before.log 2>&1
cd /home/amine/Project/Autonomous-Drone-Inspection && nice -n 19 $PY scripts/evaluation/bench_return_planning.py $RUNS $ARGS --worker process --out $E/wide_after.json > $E/wide_after.log 2>&1
echo done
