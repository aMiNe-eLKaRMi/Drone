#!/bin/bash
# Run a command with the secrets of this machine in its environment.
set -euo pipefail
secrets=${RESIDIA_SECRETS:-$HOME/.config/residia-mlops}
INFERENCE_API_KEY=$(<"$secrets/inference_api_key") METRICS_TOKEN=$(<"$secrets/metrics_token") exec "$@"
