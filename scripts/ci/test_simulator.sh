#!/bin/bash
# Simulator tests in throwaway containers of the ROS 2 image: read-only sources, no
# network, no simulation started. Three groups run at the same time.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../Autonomous-Drone-Inspection"
# The 3D models are too large for Git (or stored with LFS, whose free quota is small):
# link the copies of this machine, after checking the one that is versioned.
data=${SIMULATOR_DATA:-$HOME/Project/Drone/Autonomous-Drone-Inspection}
worlds=gazebo_simulation/worlds
if [[ ! $PWD -ef $data ]]; then
  model=$worlds/environments/residence_saada.glb
  expected=$(git show "HEAD:./$model" | sed -n 's/^oid sha256://p')
  actual=$(sha256sum "$data/$model" | cut -d' ' -f1)
  [[ $actual == "$expected" ]] || { echo "residence_saada.glb differs from the version in Git" >&2; exit 1; }
  (cd "$data" && find "$worlds" -name '*.glb') | while read -r file; do
    mkdir -p "$(dirname "$file")"
    ln -f "$data/$file" "$file"
  done
fi
logs=$(mktemp -d)
cleanup() {
  rm -rf "$logs"
  # Only the links of the checkout are removed, never the files of SIMULATOR_DATA.
  [[ $PWD -ef $data ]] || find "$worlds" -name '*.glb' -links +1 -delete
}
trap cleanup EXIT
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
