#!/bin/bash
# Usage: run.sh <inference|backend> <port> <output folder> [check_results.py options]
# Loads the isolated validation environment only, never production or a simulation.
set -euo pipefail
plan=$1 port=$2 out=$3
shift 3
[[ $port == 8010 || $port == 8011 ]] || { echo "Port $port refused: validation environment only" >&2; exit 2; }
cd "$(dirname "${BASH_SOURCE[0]}")/.."
tools=${JMETER_HOME:-$HOME/.local/share/residia-mlops/jmeter/apache-jmeter-5.6.3}
export JAVA_HOME=${JAVA_HOME:-$HOME/.local/share/residia-mlops/jmeter/jre}
secrets=${RESIDIA_SECRETS:-$HOME/.config/residia-mlops}
# A private file, so that no secret appears in the process list or in the logs.
properties=$(mktemp)
trap 'rm -f "$properties"' EXIT
printf 'api_key=%s\ndemo_password=%s\n' "$(<"$secrets/inference_api_key")" \
  "${DEMO_PASSWORD:-DemoResidia2026!}" > "$properties"
case $plan in
  inference) file=performance/test.jmx ;;
  backend) file=performance/backend.jmx ;;
  *) echo "Unknown plan: $plan" >&2; exit 2 ;;
esac
[[ ! -e $out ]] || { echo "$out already exists" >&2; exit 2; }
mkdir -p "$out"
# Warm-up, not measured: first requests load the code and open the connections.
"$tools/bin/jmeter" -n -q "$properties" -t "$file" -Jport="$port" -Jusers=2 -Jrampup=1 -Jloops=3 \
  -l "$out/warmup.jtl" -j "$out/warmup.log" > /dev/null
"$tools/bin/jmeter" -n -q "$properties" -t "$file" -Jport="$port" -l "$out/results.jtl" \
  -j "$out/jmeter.log" -e -o "$out/jmeter-report"
python3 performance/check_results.py "$out/results.jtl" --summary "$out/summary.json" "$@"
