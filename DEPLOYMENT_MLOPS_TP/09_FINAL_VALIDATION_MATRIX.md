# 09 – Matrice de validation

PASS : prouvé par une exécution réelle. PARTIAL : une partie est prouvée. BLOCKED : dépend d'une action extérieure.
« Vert » désigne l'[exécution 50497487490](https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50497487490).

| ID | Exigence | Avant | Maintenant | Preuve |
|---|---|---|---|---|
| CI-1 | Ruff | MISSING | PASS | vert, EXP-1 |
| CI-2 | Black | MISSING | PASS | vert, EXP-2 ; nouveau code seulement |
| CI-3 | Pytest et couverture | PARTIAL | PASS | vert : 65 tests MLOps, 171 backend |
| CI-4 | ESLint, TypeScript, Vitest, Playwright | PARTIAL | PASS | vert : 58 tests Vitest, 3 parcours navigateur |
| CI-5 | Intégration PostgreSQL 17 | PARTIAL | PASS | vert : 172 tests |
| CI-6 | Simulateur et Simulator Executor | PARTIAL | PASS | vert : 557 réussis, 2 ignorés |
| CI-7 | SonarQube, 3 Quality Gates | PARTIAL | PASS | vert : 87,9 %, 80,5 %, 80,9 % |
| CT-1 | MLflow | MISSING | PASS | [exécutions](evidence/mlflow/experiment_runs.png) |
| CT-2 | Comparaison automatique | MISSING | PASS | candidats refusés ou promus selon la règle |
| CT-3 | Seuil bloquant | MISSING | PASS | EXP-5 ; seuil F1 adapté à YOLO, à valider par le professeur |
| CT-4 | Champion protégé | MISSING | PASS | alias conservé après chaque refus |
| API-1 | Service FastAPI indépendant | MISSING | PASS | smoke tests, vert |
| PERF-1 | JMeter 20 / 5 s / 10 | MISSING | PASS | [rapport](evidence/jmeter/inference.png) |
| PERF-2 | Erreurs ≤ 1 %, P95 ≤ 500 ms | MISSING | PASS | `/predict` : 0 %, 131 ms |
| CD-1 | App Service F1 | MISSING | BLOCKED | connexion de l'étudiant ; paquet répété avec 1 CPU et 1 Go |
| CD-2 | OIDC | MISSING | BLOCKED | script prêt, non exécuté |
| CD-3 | Déploiement automatique | MISSING | BLOCKED | blocage en cas d'échec prouvé 6 fois ; déploiement réel non fait |
| CD-4 | Smoke tests après déploiement | MISSING | PARTIAL | réussis en local, pas sur Azure |
| CM-1 | Prometheus | MISSING | PASS | [cibles](evidence/prometheus/targets.png) ; cible Azure en attente |
| CM-2 | Six tableaux Grafana | MISSING | PASS | [YOLO](evidence/grafana/dashboard_yolo.png) |
| CM-3 | Alertes | MISSING | PASS | panne réelle, 23 cas rejoués pour 10 règles |
| EXP-1 | Import inutilisé | – | PASS | [Ruff F401](evidence/github/exp1_ruff.txt) |
| EXP-2 | Formatage | – | PASS | [Black](evidence/github/exp2_black.txt) |
| EXP-3 | Assertion fausse | – | PASS | [Pytest](evidence/github/exp3_pytest.txt) |
| EXP-4 | Quality Gate | – | PASS | [2 nouvelles anomalies > 0](evidence/github/exp4_quality_gate.txt) |
| EXP-5 | Seuil F1 impossible | – | PASS | [0,732 < 0,990](evidence/github/exp5_f1_floor.txt) |
| EXP-6 | Seuil JMeter trop bas | – | PASS | [164 ms > 10 ms](evidence/github/exp6_jmeter_threshold.txt) |
| EXP-7 | Hyperparamètres, entraînement, déploiement | – | PARTIAL | entraînement relancé seul ; déploiement en attente d'Azure |
| EXP-8 | Arrêt détecté, alerte | – | PARTIAL | [service local](evidence/grafana/alert_experiment.log) ; à refaire sur Azure |
| EXP-9 | Prédictions visibles | – | PASS | [207 → 267](evidence/prometheus/predictions_experiment.log), service local |

## Non-régression de Résidia

| Contrôle | Résultat |
|---|---|
| `app/ai`, `app/hub`, `ReferenceDefectProvider`, correspondance des anomalies | aucun fichier modifié |
| Inspections | aucun appel à YOLO, production en `AI_PROVIDER=reference` |
| Code existant modifié | métriques protégées, optimisation des requêtes du tableau de bord (réponses identiques) |
| `elkarmi.com` | non redéployé |
| Modèles et données | aucun supprimé |
