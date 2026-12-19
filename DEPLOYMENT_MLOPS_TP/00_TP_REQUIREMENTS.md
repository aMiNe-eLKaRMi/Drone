# 00 – Exigences du TP

Source : `TP (1).pdf` (39 pages, « Déploiement automatisé d'un système intelligent sur Azure – CI/CD, MLOps, Monitoring ») et consignes de la mission.
Le statut de chaque exigence est dans [09_FINAL_VALIDATION_MATRIX.md](09_FINAL_VALIDATION_MATRIX.md).

| ID | Exigence | Valeur demandée |
|---|---|---|
| CI-1 | Style et erreurs Python | Ruff |
| CI-2 | Formatage | Black `--check` |
| CI-3 | Tests unitaires et couverture | Pytest, pytest-cov, rapport XML |
| CI-4 | Frontend | ESLint, TypeScript, Vitest, Playwright |
| CI-5 | Tests d'intégration | PostgreSQL réel |
| CI-6 | Modules simulateur et Simulator Executor | tests sans vol |
| CI-7 | SonarQube et Quality Gate | couverture nouvelle ≥ 80 %, 0 bug, 0 vulnérabilité, duplication ≤ 3 % |
| CT-1 | Entraînement suivi dans MLflow | paramètres, métriques, artefacts, modèle |
| CT-2 | Comparaison automatique des candidats | précision, rappel, F1, mAP50, mAP50-95, par classe |
| CT-3 | Seuil de validation bloquant | F1 ≥ 0,90 sur Iris dans le TP ; seuils YOLO mesurés ici |
| CT-4 | Modèle champion au registre | alias `champion`, jamais remplacé par un moins bon |
| API-1 | Service d'inférence FastAPI | `/health`, `/predict`, informations du modèle, `/metrics`, Swagger |
| PERF-1 | JMeter | 20 utilisateurs, montée 5 s, 10 boucles |
| PERF-2 | Critères | erreurs ≤ 1 %, P95 ≤ 500 ms, vérifiés automatiquement |
| CD-1 | Azure App Service | Python 3.11, Linux, France Central, F1 |
| CD-2 | Authentification GitHub → Azure | OIDC, sans mot de passe |
| CD-3 | Déploiement automatique | seulement si tout a réussi |
| CD-4 | Smoke tests après déploiement | santé et prédiction réelles |
| CM-1 | Prometheus | disponibilité, requêtes, durée, erreurs, classes, mémoire |
| CM-2 | Grafana | tableau de bord du TP (8 panneaux) et 6 tableaux de la mission |
| CM-3 | Alertes | service arrêté 1 min, P95 > 500 ms, erreurs > 1 % (mission) |
| EXP-1…9 | Expérimentations p. 39 | voir ci-dessous |

## Expérimentations de la page 39

| ID | Modification | Résultat attendu |
|---|---|---|
| EXP-1 | import inutilisé | Ruff échoue |
| EXP-2 | mauvais formatage | Black échoue |
| EXP-3 | assertion fausse | Pytest échoue |
| EXP-4 | Quality Gate non respecté | SonarQube échoue |
| EXP-5 | seuil F1 impossible | la validation du modèle échoue |
| EXP-6 | seuil JMeter trop bas | la validation des performances échoue |
| EXP-7 | tout corriger, changer des hyperparamètres | nouvel entraînement puis déploiement automatique |
| EXP-8 | arrêter l'application | Prometheus détecte l'arrêt, l'alerte se déclenche |
| EXP-9 | envoyer des prédictions | Grafana évolue |
