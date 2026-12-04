#!/bin/bash
# Usage (in a shell where GROQ_API_KEY is exported): bash start_dev_strategies_unit.sh
# Follow: journalctl --user -u groq-benchmark -f   ·   Stop: systemctl --user stop groq-benchmark
set -eu
[[ -n ${GROQ_API_KEY:-} ]] || { echo "GROQ_API_KEY absent" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
env_file=$(mktemp "${XDG_RUNTIME_DIR:-/tmp}/groq_bench.XXXXXX"); chmod 600 "$env_file"
printf 'GROQ_API_KEY=%s\nGROQ_ENV_FILE=%s\n' "$GROQ_API_KEY" "$env_file" > "$env_file"
systemd-run --user --unit groq-benchmark --collect -p EnvironmentFile="$env_file" \
  -p StandardOutput=append:"$here/run_dev_strategies.log" -p StandardError=append:"$here/run_dev_strategies.log" \
  /bin/bash "$here/run_dev_strategies.sh"
