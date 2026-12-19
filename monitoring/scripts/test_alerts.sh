#!/bin/bash
# Replay each alert rule on made-up series: one case that must fire, one that must not.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
python=${1:-python3}
folder=$(mktemp -d)
trap 'rm -rf "$folder"' EXIT
"$python" grafana/alert_cases.py "$folder"
chmod -R a+rX "$folder"
docker run --rm --network none -v "$folder:/t:ro" -w /t --entrypoint promtool \
  prom/prometheus:v3.17.0 test rules --diff tests.json
echo "$(grep -c eval_time "$folder/tests.json") cases checked, $(grep -c '"alert"' "$folder/rules.json") alerts"
