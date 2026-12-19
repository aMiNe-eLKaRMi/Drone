#!/bin/bash
# Simulator tests in throwaway containers of the ROS 2 image: read-only sources, no
# network, no simulation started. Three groups run at the same time.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../Autonomous-Drone-Inspection"
logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT
group() {
  docker run --rm --network none --cpus 5 --memory 3g -v "$PWD:/src:ro" \
    --entrypoint bash uas/sim_stack:latest -c \
    'source /opt/ros/humble/setup.bash; cd /src; export PYTHONPATH=scripts/navigation:$PYTHONPATH
     python3 -m pytest -q -p no:cacheprovider -p no:warnings "$@"' _ "${@:2}" > "$logs/$1" 2>&1
}
mapfile -t files < <(ls tests/navigation/test_*.py)
half=$(((${#files[@]} + 1) / 2))
pids=()
group navigation-1 "${files[@]:0:half}" & pids+=($!)
group navigation-2 "${files[@]:half}" & pids+=($!)
group analysis-simulation tests/analysis tests/simulation & pids+=($!)
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
tail -n 12 "$logs"/*
exit $status
