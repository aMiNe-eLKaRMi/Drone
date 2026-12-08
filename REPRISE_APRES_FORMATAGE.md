# Reprise du projet Drone après le formatage du PC

Ce fichier contient deux parties :
1. ce qu'il faut sauvegarder **avant** le formatage ;
2. le prompt à donner à Claude Code **après** la réinstallation.

---

## Partie 1 — Avant le formatage : sauvegarder sur un disque externe

Tout ce qui suit disparaît au formatage et **n'est pas sur GitHub**. Copier sur un disque externe ou un cloud privé, avec `rsync -a` pour conserver les permissions.

| À copier | Taille | Pourquoi |
|---|---|---|
| `/home/amine/Drone_fichiers_locaux/` (tout le dossier) | ≈ 14 Go | secrets (`.env`, secret de l'exécuteur), cartes `.glb` (dont `custom_map.glb`, 889 Mo), poids YOLO, anciens `.git`, sauvegardes, `map_cache`, archive PX4, runs de preuve, services systemd |
| `/home/amine/Project/Autonomous-Drone-Inspection/rosbags/` | ≈ 7,8 Go | état des missions (`app_missions/`), images du banc d'essai IA (`ai_eval_20261129/`), runs de missions utilisateur (`preserved_user_runs_20261129/`), cache de cartes |
| `/home/amine/Project/ai_evaluation/datasets/` | ≈ 2,3 Go | jeux de données d'évaluation (fissures réelles Özgenel) |
| `/home/amine/Project/PROJECT_FINALIZATION/evidence/ai_benchmark/usage.db` | petit | consommation de quota Groq du banc d'essai |

### Données Docker : Docker Desktop doit être démarré

```bash
mkdir -p /mnt/d/sauvegarde_drone   # adapter au disque externe

# 1. Base de PRODUCTION (missions, inspections, anomalies, rapports, comptes) : INDISPENSABLE
docker exec residia-db-1 sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > /mnt/d/sauvegarde_drone/residia_prod.dump
# 2. Base de la pile isolée (facultatif)
docker exec residia-e2e-db-1 sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > /mnt/d/sauvegarde_drone/residia_e2e.dump

# 3. Fichiers téléversés de l'application (photos importées, PDF) : volume Compose residia_uploads_data
docker run --rm -v residia_uploads_data:/v -v /mnt/d/sauvegarde_drone:/out alpine tar czf /out/residia_uploads.tgz -C /v .

# 4. Image du simulateur : NE SE RECONSTRUIT PAS À L'IDENTIQUE depuis le Dockerfile
#    (apt installe un Gazebo plus récent, incompatible avec PX4 : EKF2 ne reçoit plus de données)
docker save uas/sim_stack:no_onboard_ai_20261204 | gzip > /mnt/d/sauvegarde_drone/sim_stack_no_onboard_ai.tar.gz
docker save uas/sim_stack:latest | gzip > /mnt/d/sauvegarde_drone/sim_stack_latest.tar.gz   # retour arrière, 18,6 Go

# 5. Volume PX4 compilé (évite une longue recompilation)
docker run --rm -v px4_build:/v -v /mnt/d/sauvegarde_drone:/out alpine tar czf /out/px4_build.tgz -C /v .
```

Vérifier les noms exacts des volumes avec `docker volume ls`. Sans `residia_prod.dump` et les fichiers téléversés, **les données de l'application sont perdues**.

### Leçons de la restauration du 5 au 7 décembre 2026 (à appliquer la prochaine fois)

Ces éléments **n'avaient pas été copiés** et ont été perdus ou reconstruits (voir `REMAINING_ISSUES.md`, RI-03 et RI-04) :
- `docker save` de `uas/sim_stack:latest` et le volume PX4, aujourd'hui `autonomous-drone-inspection_px4_build` (vérifier le nom avec `docker volume ls`) ;
- l'archive à jour du volume `residia_uploads_data`. Seule celle du 29 nov. existait : 1 905 photos ont été perdues ;
- `Autonomous-Drone-Inspection/rosbags/app_missions/` (état de l'exécuteur), `ai_eval_*` et `preserved_user_runs_*` ;
- `ai_evaluation/datasets/` ;
- `evidence/ai_benchmark/usage.db`.

Après la réinstallation, en plus des prérequis listés plus bas :
- activer l'intégration WSL de Docker Desktop pour la distribution, puis ajouter l'utilisateur au groupe `docker` ;
- installer sur l'hôte `git-lfs`, `tmux`, `ffmpeg-free`, `nodejs22` et `python3.12`. Pour Playwright, installer aussi `nss`, `nspr` et les autres bibliothèques nécessaires à Chromium ;
- si le dépôt est cloné dans `Project/Drone/`, recréer les liens `Project/{AppDrone,Autonomous-Drone-Inspection,PROJECT_FINALIZATION,ai_evaluation}` vers `Drone/…`.

### Clés à retrouver (non sauvegardées en clair)
- **GROQ_API_KEY** : sur console.groq.com (offre gratuite). Ne jamais la mettre dans Git.
- **SONAR_TOKEN** : à régénérer dans SonarQube (http://localhost:9000) après sa réinstallation.
- **Clé SSH GitHub** : copier `~/.ssh/` (clé privée) sur le disque externe, ou en créer une nouvelle et l'ajouter au compte GitHub.

---

## Partie 2 — Le prompt à donner à Claude Code après la réinstallation

Prérequis à installer d'abord à la main :
- Windows avec WSL2 (Fedora ou Ubuntu) ;
- Docker Desktop (intégration WSL activée) ;
- pilote NVIDIA à jour ;
- Git, Git LFS, Node.js 22+, Python 3.12+ ;
- Claude Code.

Puis : `git clone git@github.com:aMiNe-eLKaRMi/Drone.git /home/amine/Project` et `git lfs pull`. Recopier la sauvegarde externe dans `/home/amine/`.

Copier ensuite tout le bloc ci-dessous dans Claude Code, lancé dans `/home/amine/Project` :

````text
REPRISE DU PROJET DRONE APRÈS FORMATAGE DU PC

Contexte : j'ai formaté mon PC. Le code est dans /home/amine/Project, cloné depuis
git@github.com:aMiNe-eLKaRMi/Drone.git (branche main). Ma sauvegarde externe est recopiée dans
/home/amine/Drone_fichiers_locaux/ et dans <CHEMIN_DE_MA_SAUVEGARDE> (dumps PostgreSQL, images Docker, rosbags, datasets).
Lis d'abord PROJECT_STATUS.md, REPRISE_APRES_FORMATAGE.md, PROJECT_FINALIZATION/HANDOVER_NEXT_SESSION.md
et /home/amine/Drone_fichiers_locaux/LISEZMOI.md.

1. LE PROJET
Plateforme d'inspection de façades par drone autonome, en deux parties reliées :
- AppDrone/ : application web « Residia » de gestion d'inspections (résidences, bâtiments, appartements,
  missions de drone, anomalies, revue humaine, rapports PDF, publication aux clients, interventions de techniciens).
  Trois rôles : admin, client, technicien.
  Technologies :
  - frontend React 19, TypeScript 5.9, Vite 7, Three.js (carte 3D de la résidence), Vitest, Playwright ;
  - backend FastAPI 0.162 (Python 3.12), SQLAlchemy 2.1, Alembic, PostgreSQL 17, pytest ;
  - Docker Compose : production sur les ports 8080/8000, pile isolée de test sur 8081/8001 (projet residia-e2e).
  Analyse IA des photos par l'API Groq (modèle vision qwen/qwen3.8-27b), uniquement côté serveur (module backend/app/ai/) :
  - file persistante, cache, quotas (offre gratuite : 200 000 jetons/jour), modes standard, détaillé et adaptatif ;
  - page admin « Analyse intelligente » ;
  - revue humaine obligatoire avant toute anomalie.
- Autonomous-Drone-Inspection/ : simulateur du drone.
  Technologies : ROS 2 Humble, PX4 SITL, Gazebo Harmonic, MAVROS, RTAB-Map/OctoMap, navigation et sécurité maison
  (scripts/navigation/), image Docker uas/sim_stack, conteneur uas_sim, rendu GPU NVIDIA.
  L'exécuteur scripts/appdrone_executor.py (service systemd utilisateur « appdrone-executor », sur l'hôte WSL) reçoit les
  missions de l'application (requêtes signées HMAC avec le secret AppDrone/data/simulator_executor.secret) et lance
  scripts/run_full_inspection.sh.
  Le drone ne fait plus d'IA embarquée : YOLO est retiré de la chaîne active et archivé dans archive/onboard_detection_20261204/.
  Il capture et valide les photos (netteté, exposition, profondeur) ; l'analyse se fait après le vol, avec Groq.
- PROJECT_FINALIZATION/ : rapports (FINAL_*.md), preuves (evidence/), scripts d'exploitation
  (compose_with_groq.sh, sonar_scan.sh, banc d'essai IA dans evidence/ai_benchmark/).
- ai_evaluation/ : scripts d'évaluation IA (les jeux de données sont hors Git).

2. CE QUI A ÉTÉ RÉALISÉ (avant le formatage)
- Intégration Groq complète et testée (backend 115 tests, frontend 33 tests), sur la pile isolée uniquement.
- Retrait de YOLO du simulateur. Nouvelle image uas/sim_stack:no_onboard_ai_20261204 (7,4 Go au lieu de 18,6), validée par
  11 démarrages au sol sur 11 après correction.
- Vol de validation : 3 points sur 3 photographiés, atterrissage sur H confirmé, mais repli d'urgence
  « home_descent_corridor_unsafe » à 11 cm du sol (première occurrence, à analyser).
- Nettoyage : code mort supprimé, DataSum et sa galerie retirés, 107 anciens runs supprimés, dépôt unique Drone.

3. FICHIERS NÉCESSAIRES QUI NE SONT PAS DANS GITHUB : à remettre en place depuis la sauvegarde
- Drone_fichiers_locaux/secrets/AppDrone.env → /home/amine/Project/AppDrone/.env
- Drone_fichiers_locaux/secrets/AppDrone_data/ → /home/amine/Project/AppDrone/data/ (simulator_executor.secret, en lecture seule)
- Drone_fichiers_locaux/cartes_3d/… → même chemin relatif sous /home/amine/Project/ (notamment
  Autonomous-Drone-Inspection/gazebo_simulation/worlds/custom_map.glb, absent de GitHub) ;
  residence_saada.glb vient de Git LFS (git lfs pull)
- Drone_fichiers_locaux/modeles/yolo/ → Autonomous-Drone-Inspection/models/yolo/ (poids historiques, à conserver)
- Drone_fichiers_locaux/archives/map_cache → Autonomous-Drone-Inspection/rosbags/map_cache
- Drone_fichiers_locaux/archives/PROJECT_FINALIZATION_backups → PROJECT_FINALIZATION/backups (contient secrets/e2e.env
  pour la pile isolée)
- Sauvegarde rosbags/ (app_missions, ai_eval_20261129, preserved_user_runs_20261129) → Autonomous-Drone-Inspection/rosbags/
- Sauvegarde datasets → ai_evaluation/datasets/
- Drone_fichiers_locaux/config_systeme/systemd_user/* → ~/.config/systemd/user/ ; puis
  systemctl --user daemon-reload && systemctl --user enable --now appdrone-executor appdrone-docker-mounts
- Images Docker : docker load < sim_stack_no_onboard_ai.tar.gz (et latest) ; volume px4_build depuis px4_build.tgz.
  NE PAS reconstruire uas/sim_stack depuis zéro : les versions apt changent et PX4 ne reçoit plus les capteurs.
- Base de production : docker compose up -d db, puis pg_restore du fichier residia_prod.dump ; restaurer le volume des
  fichiers téléversés ; ensuite seulement api et web.
- Je te donnerai GROQ_API_KEY et SONAR_TOKEN dans l'environnement de la session : ne les affiche jamais, ne les écris
  jamais dans Git, les journaux ou les rapports.

4. TA MISSION
a) Vérifier l'installation : Docker, GPU dans Docker, Git LFS, fichiers restaurés (liste ci-dessus) ; me dire ce qui manque.
b) Remettre en route, dans l'ordre :
   - la base de production ;
   - l'application 8080/8000 (vérifier connexion, missions, rapports) ;
   - le conteneur du simulateur et l'exécuteur ;
   - la pile isolée 8081/8001 via PROJECT_FINALIZATION/compose_with_groq.sh (toujours avec --no-deps).
c) Relancer tous les tests : backend (requirements-dev.txt), frontend (tsc, Vitest), simulateur (suite pytest dans le
   conteneur uas_sim). Corriger ce qui casse.
d) Continuer le travail restant, décrit dans PROJECT_STATUS.md §3 :
   1. refaire un vol de validation sur uas/sim_stack:no_onboard_ai_20261204 et analyser le repli
      « home_descent_corridor_unsafe » (flight_gates.home_corridor_safe, décalage Gazebo→odom) ;
   2. terminer le banc d'essai Groq (stratégies S1–S5 sur dev8, puis évaluation indépendante sim et réel),
      dans le quota gratuit, et rédiger FINAL_AI_BENCHMARK_REPORT.md ;
   3. série de 50 démarrages continus (60 Go libres requis sur C:) ;
   4. SonarQube : A/A/A, couverture du nouveau code ≥ 80 %, Quality Gate validé ;
   5. déploiement de la version Groq en production (pg_dump avant, migration ee0106, retour arrière prêt),
      changement du mot de passe PostgreSQL de production (identique à celui de .env.example) ;
   6. validations restantes : VO/EKF2, vol sans GNSS, cartographie 3D, reconstruction texturée, couverture des façades,
      audit UI en 3 rôles (Playwright), chaîne complète capture → Groq → revue humaine → anomalie → PDF → client →
      intervention, y compris quand Groq est indisponible ;
   7. rapports manquants : FINAL_AI_BENCHMARK_REPORT, FINAL_GNSS_DENIED_VALIDATION, FINAL_TEXTURED_RECONSTRUCTION_REPORT,
      FINAL_COVERAGE_VALIDATION, FINAL_CODE_QUALITY_REPORT.
e) Tenir à jour PROJECT_STATUS.md et PROJECT_FINALIZATION/HANDOVER_NEXT_SESSION.md.

5. RÈGLES
- Ne jamais afficher ni versionner de secret (.env, clés, jetons). Vérifier l'absence de secrets avant chaque push.
- Pas de commande destructive (rm -rf, git reset --hard, git clean, docker system/volume/image prune, docker compose down -v)
  sans mon accord explicite.
- Ne pas supprimer de données (rosbags, datasets, poids, sauvegardes, bases) sans mon accord.
- Ne pas relancer la campagne globale ; aucun entraînement de nouveau modèle ; aucune dépense ni offre payante ;
  ne pas contourner les quotas Groq.
- Ne pas modifier les missions utilisateur planifiées. Commit et push uniquement quand je le demande.
- Ne pas exposer l'application publiquement. Tester d'abord sur 8081/8001 avant de toucher la production.
- Résultats IA : ne jamais présenter Groq comme fiable sans évaluation indépendante ; revue humaine obligatoire.
- Ne me demande une décision que si c'est vraiment nécessaire.
````
