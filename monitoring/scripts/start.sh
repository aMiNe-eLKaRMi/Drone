#!/bin/bash
# Create the local secrets once (outside the repository), then start the monitoring.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export RESIDIA_SECRETS=${RESIDIA_SECRETS:-$HOME/.config/residia-mlops}
mkdir -p "$RESIDIA_SECRETS"
chmod 700 "$RESIDIA_SECRETS"
for name in metrics_token inference_api_key grafana_password; do
  file="$RESIDIA_SECRETS/$name"
  # Readable by the container users; the folder itself is closed to other accounts.
  [[ -s $file ]] || { python3 -c 'import secrets; print(secrets.token_hex(24), end="")' > "$file"; chmod 644 "$file"; }
done
[[ -s targets/azure.json ]] || echo '[]' > targets/azure.json
python3 grafana/build.py
docker compose up -d "$@"
