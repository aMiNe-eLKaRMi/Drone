#!/bin/bash
# Analyse SonarQube des deux projets (§24). Jeton : variable SONAR_TOKEN, sinon le
# fichier ~/.config/appdrone/sonar.token (mode 600, hors dépôt). Il n'est jamais
# affiché ni écrit : il passe par l'environnement du scanner et par stdin de curl.
#   bash PROJECT_FINALIZATION/sonar_scan.sh [label]   (paths derived from this file's location)
# Utilise les rapports de couverture déjà présents dans coverage-reports/.
set -euo pipefail
token_file=${SONAR_TOKEN_FILE:-$HOME/.config/appdrone/sonar.token}
if [[ -z ${SONAR_TOKEN:-} && -r $token_file ]]; then SONAR_TOKEN=$(tr -d ' \r\n' < "$token_file"); fi
: "${SONAR_TOKEN:?SONAR_TOKEN absent (variable ou $token_file)}"
export SONAR_TOKEN
export SONAR_HOST_URL=${SONAR_HOST_URL:-http://localhost:9000}
label=${1:-scan}
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # Drone/
out="$ROOT/PROJECT_FINALIZATION/evidence/sonar"; mkdir -p "$out"
# Fresh coverage first, so the Quality Gate never reads stale reports.
# SONAR_SKIP_COVERAGE=1 keeps the existing reports (e.g. simulator coverage made in uas_sim).
if [[ ${SONAR_SKIP_COVERAGE:-0} != 1 ]]; then
  py=${BACKEND_PYTHON:-python3}
  (cd "$ROOT/AppDrone/backend" && "$py" -m pytest -q -p no:warnings --cov=app \
     --cov-report=xml:../coverage-reports/backend-coverage.xml) > "$out/${label}_backend_tests.log" 2>&1 \
     || { echo "Tests backend en échec : voir $out/${label}_backend_tests.log"; exit 1; }
  (cd "$ROOT/AppDrone/frontend" && npx vitest run --coverage --coverage.reporter=lcov \
     --coverage.reportsDirectory=../coverage-reports/frontend) > "$out/${label}_frontend_tests.log" 2>&1 \
     || { echo "Tests frontend en échec : voir $out/${label}_frontend_tests.log"; exit 1; }
fi
for project in AppDrone Autonomous-Drone-Inspection; do
  (cd "$ROOT/$project" && npx --yes @sonar/scan@5.1.0 -Dsonar.qualitygate.wait=true \
     -Dsonar.qualitygate.timeout=900) > "$out/${label}_${project}.log" 2>&1 || echo "$project : Quality Gate non passé ou erreur (voir $out/${label}_${project}.log)"
  # Token via stdin (curl -K -), never on the command line where ps would show it.
  printf 'user = "%s:"\n' "$SONAR_TOKEN" | curl -s -K - "$SONAR_HOST_URL/api/measures/component?component=$project&metricKeys=bugs,vulnerabilities,security_hotspots,code_smells,coverage,new_coverage,duplicated_lines_density,new_duplicated_lines_density,reliability_rating,security_rating,sqale_rating,ncloc,alert_status" \
    > "$out/${label}_${project}_measures.json"
  echo "$project : mesures dans $out/${label}_${project}_measures.json"
done
