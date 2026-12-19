# 01 – Audit initial (19 décembre 2026, avant toute modification)

| Domaine | Constat mesuré | Statut initial |
|---|---|---|
| Backend | 149 tests réussis, 1 ignoré, couverture 89 % | PASS |
| Frontend | 58/58 tests Vitest, TypeScript valide, ESLint 0 erreur (301 avertissements) | PASS |
| Simulateur | 551 tests réussis, 1 ignoré | PASS |
| SonarQube AppDrone | gate réussi, couverture nouvelle 83,5 % | PASS |
| SonarQube simulateur | gate en échec : couverture jamais transmise (0 %) | PARTIAL |
| Ruff, Black | absents ; code historique non conforme (2 177 et 5 932 écarts Ruff ; 53 et 272 fichiers Black) | MISSING |
| GitHub Actions | aucun workflow | MISSING |
| MLflow, registre de modèles | absents | MISSING |
| Jeu de données d'entraînement | introuvable sous forme annotée | MISSING |
| Service d'inférence séparé | absent (analyse intégrée à l'application) | MISSING |
| JMeter | absent | MISSING |
| Azure | ni CLI, ni compte connecté, ni ressource | MISSING |
| Prometheus, Grafana, alertes | absents | MISSING |
| Production `elkarmi.com` | répond 200 | conservée, non modifiée |

## Machine

WSL2, 24 threads, 23 Go de RAM, RTX 4060 8 Go, Docker Desktop.

## Contraintes découvertes

- Dépôt privé sur l'offre gratuite de GitHub : la protection de branche est refusée (HTTP 403).
- SonarQube n'écoute que sur `localhost` : un runner local est nécessaire, comme l'indique le TP (p. 17).
- Le modèle 3D `residence_saada.glb` est dans Git LFS et les autres `.glb` sont hors Git : les tests du simulateur ne peuvent pas tourner sur un runner GitHub.
- L'application complète et le simulateur dépassent largement le plan gratuit F1 (1 Go de RAM, 60 minutes de CPU par jour).
