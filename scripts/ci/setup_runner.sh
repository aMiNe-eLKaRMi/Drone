#!/bin/bash
# Prepare this machine for the self-hosted jobs. Run by hand, once, and again after a
# change of the requirements. Nothing is installed system-wide.
set -euo pipefail
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
home=$HOME/.local/share/residia-mlops
runner=$home/runner
mkdir -p "$home"
[[ -x $home/uv-env/bin/uv ]] || { python3 -m venv "$home/uv-env"; "$home/uv-env/bin/pip" -q install uv; }
uv=$home/uv-env/bin/uv
for item in app:dev train:train; do
  env=$home/${item%%:*}-env
  [[ -x $env/bin/python ]] || "$uv" venv -q --python 3.11 "$env"
  "$uv" pip install -q --python "$env/bin/python" -r "$repo/mlops/requirements-${item##*:}.txt"
done
"$uv" pip install -q --python "$home/app-env/bin/python" -r "$repo/monitoring/exporter/requirements.txt"
install -m 755 "$repo/scripts/ci/runner_guard.sh" "$home/runner_guard.sh"
if [[ ! -f $runner/.runner ]]; then
  echo "Register the runner first:"
  echo "  cd $runner && ./config.sh --url https://github.com/aMiNe-eLKaRMi/Drone --token <token> --labels residia-local,gpu --unattended"
  exit 1
fi
printf 'ACTIONS_RUNNER_HOOK_JOB_STARTED=%s\n' "$home/runner_guard.sh" > "$runner/.env"
install -m 644 "$repo/scripts/ci/residia-runner.service" "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable --now residia-runner
