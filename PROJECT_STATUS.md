# État du projet Drone — mise à jour du 7 décembre 2026 (après formatage du PC)

Restauration terminée : voir **`POST_FORMAT_RESTORATION_REPORT.md`** et **`REMAINING_ISSUES.md`**.

- **Emplacement :** le dépôt est dans `/home/amine/Project/Drone/`. Les liens symboliques `/home/amine/Project/{AppDrone,Autonomous-Drone-Inspection,PROJECT_FINALIZATION,ai_evaluation}` conservent les anciens chemins absolus.
- **Production (8080/8000) :** données du 4 déc. restaurées, migration `ee0106` appliquée, Groq actif. Il faut réappliquer la clé après chaque redémarrage (RI-06).
- **Pile isolée (8081/8001) :** copie des données de production, Groq actif.
- **Simulateur :** image reconstruite `uas/sim_stack:no_onboard_ai_20261205` (= `latest`), PX4 v1.15.2 recompilé. Corrections : MAVROS 2.17, `rootfs/etc`, fuite de descripteurs de l'exécuteur, outils `tmux`/`ffmpeg` sur l'hôte.
- **Tests :** backend 115/1, frontend 33/33, simulateur 587 réussis et 2 ignorés.
- **Vols :** vol 1 réussi (3/3 photos, H à 2,1 cm). Vol 2 : photos validées, mais atterrissage d'urgence hors H (RI-01).
- **Rendu GPU :** fuite toujours présente (345 Mo/min), les vols restent en rendu logiciel.
- **Données perdues :** 1 905 photos des 1er et 2 déc., état de l'exécuteur, jeux de données IA (RI-03).

---

# État du projet Drone — 4 décembre 2026

Dépôt unique : `git@github.com:aMiNe-eLKaRMi/Drone.git`.

| Dossier | Contenu |
|---|---|
| `AppDrone/` | Application web Residia : React/TypeScript/Vite, FastAPI, PostgreSQL, Docker |
| `Autonomous-Drone-Inspection/` | Simulateur : ROS 2 Humble, PX4 SITL, Gazebo Harmonic, MAVROS, RTAB-Map |
| `PROJECT_FINALIZATION/` | Rapports de finalisation (`FINAL_*.md`), preuves (`evidence/`), scripts d'exploitation |
| `ai_evaluation/` | Scripts d'évaluation IA (les jeux de données restent en local) |

Restent **en local, hors dépôt** :
- les secrets (`.env`) ;
- les données de `rosbags/` ;
- les jeux de données ;
- les poids des modèles ;
- `PROJECT_FINALIZATION/backups/` ;
- les traces Playwright.

Les fichiers importants exclus du dépôt (secrets, cartes `.glb`, archives, sauvegardes, runs cités comme preuves) ont une **copie** dans `/home/amine/Drone_fichiers_locaux/` (voir son `LISEZMOI.md`).

La carte `residence_saada.glb` (289 Mo) est stockée via Git LFS.

## 1. Ce qui fonctionne et a été validé

