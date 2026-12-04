#!/bin/bash
# Frozen benchmark (prompt facade-v1.6, reasoning medium), sized for Groq's free daily
# token window (200 000 tokens/day ≈ 55-75 requests). Waits for the provider; never retries sooner.
# Started by start_benchmark_unit.sh as a transient user unit (survives the Claude session).
set -u
[[ -n ${GROQ_ENV_FILE:-} ]] && rm -f "$GROQ_ENV_FILE"      # key already loaded by systemd; remove the copy
cd "$(dirname "$0")"
export GROQ_REASONING_EFFORT=medium GROQ_MAX_COMPLETION_TOKENS=3000
# Groq's rolling daily window is the authority here (429 + retry-after are honoured).
export GROQ_MAX_DAILY_TOKENS=1000000000 GROQ_MAX_DAILY_REQUESTS=900
PY=/tmp/claude-1000/s/726599481822/scratchpad/bvenv/bin/python
for spec in "sim standard 3 40" "real standard 2 40" "sim adaptive 3 100" "sim detailed 6 70"; do
  set -- $spec
  echo "### $(date -u +%FT%TZ) $1 $2 every=$3"
  $PY groq_benchmark.py run --set "$1" --mode "$2" --every "$3" --max-requests "$4" --patience 30
done
echo "### done $(date -u +%FT%TZ)"
