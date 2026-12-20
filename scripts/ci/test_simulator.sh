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
# pytest-cov is mounted next to the image, which is the one that flies: it stays unchanged.
# uv pip install --target ... --python-version 3.10 --no-deps pytest-cov==5.0.0 coverage==7.10.7 tomli
plugins=$HOME/.local/share/residia-mlops/simulator-cov
group() {
  docker run --rm --network none --cpus 4 --memory 2g -v "$PWD:/src:ro" \
    -v "$plugins:/cov:ro" -v "$logs:/out" -e "COVERAGE_FILE=/out/.coverage.$1" \
    --entrypoint bash uas/sim_stack:latest -c \
    'source /opt/ros/humble/setup.bash; cd /src; export PYTHONPATH=scripts/navigation:$PYTHONPATH:/cov
     python3 -m pytest -q -p no:cacheprovider -p no:warnings --cov=scripts --cov=src --cov-report= "$@"' _ "${@:2}" > "$logs/$1" 2>&1
}
mapfile -t files < <(ls tests/navigation/test_*.py)
pids=()
for part in 0 1 2 3; do
  mine=()
  for i in "${!files[@]}"; do ((i % 4 == part)) && mine+=("${files[$i]}"); done
  group "navigation-$part" "${mine[@]}" & pids+=($!)
done
group analysis-simulation tests/analysis tests/simulation & pids+=($!)
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
tail -n 12 "$logs"/{navigation-{0..3},analysis-simulation}
mkdir -p coverage-reports
docker run --rm --network none -v "$PWD:/src:ro" -v "$plugins:/cov:ro" -v "$logs:/out" \
  -e PYTHONPATH=/cov -e COVERAGE_FILE=/out/.coverage -w /src --entrypoint bash uas/sim_stack:latest -c \
  'python3 -m coverage combine -q /out && python3 -m coverage xml -q -o /out/coverage.xml &&
   python3 -m coverage report | tail -1 && chmod a+r /out/coverage.xml' || status=1
sed "s#<source>/src</source>#<source>.</source>#" "$logs/coverage.xml" > coverage-reports/coverage.xml || status=1
exit $status