### Simulateur sans IA embarquée
- **YOLO retiré de la chaîne active.** `capture_validation_node` remplace `detection_node` : pendant le vol, le drone capture et valide les photos (netteté, exposition, profondeur) ; l'analyse se fait après le vol. Le code YOLO est archivé dans `Autonomous-Drone-Inspection/archive/onboard_detection_20261204/`.
- **Nouvelle image `uas/sim_stack:no_onboard_ai_20261204`** : 7,38 Go contre 18,6 Go. Elle est dérivée de `latest`, avec des paquets système identiques. `latest` est conservée pour le retour arrière.
- **12 démarrages au sol** : 11 réussis sur 11 après correction (le cycle 1 a échoué à cause d'un bit exécutable manquant, corrigé et couvert par un test).
  - Validation des captures prête en 69 s en médiane.
  - Cycle complet en 145 s.
  - Conteneur : −866 Mo de RAM ; GPU : 32 Mo au lieu de 133 Mo.
  - Détail : `PROJECT_FINALIZATION/FINAL_STARTUP_RELIABILITY_REPORT.md`.
- **Vol réel en simulation sur la nouvelle image** : 3 points photographiés sur 3, atterrissage physique confirmé sur H (erreur de 5 cm, désarmement vérifié). **Le vol n'est pourtant pas validé** : à 11 cm du sol, le contrôle du couloir de descente a déclenché un repli d'urgence (`home_descent_corridor_unsafe`), une première dans l'historique des vols. Hypothèse : l'exemption du support de H dépend d'un décalage Gazebo→odom mesuré à chaque lancement. Un second vol est nécessaire pour savoir si c'est reproductible (`FINAL_STARTUP_RELIABILITY_REPORT.md` §6).

### Analyse IA par Groq (AppDrone)
- Module `backend/app/ai/` :
  - la clé reste côté serveur, n'est jamais envoyée au navigateur, et les identifiants d'organisation sont masqués dans les journaux ;
  - schéma de réponse strict, file persistante, cache, modes standard, détaillé et adaptatif ;
  - plafond journalier de jetons ;
  - **revue humaine obligatoire** avant toute création d'anomalie.
- Page d'administration « Analyse intelligente » : estimation de durée en jours, confirmation avant toute analyse de masse.
- La pile isolée 8001/8081 fonctionne avec Groq. **La production 8080/8000 n'a pas encore été migrée.**

### Qualité
- **AppDrone backend** : 115 tests réussis, 1 ignoré (les 7 tests de la galerie DataSum ont été retirés avec elle) ; ruff sans alerte.
- **Frontend** : tsc OK, 33 tests Vitest ; `npm audit` sans vulnérabilité.
- **Simulateur** : 588 tests réussis, 1 ignoré, avant la suppression des runs. Depuis : compilation et ruff OK ; 424 tests hors ROS réussis sur l'hôte. La suite complète, qui tourne dans le conteneur `uas_sim`, est à relancer au redémarrage de Docker Desktop.
- **Nettoyage du code** :
  - importations et variables inutilisées supprimées (≈ 80) ;
  - `shell=True` retiré ;
  - chemins `/tmp` codés en dur remplacés ;
  - schéma de l'URL de l'exécuteur validé.
  - Voir `PROJECT_FINALIZATION/CLEANUP_INVENTORY.md`.

### Nettoyage du 4 décembre 2026 (à la demande de l'utilisateur)

- **DataSum supprimé**, avec la galerie « photos archivées de la campagne » de l'application (backend, frontend, montage Docker). L'analyse Groq porte désormais uniquement sur les captures des runs du simulateur.
- **107 runs de simulation supprimés** (42 Go). Les 18 runs cités comme preuves sont déplacés dans `Drone_fichiers_locaux/runs_preuves/`. Les photos déjà importées dans l'application ne sont pas touchées : ce sont des copies dans son propre stockage.
- **Code inutilisé supprimé** :
  - copie de développement `dev_iss45`, environnement `dev_venv`, worktree orphelin ;
  - 5 scripts obsolètes ;
  - importations et variables mortes dans les tests.
- Dépendance `opentelemetry-api` épinglée en 1.45.3 : la version 1.46 casse FastAPI 0.162.

## 2. Résultats IA, à lire avec prudence

- **Groq (`qwen/qwen3.8-27b`)** :
  - les premiers prompts répondaient toujours « qualité insuffisante » ou « aucun défaut » ;
  - le prompt v1.6 avec raisonnement `medium` détecte de vrais défauts, mais souvent dans la mauvaise classe ;
  - **le banc d'essai n'est pas terminé**, et rien ne permet encore de présenter Groq comme fiable.
- **Quota gratuit** : 200 000 jetons par jour, soit environ 55 à 75 analyses par jour. Analyser les 1 628 photos prendrait environ 30 jours.
- **YOLO historique** : macro-F1 de 0,88 sur les images simulées, mais **0 fissure réelle détectée sur 15**. Ce n'est pas une preuve de généralisation.
- Les décors de corrosion simulés sont des rectangles noirs, ce qui limite la portée du banc d'essai simulé.

## 3. Ce qui reste à faire

1. **Banc d'essai Groq** (en pause) :
   - terminer les stratégies S1 à S5 sur `dev8` (`PROJECT_FINALIZATION/evidence/ai_benchmark/`, unité `groq-benchmark`) ;
   - choisir la meilleure ;
   - l'évaluer indépendamment sur les images simulées de test, puis sur les fissures réelles Özgenel ;
   - rédiger `FINAL_AI_BENCHMARK_REPORT.md`.
2. **Série de 50 démarrages continus** : il faut 60 Go libres sur C: (58 actuellement). Libérer de l'espace (par exemple le cache de construction Docker, 20,8 Go récupérables) est une décision de l'utilisateur.
3. **SonarQube** :
   - exporter `SONAR_TOKEN` et relancer le serveur (`docker start sonarqube`, arrêté pendant les séries) ;
   - puis `bash PROJECT_FINALIZATION/sonar_scan.sh` ;
   - objectif : A/A/A, couverture du nouveau code ≥ 80 %, Quality Gate validé.
4. **Déploiement en production (8080/8000)** :
   - `pg_dump`, puis reconstruction de l'API et du web, migration `ee0106` ;
   - retour arrière possible avec les tags `before_groq_20261204` ;
   - changer le mot de passe Postgres de production, identique à celui de `.env.example`.
5. **Validations restantes** :
   - VO/EKF2 et vol sans GNSS ;
   - cartographie 3D et reconstruction texturée ;
   - couverture des façades ;
   - audit de l'interface en 3 rôles (Playwright) ;
   - chaîne de bout en bout « capture → galerie → Groq → revue humaine → anomalie → PDF → client → intervention », y compris quand Groq est indisponible.
6. **Rapports encore à écrire** :
   - `FINAL_AI_BENCHMARK_REPORT` ;
   - `FINAL_GNSS_DENIED_VALIDATION` ;
   - `FINAL_TEXTURED_RECONSTRUCTION_REPORT` ;
   - `FINAL_COVERAGE_VALIDATION` ;
   - `FINAL_CODE_QUALITY_REPORT`.
7. **Vol de validation à refaire** sur `uas/sim_stack:no_onboard_ai_20261204`, avec analyse du repli `home_descent_corridor_unsafe` à l'atterrissage, avant de remplacer `latest`.
8. **Petit correctif proposé** : en diagnostic au sol, le lanceur renvoie 1 parce que `validate_inspection_run.py` exige un travail d'inspection qui n'a jamais lieu dans ce mode (voir le rapport de démarrage, §5).

## 4. État au moment de la mise en pause

- **Banc d'essai Groq** : arrêté (`systemctl --user stop groq-benchmark`) ; les résultats sont conservés. Reprise : `systemctl --user start groq-benchmark`.
- **Exécuteur AppDrone** : actif.
- **SonarQube** : arrêté (volumes conservés).
- **Vol de validation** : terminé ; l'hôte est propre et l'exécuteur actif. Journal : `PROJECT_FINALIZATION/evidence/ros_startup/flight_no_onboard_ai/flight.log`.
- **Reprise détaillée** : `PROJECT_FINALIZATION/HANDOVER_NEXT_SESSION.md` et `CURRENT_PROGRESS.md`.

## 5. Précautions

- Ne jamais versionner de `.env`, de clé Groq ni de jeton Sonar.
- Ne pas relancer la campagne globale de 1 628 points.
- Ne pas supprimer les rosbags restants, les poids ni les sauvegardes sans décision explicite.
- Pour Docker Desktop, passer les secrets par un fichier d'environnement temporaire en mode 600 (`PROJECT_FINALIZATION/compose_with_groq.sh`).
