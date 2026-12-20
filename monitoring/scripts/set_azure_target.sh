#!/bin/bash
# Usage: set_azure_target.sh my-app.azurewebsites.net   (host only, no https://)
set -euo pipefail
host=${1:?host expected, for example my-app.azurewebsites.net}
[[ $host =~ ^[a-z0-9.-]+$ ]] || { echo "Invalid host: $host" >&2; exit 1; }
cd "$(dirname "${BASH_SOURCE[0]}")/.."
printf '[{"targets": ["%s"], "labels": {"environment": "azure"}}]\n' "$host" > targets/azure.json
