#!/bin/bash
# Build and start the validation environment, then wait until it is healthy.
# mlops/model/ must hold the validated model (model.onnx, model_info.json).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
secrets=${RESIDIA_SECRETS:-$HOME/.config/residia-mlops}
INFERENCE_API_KEY=$(<"$secrets/inference_api_key")
METRICS_TOKEN=$(<"$secrets/metrics_token")
export INFERENCE_API_KEY METRICS_TOKEN
docker compose up -d --build --wait --wait-timeout 240 "$@"
