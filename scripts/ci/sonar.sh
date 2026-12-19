#!/bin/bash
# Analyse a folder and wait for its Quality Gate. The token stays on this machine.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
cd "$1"
token_file=${SONAR_TOKEN_FILE:-$HOME/.config/appdrone/sonar.token}
SONAR_TOKEN=${SONAR_TOKEN:-$(tr -d ' \r\n' < "$token_file")}
export SONAR_TOKEN SONAR_HOST_URL=${SONAR_HOST_URL:-http://localhost:9000}
npx --yes @sonar/scan@5.1.0 -Dsonar.qualitygate.wait=true -Dsonar.qualitygate.timeout=600
