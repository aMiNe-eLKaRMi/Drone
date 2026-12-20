#!/bin/bash
# Check a deployed inference service: usage smoke_test.sh <base url> [model_info.json]
# INFERENCE_API_KEY and METRICS_TOKEN come from the environment.
set -euo pipefail
url=${1%/} expected=${2:-}
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
auth=$(mktemp) body=$(mktemp)
trap 'rm -f "$auth" "$body"' EXIT
printf 'header = "X-API-Key: %s"\nheader = "Authorization: Bearer %s"\n' \
  "$INFERENCE_API_KEY" "$METRICS_TOKEN" > "$auth"
curl --fail --silent --show-error --retry 12 --retry-all-errors --retry-delay 10 \
  --max-time 60 "$url/health" | grep '"status":"UP"'
curl --fail --silent --show-error --max-time 30 "$url/docs" > /dev/null
if [[ -n $expected ]]; then
  # Azure keeps serving the previous release until the new one has started.
  served=no
  for _ in {1..30}; do
    if curl --fail --silent --max-time 30 "$url/model" > "$body" && python3 - "$body" "$expected" <<'PY'; then
import json, sys
served, validated = (json.load(open(path)) for path in sys.argv[1:3])
if any(served.get(k) != validated.get(k) for k in ("onnx_sha256", "release")):
    sys.exit(1)
print("model version", served["version"], served["onnx_sha256"][:12], served.get("release", ""))
PY
      served=yes
      break
    fi
    sleep 10
  done
  [[ $served == yes ]] || { echo "The validated release is not the one being served" >&2; exit 1; }
fi
curl --fail --silent --show-error --max-time 60 --config "$auth" \
  -F "file=@performance/data/facade.jpg" "$url/predict" > "$body"
python3 - "$body" <<'PY'
import json, sys
result = json.load(open(sys.argv[1]))
if not result["detections"]:
    sys.exit("No defect found on the reference photo")
print("prediction:", [(d["label"], d["confidence"]) for d in result["detections"]])
PY
curl --fail --silent --show-error --max-time 30 --config "$auth" "$url/metrics" |
  grep -E '^residia_predictions_total [1-9]'
# Protected routes must stay closed without credentials.
for route in metrics predict; do
  method=GET; [[ $route == predict ]] && method=POST
  code=$(curl --silent --output /dev/null --write-out '%{http_code}' -X "$method" "$url/$route")
  [[ $code == 401 ]] || { echo "/$route answers $code without credentials" >&2; exit 1; }
done
echo "Smoke tests passed"
