# Reprise de session

## État de la machine (4 déc. 2026, après-midi)
- **Production 8080/8000** : non modifiée par la migration Groq (images `before_groq_20261204` = images actuelles). La migration `ee0106` n'y a pas encore été appliquée.
- **Pile isolée 8081/8001** : code Groq et migration `ee0106`. Relance avec la clé via `PROJECT_FINALIZATION/compose_with_groq.sh <env> -p residia-e2e -f docker-compose.yml -f docker-compose.test.yml up -d --no-deps api`. Toujours `--no-deps`, car `uas_source_files` est partagé.
- `appdrone-executor` actif, profil **stable**. `uas_sim` redémarré le 4 déc. (montages vides, ISS-75).
- Missions utilisateur `planned` : ne pas les toucher.
- **Dépôt unique** `git@github.com:aMiNe-eLKaRMi/Drone.git` (branche main), avec l'historique d'AppDrone et du simulateur conservé. Les anciens `.git` sont archivés dans `_archive_old_git_20261204/`. État et travail restant : `PROJECT_STATUS.md` à la racine.

## À faire, par priorité
1. **Banc d'essai Groq** (`evidence/ai_benchmark/`) : l'unité `groq-benchmark` exécute `run_dev_strategies.sh` sur `dev8`. Stratégies : S1 standard medium, S2 + planche de référence, S3 standard low, S4 adaptatif, S5 détaillé. Le journal est `run_dev_strategies.log`. Noter chaque stratégie avec `score.py dev8 <results>`, garder la meilleure, puis faire l'évaluation indépendante (test sim, puis réel Özgenel). Le quota réel est **200 000 jetons/jour** (fenêtre glissante) et 7 000 ITPM : `--patience` attend le quota sans le contourner. Ensuite, rédiger FINAL_AI_BENCHMARK_REPORT.md. Les identifiants d'organisation Groq doivent rester masqués dans les journaux.
2. **Image simulateur** `uas/sim_stack:no_onboard_ai_20261204` (dérivée de `latest`, sans torch, mêmes paquets système). Valider 12 démarrages (`evidence/ros_startup/run_series_capture_only.sh 12 <dossier>`) et 1 vol avant de toucher `latest`. **Ne pas reconstruire l'image depuis zéro** : apt installe un Gazebo plus récent, incompatible avec le volume `px4_build` (EKF2 ne reçoit aucune donnée). Si SonarQube tourne, la mémoire disponible passe sous 10,5 Go et le contrôle avant vol refuse le démarrage : arrêter SonarQube pendant les séries.
3. **Déploiement de production** : `pg_dump`, puis reconstruction des images api et web, migration `ee0106` et relance via `compose_with_groq.sh` (AI_ANALYSIS_ENABLED=true). Retour arrière : tags `before_groq_20261204`.
4. **SonarQube** : `docker start sonarqube` (arrêté pendant les séries), exporter `SONAR_TOKEN`, puis `bash PROJECT_FINALIZATION/sonar_scan.sh initial`.
5. Série de 50 démarrages ; vols VO/EKF2 (n ≥ 5 par profil) ; audit UI en 3 rôles (captures dans `evidence/`).

## Précautions apprises
- Docker Desktop : les variables d'environnement WSL n'atteignent pas `docker.exe`. Passer les secrets par un fichier d'environnement temporaire en mode 600 (`compose_with_groq.sh`).
- Les routes génériques `/{kind}/{ident}` capturent les routes déclarées après elles : le routeur IA est inclus juste après l'authentification.
- Les tests Playwright écrivent par défaut dans `AppDrone/docs/validation/` : définir `UX_SHOTS` et les variables `*_EVIDENCE_DIR` vers `PROJECT_FINALIZATION/evidence/`.
- `stop_simulation.sh` : définir `UAS_SIM_CONTAINER=uas_sim`.
