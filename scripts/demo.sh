#!/bin/bash
# Short commands for the presentation. Usage: demo.sh <start|status|predict|load|alert|stop>
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
azure=https://residia-yolo-inference.azurewebsites.net
group=rg-residia-mlops app=residia-yolo-inference
secrets=${RESIDIA_SECRETS:-$HOME/.config/residia-mlops}
export PATH=$HOME/.local/share/residia-mlops/azure-env/bin:$PATH PYTHONWARNINGS=ignore

up() { # last known state of the Azure service in Prometheus
  curl -sG http://127.0.0.1:9090/api/v1/query --data-urlencode 'query=up{job="residia-inference-azure"}' |
    python3 -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "-")'
}
alerts() {
  curl -s -K <(printf 'user = "admin:%s"\n' "$(<"$secrets/grafana_password")") \
    http://127.0.0.1:3000/api/prometheus/grafana/api/v1/alerts |
    python3 -c 'import json,sys; print(", ".join(sorted({a["labels"]["alertname"] for a in json.load(sys.stdin)["data"]["alerts"] if a["state"].startswith("Alerting")})) or "aucune")'
}

case ${1:-} in
  start)
    systemctl --user start residia-mlflow residia-exporter residia-runner
    docker start sonarqube-docker-sonarqube-db-1 sonarqube-docker-sonarqube-1 > /dev/null 2>&1 || true
    monitoring/scripts/start.sh
    mlops/deploy/up.sh
    ;;
  status)
    while read -r name url; do
      printf '%-24s %-58s %s\n' "$name" "$url" \
        "$(curl -s -o /dev/null -m 60 -w '%{http_code}' "$url" || true)"
    done <<EOF
Azure,accueil $azure/
Azure,documentation $azure/docs
Azure,santé $azure/health
Validation,documentation http://localhost:8010/docs
Validation,application http://localhost:8012
MLflow http://localhost:5000
SonarQube http://localhost:9000
Prometheus http://localhost:9090/targets
Grafana http://localhost:3000/login
Résidia https://elkarmi.com
EOF
    ;;
  predict)
    count=${2:-1} photo=${3:-performance/data/facade.jpg}
    for ((i = 0; i < count; i++)); do
      curl -sS --fail -m 120 -K <(printf 'header = "X-API-Key: %s"\n' "$(<"$secrets/inference_api_key")") \
        -F "file=@$photo" "$azure/predict"
      echo
    done
    ;;
  stop) # the TP services only: elkarmi.com, its database and SonarQube keep running
    docker compose -p residia-mlops stop
    docker compose -p residia-monitoring stop
    ;;
  load) performance/run.sh inference 8010 "$(mktemp -d)/demo" ;;
  alert) # the application is always started again, even after Ctrl+C
    trap '[[ -n ${DEMO_HOOK:-} ]] && bash -c "$DEMO_HOOK"; az webapp start -g "$group" -n "$app" -o none 2> /dev/null; echo "$(date +%T) application redémarrée"' EXIT
    az webapp stop -g "$group" -n "$app" -o none 2> /dev/null
    echo "$(date +%T) application Azure arrêtée"
    for _ in {1..30}; do
      sleep 10
      state=$(alerts)
      echo "$(date +%T) up=$(up) alertes : $state"
      [[ $state == *indisponible* ]] && break # not a latency alert of the free plan
    done
    ;;
  *) sed -n 2p "$0" && exit 2 ;;
esac
