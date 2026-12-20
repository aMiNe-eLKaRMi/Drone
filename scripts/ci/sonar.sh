#!/bin/bash
# Analyse a folder and wait for its Quality Gate. The token stays on this machine.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
cd "$1"
token_file=${SONAR_TOKEN_FILE:-$HOME/.config/appdrone/sonar.token}
SONAR_TOKEN=${SONAR_TOKEN:-$(tr -d ' \r\n' < "$token_file")}
export SONAR_TOKEN SONAR_HOST_URL=${SONAR_HOST_URL:-http://localhost:9000}
status=0
npx --yes @sonar/scan@5.1.0 -Dsonar.qualitygate.wait=true -Dsonar.qualitygate.timeout=600 || status=$?
key=$(sed -n 's/^sonar.projectKey=//p' sonar-project.properties)
echo "Quality Gate conditions of $key:"
printf 'user = "%s:"\n' "$SONAR_TOKEN" \
  | curl -sf -K - "$SONAR_HOST_URL/api/qualitygates/project_status?projectKey=$key" \
  | python3 -c 'import json, sys
for c in json.load(sys.stdin)["projectStatus"]["conditions"]:
    print(" ", c["status"], c["metricKey"], c.get("actualValue"), c["comparator"], c["errorThreshold"])' || true
exit $status
