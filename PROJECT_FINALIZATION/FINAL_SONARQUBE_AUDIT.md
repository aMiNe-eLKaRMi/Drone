# Audit SonarQube (§24)

**Statut : BLOQUÉ, aucune analyse effectuée.**

SonarQube 26.11 répond sur `http://localhost:9000` (`/api/system/status` : 200). Mais `SONAR_TOKEN` n'est pas présent dans l'environnement de cette session : ni variables, ni profils shell, ni environnement systemd ou Windows. Comme demandé, aucun contournement n'a été tenté et le jeton n'a jamais été demandé ni affiché.

## Prêt pour l'analyse
- Projets `AppDrone` et `Autonomous-Drone-Inspection` : `sonar-project.properties` sans identifiant. Exclusions limitées au contenu tiers, généré ou binaire.
- Rapports de couverture régénérés le 4 déc. sur le code final :

| Projet | Fichier | Couverture |
|---|---|---|
| Simulateur (pytest + tests ROS) | `coverage-reports/coverage.xml` | 63 % lignes, 60 % lignes + branches |
| Backend AppDrone | `coverage-reports/backend-coverage.xml` | 85,6 % lignes, 69,5 % branches |
| Frontend AppDrone (Vitest, tout `src/`) | `coverage-reports/frontend/lcov.info` | **4,7 % lignes** (interface couverte par Playwright, non comptée) |

- Lancement : depuis un shell où `SONAR_TOKEN` est exporté, `bash PROJECT_FINALIZATION/sonar_scan.sh initial`, puis `final` après corrections. Le Quality Gate est attendu dans les journaux (`evidence/sonar/`).

## Risques connus pour le Quality Gate
- Couverture des nouvelles lignes du frontend : `styles.css` est hors couverture ; `releaseMaterial` est testé.
- Taux global du frontend très bas : il ne bloque pas une porte « nouveau code », mais il est réel.

Objectifs non vérifiés (Quality Gate PASSED, notes A, duplication < 3 %, couverture du nouveau code ≥ 80 %) : **BLOQUÉ**.
