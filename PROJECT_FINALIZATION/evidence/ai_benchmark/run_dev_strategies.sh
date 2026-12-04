#!/bin/bash
# Strategy selection on dev8 (val split B09-B10 only), prompt facade-v1.6. One request at a time;
# waits for Groq's quota windows, never retries sooner. Results never used as test claims.
set -u
[[ -n ${GROQ_ENV_FILE:-} ]] && rm -f "$GROQ_ENV_FILE"
cd "$(dirname "$0")"
PY=/tmp/claude-1000/s/726599481822/scratchpad/bvenv/bin/python
export GROQ_MAX_DAILY_TOKENS=1000000000 GROQ_MAX_DAILY_REQUESTS=900 GROQ_MAX_COMPLETION_TOKENS=3000
run() {  # label, mode, reasoning, reference(0/1)
  echo "### $(date -u +%FT%TZ) dev8 $1"
  GROQ_REASONING_EFFORT=$3 GROQ_REFERENCE_SHEET_PATH=$([[ $4 == 1 ]] && echo "$PWD/reference_sheet_v1.jpg") \
    $PY groq_benchmark.py run --set dev8 --mode "$2" --max-requests 40 --patience 30
}
run "S1 standard reasoning-medium" standard medium 0
run "S2 standard reasoning-medium + reference sheet" standard medium 1
run "S3 standard reasoning-low (token saving)" standard low 0
run "S4 adaptive reasoning-medium" adaptive medium 0
run "S5 detailed reasoning-medium" detailed medium 0
echo "### done $(date -u +%FT%TZ)"
