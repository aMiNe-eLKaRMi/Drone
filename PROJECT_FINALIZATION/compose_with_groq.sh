#!/usr/bin/env bash
# Run `docker compose` for AppDrone with the Groq settings taken from THIS shell.
# Docker Desktop's docker.exe does not inherit WSL variables, so they are written
# to a temporary env file (mode 600, never inside a Git repository) that is
# deleted on exit, success or failure. The key is never printed.
#   usage: compose_with_groq.sh <compose-env-file> <compose args...>
set -euo pipefail
[[ -n ${GROQ_API_KEY:-} ]] || { echo "GROQ_API_KEY absent de ce shell : rien n'est lancé." >&2; exit 2; }
base_env=$1; shift
tmp_dir=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/appdrone-groq.XXXXXX")
trap 'rm -f "$tmp_dir/groq.env"; rmdir "$tmp_dir"' EXIT
umask 077
{
  printf 'GROQ_API_KEY=%s\n' "$GROQ_API_KEY"
  printf 'AI_ANALYSIS_ENABLED=%s\n' "${AI_ANALYSIS_ENABLED:-true}"
  for v in GROQ_MODEL GROQ_TIMEOUT_SECONDS GROQ_MAX_CONCURRENT_REQUESTS GROQ_MAX_REQUESTS_PER_MINUTE \
           GROQ_MAX_TOKENS_PER_MINUTE GROQ_MAX_DAILY_REQUESTS GROQ_MAX_RETRIES GROQ_REASONING_EFFORT \
           GROQ_MAX_COMPLETION_TOKENS AI_MASS_ANALYSIS_THRESHOLD; do
    [[ -n ${!v:-} ]] && printf '%s=%s\n' "$v" "${!v}"
  done
} > "$tmp_dir/groq.env"
cd "$(dirname "$0")/../AppDrone"
docker compose --env-file "$base_env" --env-file "$tmp_dir/groq.env" "$@"
