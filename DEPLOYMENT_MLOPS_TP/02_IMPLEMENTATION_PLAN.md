# 02 – Plan et décisions

Branche de travail : `feat/devops-mlops-tp`. Rien n'a été poussé sur `main`.

| Étape | Contenu |
|---|---|
| 1 | Audit et exigences |
| 2 | Jeu de données reconstruit, évaluation du modèle existant, MLflow |
| 3 | Service d'inférence, tests |
| 4 | JMeter et environnement isolé |
| 5 | Prometheus, Grafana, alertes |
| 6 | Pipeline GitHub Actions, runner local |
| 7 | Expérimentations d'échec |
| 8 | Azure (compte de l'étudiant nécessaire) |
| 9 | Rapport |

## Décisions

| Décision | Raison |
|---|---|
| YOLO11 à la place d'Iris | le TP est appliqué au vrai projet |
| Modèle servi en ONNX sur CPU, sans PyTorch | tient dans les limites du plan F1 ; parité vérifiée avec le modèle d'origine |
| Seuils F1 ≥ 0,67, mAP50 ≥ 0,65, mAP50-95 ≥ 0,43, rappel ≥ 0,62 | environ 10 % sous la référence mesurée ; 0,90 vaut pour Iris, pas pour ces défauts |
| Black et Ruff complets sur le nouveau code seulement | reformater 325 fichiers historiques rendrait les changements illisibles ; les erreurs graves de Ruff bloquent partout |
| Jeton SonarQube gardé sur la machine | le serveur est local, le jeton n'a pas à être envoyé à GitHub |
| Runner local réservé au propriétaire | il ne traite jamais une pull request (`runner_guard.sh`) |
| Conteneurs de validation séparés | la charge JMeter ne touche jamais la production |
