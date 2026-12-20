# Résidia – service d'inférence YOLO (TP MLOps)

Service FastAPI **indépendant de Résidia** : les inspections de l'application ne l'appellent pas et continuent d'utiliser la référence (`ReferenceDefectProvider`).

| Endpoint | Accès | Rôle |
|---|---|---|
| `GET /` | public | accueil |
| `GET /health` | public | service et modèle prêts |
| `GET /docs` | public | Swagger |
| `GET /model` | public | version, classes, métriques |
| `POST /predict` | en-tête `X-API-Key` | défauts d'une photo |
| `GET /metrics` | jeton Bearer | Prometheus |

| Commande | Rôle |
|---|---|
| `mlops/deploy/up.sh` | environnement de validation sur `127.0.0.1:8010` |
| `scripts/ci/test_mlops.sh` | tests et couverture |
| `scripts/ci/train.sh quick /tmp/essai` | entraînement de contrôle |
| `performance/run.sh inference 8010 /tmp/jmeter` | charge JMeter |
| `monitoring/scripts/start.sh` | Prometheus et Grafana |

Documentation du TP : [`DEPLOYMENT_MLOPS_TP`](../DEPLOYMENT_MLOPS_TP/10_FINAL_REPORT.md).
