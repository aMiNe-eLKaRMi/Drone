#!/bin/bash
# Runs on the self-hosted runner before every job (ACTIONS_RUNNER_HOOK_JOB_STARTED).
# The copy used by the runner is installed outside the repository, so a commit cannot
# disable it. This machine also hosts the public site: only its owner may use it.
set -euo pipefail
allowed_actor=aMiNe-eLKaRMi
allowed_repository=aMiNe-eLKaRMi/Drone
fail() { echo "::error::Runner guard: $1"; exit 1; }
[[ ${GITHUB_REPOSITORY:-} == "$allowed_repository" ]] || fail "unexpected repository"
[[ ${GITHUB_ACTOR:-} == "$allowed_actor" ]] || fail "actor ${GITHUB_ACTOR:-unknown} is not allowed"
[[ ${GITHUB_TRIGGERING_ACTOR:-} == "$allowed_actor" ]] || fail "triggering actor is not allowed"
case ${GITHUB_EVENT_NAME:-} in
  push | workflow_dispatch) ;;
  *) fail "event ${GITHUB_EVENT_NAME:-unknown} is not allowed" ;;
esac
echo "Runner guard: accepted"
