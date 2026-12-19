# 09 – Matrice de validation

État au 19 décembre, 17 h 30. PASS : prouvé par une exécution réelle. PARTIAL : une partie est prouvée. BLOCKED : dépend d'une action extérieure.
« Vert » désigne l'[exécution 50497487490](https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50497487490).

| ID | Exigence | Avant | Maintenant | Preuve |
|---|---|---|---|---|
| CI-1 | Ruff | MISSING | PASS | vert, EXP-1 |
| CI-2 | Black | MISSING | PASS | vert, EXP-2 ; nouveau code seulement |
| CI-3 | Pytest et couverture | PARTIAL | PASS | vert : 65 tests MLOps, 171 backend |
| CI-4 | ESLint, TypeScript, Vitest, Playwright | PARTIAL | PASS | vert : 58 tests Vitest, 3 parcours navigateur |
| CI-5 | Intégration PostgreSQL 17 | PARTIAL | PASS | vert : 172 tests |
| CI-6 | Simulateur et Simulator Executor | PARTIAL | PASS | vert : 557 réussis, 2 ignorés |
| CI-7 | SonarQube, 3 Quality Gates | PARTIAL | PASS | dernière analyse complète, 50509418564 : 88,0 %, 80,7 %, 80,9 % |
| CT-1 | MLflow | MISSING | PASS | [exécutions](evidence/mlflow/experiment_runs.png) |
| CT-2 | Comparaison automatique | MISSING | PASS | candidats refusés ou promus selon la règle |
| CT-3 | Seuil bloquant | MISSING | PASS | EXP-5 ; seuil F1 adapté à YOLO, à valider par le professeur |
| CT-4 | Champion protégé | MISSING | PARTIAL | alias conservé après chaque refus ; mais v6 et v7 ont été promues avec un mAP50-95 en baisse. Règle corrigée et testée (test unitaire), pas encore exécutée dans le pipeline |
| API-1 | Service FastAPI indépendant | MISSING | PASS | smoke tests, vert |
| PERF-1 | JMeter 20 / 5 s / 10 | MISSING | PASS | [rapport](evidence/jmeter/inference.png) |
| PERF-2 | Erreurs ≤ 1 %, P95 ≤ 500 ms | MISSING | PASS | 50509418564 : `/predict` 0 %, 104 ms ; tableau de bord 229 ms |
| CD-1 | App Service F1 | MISSING | PASS | [API en ligne](evidence/azure/api_en_ligne.txt), [plan F1](evidence/azure/ressources.txt) |
| CD-2 | OIDC | MISSING | PASS | [connexion OIDC réussie](evidence/github/premier_deploiement_azure.txt) |
| CD-3 | Déploiement automatique | MISSING | PARTIAL | déploiement par le pipeline prouvé depuis la branche (50507951456) ; déclenchement automatique par `main` à prouver après la fusion |
| CD-4 | Smoke tests après déploiement | MISSING | PASS | [smoke tests sur Azure](evidence/github/premier_deploiement_azure.txt) |
| CM-1 | Prometheus | MISSING | PASS | [cibles, Azure comprise](evidence/prometheus/targets.png) |
| CM-2 | Six tableaux Grafana | MISSING | PASS | [YOLO](evidence/grafana/dashboard_yolo.png) |
| CM-3 | Alertes | MISSING | PASS | [panne réelle sur Azure](evidence/grafana/alert_azure.log), 23 cas rejoués pour 10 règles |
| EXP-1 | Import inutilisé | – | PASS | [Ruff F401](evidence/github/exp1_ruff.txt) |
| EXP-2 | Formatage | – | PASS | [Black](evidence/github/exp2_black.txt) |
| EXP-3 | Assertion fausse | – | PASS | [Pytest](evidence/github/exp3_pytest.txt) |
| EXP-4 | Quality Gate | – | PASS | [2 nouvelles anomalies > 0](evidence/github/exp4_quality_gate.txt) |
| EXP-5 | Seuil F1 impossible | – | PASS | [0,732 < 0,990](evidence/github/exp5_f1_floor.txt) |
| EXP-6 | Seuil JMeter trop bas | – | PASS | [164 ms > 10 ms](evidence/github/exp6_jmeter_threshold.txt) |
| EXP-7 | Hyperparamètres, entraînement, déploiement | – | PASS | [entraînement puis déploiement](evidence/github/exp7_hyperparametre_azure.txt) ; job de déploiement relancé une fois |
| EXP-8 | Arrêt détecté, alerte | – | PASS | [arrêt de l’App Service](evidence/grafana/alert_azure.log), [capture](evidence/grafana/alert_firing.png) |
| EXP-9 | Prédictions visibles | – | PASS | [Azure : 4 → 34](evidence/prometheus/predictions_azure.log), [capture](evidence/grafana/dashboard_yolo_azure.png) |

## Non-régression de Résidia

| Contrôle | Résultat |
|---|---|
| `app/ai`, `app/hub`, `ReferenceDefectProvider`, correspondance des anomalies | aucun fichier modifié |
| Inspections | aucun appel à YOLO, production en `AI_PROVIDER=reference` |
| Code existant modifié | métriques protégées, optimisation des requêtes du tableau de bord (réponses identiques) |
| `elkarmi.com` | non redéployé |
| Modèles et données | aucun supprimé |
