# 09 – Matrice de validation

État au 20 décembre 2026 : **20 PASS, 10 FIXED, 0 PARTIAL, 0 FAIL, 0 BLOCKED**.

- PASS : exigence vérifiée par une exécution réelle.
- FIXED : problème trouvé, corrigé et retesté avec succès.

Exécution de référence sur `main` : [50575193953](https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50575193953).

| ID | Exigence | Statut | Résultat | Preuve |
|---|---|---|---|---|
| CI-1 | Ruff | PASS | réussi sur main ; bloque l'import inutilisé | [exp1_ruff.txt](evidence/github/exp1_ruff.txt) |
| CI-2 | Black | PASS | réussi sur main ; bloque un mauvais formatage (nouveau code seulement) | [exp2_black.txt](evidence/github/exp2_black.txt) |
| CI-3 | Pytest et couverture | PASS | 70 tests MLOps et 171 tests de l'API réussis | [pipeline_main.txt](evidence/github/pipeline_main.txt) |
| CI-4 | ESLint, TypeScript, Vitest, Playwright | PASS | 58 tests Vitest, 3 parcours dans un navigateur | [pipeline_main.txt](evidence/github/pipeline_main.txt) |
| CI-5 | Intégration PostgreSQL 17 | PASS | 172 tests réussis | [pipeline_main.txt](evidence/github/pipeline_main.txt) |
| CI-6 | Simulateur et exécuteur | FIXED | tests en échec sur un clone, corrigés ; 557 réussis, 2 ignorés | [pipeline_main.txt](evidence/github/pipeline_main.txt) |
| CI-7 | SonarQube, trois Quality Gates | FIXED | couverture de 38 % portée au-dessus de 80 % par de vrais tests | [projets.png](evidence/sonarqube/projets.png) |
| CT-1 | Suivi MLflow | PASS | paramètres, métriques et modèles enregistrés | [experiment_runs.png](evidence/mlflow/experiment_runs.png) |
| CT-2 | Comparaison automatique | PASS | trois candidats comparés, le meilleur retenu | [full](evidence/mlflow/full) |
| CT-3 | Seuil bloquant | PASS | F1 de 0,732 refusé face à 0,99 ; plancher de 0,67 à valider | [exp5_f1_floor.txt](evidence/github/exp5_f1_floor.txt) |
| CT-4 | Champion protégé | FIXED | règle renforcée ; v8 et v9 refusées, v5 conservée | [refus_v8.txt](evidence/mlflow/refus_v8.txt) |
| API-1 | API FastAPI indépendante | PASS | `/health`, `/docs`, `/predict`, `/metrics` vérifiés | [swagger.png](evidence/azure/swagger.png) |
| PERF-1 | JMeter 20 / 5 s / 10 | PASS | 200 requêtes par route, rapport HTML | [inference.png](evidence/jmeter/inference.png) |
| PERF-2 | Erreurs ≤ 1 %, P95 ≤ 500 ms | FIXED | /predict à 267 ms, route la plus lente à 360 ms, 0 % d'erreur | [stabilite_dashboard.txt](evidence/jmeter/stabilite_dashboard.txt) |
| CD-1 | Azure App Service F1 | FIXED | quota épuisé par une application vide, corrigé ; plan à 0 $ | [ressources.txt](evidence/azure/ressources.txt) |
| CD-2 | Connexion OIDC | PASS | aucun mot de passe Azure enregistré | [premier_deploiement_azure.txt](evidence/github/premier_deploiement_azure.txt) |
| CD-3 | Déploiement automatique | FIXED | push sur main, dix jobs, v7 remplacée par v5 | [pipeline_main.txt](evidence/github/pipeline_main.txt) |
| CD-4 | Smoke tests | FIXED | attente de la version publiée ajoutée ; réussis sur Azure | [pipeline_main.txt](evidence/github/pipeline_main.txt) |
| CM-1 | Prometheus | PASS | toutes les cibles lues, Azure comprise | [targets.png](evidence/prometheus/targets.png) |
| CM-2 | Tableaux de bord Grafana | PASS | six tableaux, huit visualisations demandées | [dashboard_yolo_azure.png](evidence/grafana/dashboard_yolo_azure.png) |
| CM-3 | Alertes | FIXED | la règle de latence oubliait Azure ; dix règles testées | [alert_azure.log](evidence/grafana/alert_azure.log) |
| EXP-1 | Import inutilisé | PASS | déploiement bloqué par Ruff | [exp1_ruff.txt](evidence/github/exp1_ruff.txt) |
| EXP-2 | Formatage | PASS | déploiement bloqué par Black | [exp2_black.txt](evidence/github/exp2_black.txt) |
| EXP-3 | Assertion incorrecte | PASS | déploiement bloqué par Pytest | [exp3_pytest.txt](evidence/github/exp3_pytest.txt) |
| EXP-4 | Quality Gate | PASS | déploiement bloqué par SonarQube | [exp4_quality_gate.txt](evidence/github/exp4_quality_gate.txt) |
| EXP-5 | Seuil F1 impossible | FIXED | premier essai non valable, refait ; modèle refusé | [exp5_f1_floor.txt](evidence/github/exp5_f1_floor.txt) |
| EXP-6 | Seuil JMeter trop bas | FIXED | premier essai non valable, refait ; 164 ms > 10 ms | [exp6_jmeter_threshold.txt](evidence/github/exp6_jmeter_threshold.txt) |
| EXP-7 | Nouvel hyperparamètre | PASS | entraînement et déploiement automatiques | [exp7_hyperparametre_azure.txt](evidence/github/exp7_hyperparametre_azure.txt) |
| EXP-8 | Arrêt de l'App Service | PASS | alerte en 1 min 50 s, puis retour à la normale | [alert_azure.log](evidence/grafana/alert_azure.log) |
| EXP-9 | Prédictions visibles | PASS | compteur de 4 à 34 dans Grafana | [predictions_azure.log](evidence/prometheus/predictions_azure.log) |

## Non-régression de Résidia

| Contrôle | Résultat |
|---|---|
| `app/ai`, `app/hub`, `ReferenceDefectProvider`, correspondance des anomalies | aucun fichier modifié |
| Inspections | aucun appel à YOLO, production en `AI_PROVIDER=reference` |
| Code existant modifié | métriques protégées, optimisation des requêtes du tableau de bord (réponses identiques) |
| `elkarmi.com` | non redéployé |
| Modèles et données | aucun supprimé |
