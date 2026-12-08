# Problèmes restants après la restauration post-formatage

**Date :** 7 décembre 2026.

**Contexte :** restauration du PC du 5 au 7 décembre 2026. Le rapport complet est dans `POST_FORMAT_RESTORATION_REPORT.md`.

Les preuves citées sont rangées dans `PROJECT_FINALIZATION/evidence/post_format_20261205/`, sauf mention contraire.

Gravité : Critique, Haute, Moyenne, Basse. Priorité : P1 (avant toute campagne), P2 (prochaine session), P3 (plus tard).

## État au 8 décembre 2026, soir (refonte web)

Rapport : `PROJECT_FINALIZATION/FINAL_WEB_REDESIGN_REPORT.md`.

| ID | Gravité / priorité | Statut | Description et suite à donner |
|---|---|---|---|
| WR-01 | Moyenne / P2 | OUVERT (par conception) | Seules 3 photos sur 6 342 ont un appartement **certain**. Une photo de façade n'est jamais rattachée arbitrairement ; un client ne voit une photo que si elle est validée et associée avec certitude, ou corrigée, à son logement. Pour une démonstration côté client, l'administrateur doit d'abord corriger l'association des photos concernées (visionneuse → « Appartement associé ») |
| WR-02 | Basse / P3 | ACCEPTÉ | Mission `3348e5b1` (1 633 photos, 16 sorties) : les dossiers de sortie ont été supprimés avant cette session ; aucune proposition du référentiel n'est possible, toutes les photos sont « À examiner ». Les vidéos de ces sorties sont indisponibles |
| WR-03 | Basse / P3 | ACCEPTÉ | 6 342 photos sont « Non validées » en production : aucune décision humaine n'existait avant la refonte (les 39 constats IA historiques sont tous « pending »). La validation reste un travail d'administrateur ; la validation groupée « sans anomalie » accélère le tri, mais ne confirme jamais d'anomalie |
| WR-04 | Moyenne / P2 | OUVERT | SonarQube, simulateur : la Quality Gate échoue uniquement sur la couverture du code nouveau (0 %), issu du commit utilisateur `999a814` du 8 déc. à 15:58. Le rapport de couverture du simulateur se produit dans `uas_sim` ; il n'a pas été relancé ici, car certains tests démarrent des processus de simulation, interdits par la mission. Aucun nouveau problème (0 nouvelle violation). Voir `FINAL_SONARQUBE_AUDIT.md` |
| WR-05 | Basse / P3 | ACCEPTÉ | 6 tests Playwright historiques sont ignorés avec un motif écrit : ils testent des fonctions retirées par la mission (zone commune, création d'intervention hors inspection, menu « signalements » du client, ancienne galerie de campagne, planification manuelle). Les specs de vol ne sont pas lancées (aucune simulation) |
| WR-06 | Basse / P3 | ACCEPTÉ | Les signalements (tickets) d'un client ne sont plus accessibles depuis son menu ni par URL (§13 : menu limité à 5 entrées). Les données sont conservées ; l'administrateur les voit toujours |
| WR-07 | Basse / P3 | ACCEPTÉ | Interventions antérieures à la refonte (6 en production) : statuts relus dans la nouvelle nomenclature ; sans créneau horaire, elles affichent leur date « (horaire non précisé) » |
| WR-08 | Basse / P3 | OUVERT | La page Zones reste joignable par l'administrateur via l'URL directe `/app/zones` (retirée du menu ; données conservées pour le simulateur). La supprimer est possible si les zones ne servent plus |
| WR-09 | Basse / P3 | ACCEPTÉ | Aperçu PDF intégré : il s'affiche dans les navigateurs de bureau ; un Chromium sans interface montre un cadre gris (pas de visionneuse PDF). Le téléchargement fonctionne partout |
| WR-10 | Basse / P3 | OUVERT | ESLint : 110 avertissements, des `any` hérités pour la plupart ; 0 erreur |

## État au 8 décembre 2026, 15 h (finalisation)

Le détail du 7 déc. est conservé plus bas. Il est complété ici, sans être réécrit.

| ID | Nouveau statut | Résumé |
|---|---|---|
| RI-01 / sortie 13 | **PARTIEL** | Même famille : `AUTO.LAND` hors H sur un conflit de voxels en direct. Cause démontrée sur la sortie 13 (run `024401_295080`) : intrusion de 0,15–0,4 m de voxels de façade, hors de toute enveloppe statique ; l'échappement n'acceptait que le statique. Corrigé par `live_voxel_escape` (6 tests). Vols B12 : 3 sorties posées sur H (0,8 / 3,6 / 4,3 cm), mais la situation ne s'est pas présentée. Reste à faire : plusieurs vols longs pour mesurer le taux de retour sur H |
| RI-02 (fuite GPU) | **ACCEPTÉ, contourné** | Rendu logiciel conservé. En vol B12 : RAM stable (5,0–5,3 Go disponibles sur 35 min), GPU inutilisé |
| RI-09 / A-18 (mot de passe PG) | **BLOQUÉ** | Opération coordonnée à décider par la propriétaire ; base non exposée hors de Docker |
| RI-10 (SonarQube) | **FAIT** | Jeton en fichier ; Quality Gates PASSED ; voir `FINAL_SONARQUBE_AUDIT.md` |
| RI-08 (limite de connexion Playwright) | **CONNU** | Toujours atteignable en enchaînant toutes les suites : verrouillage de 15 min observé à 14:24, puis tout est repassé à 14:41. `test-results/` est vidé à chaque exécution : utiliser `--output` ailleurs pour garder le cache de session |
| RI-13 (stockage) | **INFO** | `rosbags` = 42 Go ; C: 681 Go libres |

### Nouveaux points ouverts

| ID | Gravité | Description | Proposition |
|---|---|---|---|
| RI-16 | Moyenne | Couverture du simulateur non mesurée : `pytest-cov` absent de `uas_sim`, d'où 0 % dans SonarQube alors que 551 tests passent | Ajouter `pytest-cov` à l'image du simulateur lors de sa prochaine reconstruction |
| RI-17 | Basse | 29 alertes SonarQube `typescript:S9383` (promesses non attendues dans des `onClick`) | Ajouter `void` ou `.catch` endroit par endroit, avec relecture visuelle |
| RI-18 | Basse | Le texte d'origine d'une anomalie de référence garde « Logement : attribution à confirmer » après l'attribution humaine (le PDF montre pourtant le bon logement) | Régénérer ce suffixe à l'attribution |
| RI-19 | Basse | Image web en root (`nginx:1.28-alpine`, SonarQube S6471) | Passer à `nginx-unprivileged` (port interne 8080) |
| RI-20 | Moyenne | Pas de copie de sauvegarde hors du disque C: : aucun disque externe | Copier `backups/20261208_final` (595 Mo) sur un support externe ; définir `APPDRONE_BACKUP_MIRROR` |
| RI-21 | Basse | Jeton SonarQube sans droit d'administration des alertes : les 4 revues ne sont pas enregistrées dans SonarQube | Un administrateur SonarQube reprend les justifications de `FINAL_SONARQUBE_AUDIT.md` |
| RI-22 | Basse | 21 points sans défaut de B12 non reconnus (similarité < 0,70) ; ils sont « à examiner », jamais déclarés sains | Accepter tel quel, ou enrichir la signature visuelle sans baisser le seuil |

## A. Problèmes ouverts

### RI-01 — Retour à H interrompu, atterrissage d'urgence hors H

- **Composant :** simulateur, navigation de retour (`path_follower`, carte d'obstacles en direct).
- **Gravité :** Haute. **Priorité :** P1. **Statut :** ouvert, non analysé en profondeur (hors périmètre de la restauration).
- **Description :** le 2ᵉ vol de validation (mission `19767178`, run `full_inspection_20261207_032717_66439`) a bien photographié les 3 points sur 3 et les a validés. Ensuite, sur la route de retour mise en cache, le drone n'a plus progressé au point (−6,5 ; 21,0 ; 14,5) dans le repère odom :
  - après 150 s, `waypoint_timeout` ;
  - la replanification a été refusée (`stale_or_unsafe_current_state`, carte d'obstacles vieille de 141 s) ;
  - la sécurité a déclenché un `AUTO.LAND` ;
  - le drone s'est posé **hors H, à 22 m**, et a été désarmé.
- **Cause :** hypothèse seulement. La carte d'obstacles a cessé d'être rafraîchie, ou la route a été bloquée par des voxels accumulés (40 816 → 55 572 voxels). Aucune saturation mémoire n'a été observée (5,4 Go disponibles) ; le CPU était très chargé (≈ 8 cœurs, rendu logiciel). Ce n'est **pas** le motif `home_descent_corridor_unsafe` du 4 décembre.
- **Preuves :** `navigation.log` et `resources.jsonl` du run, avec les lignes `RETURN_REPLAN_REJECTED` et `GEOFENCE`.
- **Impact :** sur 3 sorties, 2 se sont posées sur H (2,1 cm et 3,9 cm). La fiabilité du retour n'est pas démontrée.
- **Solution proposée :** analyser pourquoi `map_age` dépasse 140 s, puis refaire au moins 5 vols identiques et mesurer le taux de réussite. Ne pas relâcher les garde-fous.

### RI-02 — Fuite mémoire du rendu GPU sous WSL (ISS-02), toujours présente

- **Composant :** Gazebo/Ogre2 via Mesa D3D12 (WSLg), pilote NVIDIA 616.92.
- **Gravité :** Haute. **Priorité :** P3. **Statut :** contourné (rendu logiciel).
- **Description :** mesure au sol de 180 s, à 4 Hz en 1280×720 :
  - **RTX (D3D12) : 345 Mo/min** (1 998 → 3 035 Mo), avec 20 % de GPU et 1,2 Go de VRAM utilisés ;
  - **llvmpipe : 0 Mo/min** (3 292 Mo stables), pour 1,94 cœur.
  - Ces valeurs sont identiques à celles du 30 novembre (339 et 0 Mo/min).
- **Cause :** confirmée en externe (chemin Mesa/D3D12 de WSL), indépendante du projet.
- **Preuves :** `gz_memory_experiment_post_format.log` et `gz_memory_gpu_samples.log`.
- **Impact :** les vols tournent sur le CPU (≈ 8 à 12 cœurs en pointe), et le GPU ne sert pas au rendu de la simulation.
- **Solution proposée :**
  - garder `20-software-renderer.conf` ;
  - retester après chaque mise à jour du pilote NVIDIA ou de WSL ;
  - autre piste : rendu GPU en Linux natif ou avec EGL NVIDIA sans D3D12 (à étudier).

### RI-03 — Pertes de données faute de sauvegarde avant le formatage

- **Composant :** données AppDrone et simulateur.
- **Gravité :** Haute. **Priorité :** P2. **Statut :** perte constatée ; seule l'utilisatrice peut fournir une autre sauvegarde.
- **Éléments absents de `Drone_fichiers_locaux`** (consignés dans le guide, mais jamais copiés) :
  - images Docker `uas/sim_stack:*` et volume `px4_build` : reconstruits, voir RI-04 ;
  - archive `residia_uploads.tgz` du 4 décembre. Seule celle du **29 novembre** existe. Conséquence : **1 905 pièces jointes** créées les 1er et 2 décembre (photos de la campagne) sont référencées en base **sans fichier** ;
  - dump de la pile isolée `residia_e2e.dump`. La base de test a été rechargée depuis le dump de production du 4 décembre ;
  - `rosbags/app_missions/` : état de l'exécuteur et des missions avant le formatage ;
  - `rosbags/ai_eval_20261129/` et `rosbags/preserved_user_runs_20261129/` ;
  - `ai_evaluation/datasets/` (2,3 Go, dont les fissures réelles Özgenel) ;
  - `evidence/ai_benchmark/usage.db`.
- **Impact :**
  - le banc d'essai Groq ne peut pas reprendre (jeux dev/test absents) ;
  - les 23 missions utilisateur `planned` de la production sont inconnues de l'exécuteur. *Hypothèse non testée, pour ne pas les modifier :* leur lancement échouera, et il faudra les replanifier ;
  - les pages de mission et les PDF qui citent ces 1 905 photos n'afficheront pas les images.
- **Solution proposée :** rechercher une autre copie (disque externe, cloud). Sinon, accepter la perte et replanifier les missions.

### RI-04 — Image du simulateur reconstruite avec des paquets plus récents

- **Composant :** `uas/sim_stack:no_onboard_ai_20261205` (= `latest`).
- **Gravité :** Moyenne. **Priorité :** P2. **Statut :** fonctionnel (2 vols, 2 diagnostics au sol), à consolider.
- **Différences avec l'image validée** (`evidence/ros_startup/pk_latest.txt`) :

  | Paquet | Image validée | Image reconstruite |
  |---|---|---|
  | `gz-sensors` | 8.2.2 | 8.4.0 |
  | `gz-physics` | 7.8.0 | 7.9.0 |
  | `gz-transport` | 13.6.0 | 13.7.1 |
  | MAVROS | 2.16.0 | **2.17.0** |
  | mavlink | 2026.9.9 | 2026.11.11 |
  | `ros2cli` | 0.18.20 | 0.18.21 |

  Gazebo sim (8.15.0) et PX4 (v1.15.2) sont identiques. Le dépôt OSRF ne publie plus les anciennes versions : une reconstruction à l'identique est impossible.
- **Impact :** d'autres changements de comportement non détectés restent possibles.
- **Solution proposée :**
  - **sauvegarder dès maintenant l'image et le volume** (`docker save`, `tar` du volume `autonomous-drone-inspection_px4_build`) sur le disque externe ;
  - faire la série de 12 démarrages au sol.

### RI-05 — Clé Groq exposée dans la conversation

- **Gravité :** Haute (sécurité). **Priorité :** P1. **Statut :** ouvert, action de l'utilisatrice.
- **Description :** la clé a été collée en clair dans la session Claude Code du 5 décembre. Elle est stockée en mode 600 dans `~/.config/appdrone/groq.key`, hors Git, et n'apparaît dans aucun rapport ni journal du projet.
- **Solution :** la **révoquer et la régénérer** sur console.groq.com. Ensuite :
  1. réécrire `~/.config/appdrone/groq.key` avec `read -rs`, pour que la clé n'apparaisse jamais à l'écran ;
  2. relancer la commande ci-dessous pour les deux piles.

```bash
cd /home/amine/Project/AppDrone
export GROQ_API_KEY="$(cat ~/.config/appdrone/groq.key)" AI_ANALYSIS_ENABLED=true \
       GROQ_REASONING_EFFORT=medium GROQ_MAX_COMPLETION_TOKENS=3000
bash ../PROJECT_FINALIZATION/compose_with_groq.sh .env up -d --no-deps api
bash ../PROJECT_FINALIZATION/compose_with_groq.sh \
     /home/amine/Project/Drone/PROJECT_FINALIZATION/backups/20261129_phase0/secrets/e2e.env \
     -p residia-e2e -f docker-compose.yml -f docker-compose.test.yml up -d --no-deps api
unset GROQ_API_KEY
```

### RI-06 — Clé Groq perdue au redémarrage de Windows

- **Composant :** `appdrone-docker-mounts` (`AppDrone/scripts/ensure_docker_mounts.sh`) et `compose_with_groq.sh`.
- **Gravité :** Moyenne. **Priorité :** P2. **Statut :** ouvert (décision de l'utilisatrice sur le stockage de la clé).
- **Description :** constaté le 7 décembre. Au démarrage, `docker compose up -d db api web` recrée l'API **sans** `GROQ_API_KEY`, ce qui désactive l'analyse IA en production. Il faut relancer la commande de RI-05. **Reproduit à nouveau** au redémarrage suivant (constaté le 7 décembre à 10 h 24) : la production était sans clé et la pile de test l'avait conservée. La clé a été remise sur la production avec la commande de RI-05.
- **Solution proposée (non appliquée) :** au choix,
  - `ensure_docker_mounts.sh` passe par `compose_with_groq.sh` quand `~/.config/appdrone/groq.key` existe ;
  - ou la clé est ajoutée à `AppDrone/.env` (fichier ignoré par Git, mode 600).

### RI-07 — Réglages Groq non persistés

- **Gravité :** Moyenne. **Priorité :** P2. **Statut :** contourné à chaud.
- **Description :** avec `GROQ_REASONING_EFFORT=medium`, la valeur par défaut `GROQ_MAX_COMPLETION_TOKENS=1200` provoque un HTTP 400 (réponse tronquée) sur 1 photo sur 3. Le banc d'essai utilisait 3 000. Les deux piles tournent maintenant avec 3 000, mais ce réglage n'est écrit nulle part de façon durable (même mécanisme que RI-06).
- **Solution proposée :** fixer `medium`/3000 dans les valeurs par défaut de `docker-compose.yml`, ou dans `.env`.

### RI-08 — Playwright bloqué par la limitation des connexions

- **Composant :** `backend/app/security.py` (10 connexions par compte et 100 par IP, sur 15 min) et les specs `e2e/`.
- **Gravité :** Basse. **Priorité :** P3. **Statut :** contourné pour les tests.
- **Description :** toute connexion réussie est comptée. Une suite Playwright longue se bloque donc elle-même. Les specs ont été lancées une par une, en vidant `login_attempts` **dans la base de test uniquement**. Le code de sécurité n'a pas été modifié.
- **Solution proposée :** réutiliser un `storageState` par rôle dans les specs, ou ne compter que les échecs.

### RI-15 — Specs Playwright écrivant dans `AppDrone/docs/validation/`

- **Gravité :** Basse. **Priorité :** P3.
- **Description :** `executor-offline`, `ux-tour`, `ui-states`, `gallery` et d'autres enregistrent leurs captures sous `../docs/validation/...` (chemins codés en dur), en dehors de `UX_SHOTS`. Une exécution écrase donc des preuves historiques suivies par Git.
- **Solution :** passer tous ces chemins par une variable d'environnement.

### RI-09 — Mot de passe PostgreSQL de production identique à `.env.example`

- **Statut :** déjà connu avant le formatage. **Priorité :** P2. À changer lors d'une maintenance planifiée.

### RI-10 — Analyse SonarQube non réalisée

- **Gravité :** Basse. **Priorité :** P2.
- **Description :** SonarQube 26.12 tourne (installé par l'utilisatrice, `sonarqube-docker`, 2,4 Go de RAM), mais `SONAR_TOKEN` est absent.
- **Solution :** exporter `SONAR_TOKEN` dans le shell, puis lancer `bash PROJECT_FINALIZATION/sonar_scan.sh post_format`. Arrêter SonarQube pendant les vols : le contrôle avant vol exige 10,5 Go de RAM disponible.

### RI-11 — Signalements ruff mineurs

- **Gravité :** Basse. **Priorité :** P3.
- **Description :** ruff 0.17.6 :
  - backend : 2 F401 dans `alembic/` (dont un import volontaire dans `env.py`) ;
  - simulateur : 20 F401/F541/F841, uniquement dans des copies archivées (`archive/`, `docs/validation/*/baseline`).
  - Le code actif est propre.

### RI-12 — Tests du simulateur dépendants de l'affichage

- **Gravité :** Basse. **Priorité :** P3.
- **Description :** avec `DISPLAY=:0` et un `.Xauthority` vide, matplotlib choisit Qt et le processus pytest s'arrête brutalement (`tests/analysis/test_unmeasured_metrics_are_refused.py`). Les suites ont été lancées avec `MPLBACKEND=Agg`.
- **Solution :** fixer `MPLBACKEND=Agg` dans `conftest.py`, ou dans le script qui lance les tests.

### RI-13 — Disque C: et stockage

- **Gravité :** Basse. **Priorité :** P3.
- **Description :** un run de vol occupe ≈ 0,5 à 1 Go dans `rosbags/` (8,7 Go au total, dont 5,5 Go de `map_cache`). Le disque Docker est passé de 22 à 38 Go (images ajoutées, dont SonarQube, et cache de construction de 14,4 Go). 745 Go restent libres sur C:.
- **Solution :** purger le cache de construction Docker **sur décision** de l'utilisatrice.

### RI-14 — Point du rapport précédent non traité

- **Description :** le lanceur renvoie 1 en diagnostic au sol, alors que `run_status` indique `exit_code: 0`. C'est le point 8 de `PROJECT_STATUS.md` : le comportement est le même, et il n'est pas corrigé.

## B. Corrigés pendant la restauration (pour mémoire)

| ID | Problème | Correction | Validation |
|---|---|---|---|
| RC-01 | MAVROS 2.17 publie `/local_position/pose` au lieu de `/uas1/local_position/pose` : le lanceur attendait sans fin la « position PX4 » | `scripts/simulation/run_mavros.sh` : espace de noms `/uas1` si MAVROS ≥ 2.17 (`/` sinon) | Diagnostic au sol puis 2 vols |
| RC-02 | Volume `px4_build` neuf : `rootfs/etc` absent, donc `prepare_px4_startup.py` échoue (`rcS` introuvable) | `docker/bootstrap_px4.sh` crée le lien que PX4 crée à son premier lancement | Vols suivants OK |
| RC-03 | Fuite de descripteurs de l'exécuteur : connexions SQLite non fermées chaque seconde, limite de 1 024 atteinte, d'où `OperationalError` et des délais dépassés côté API | `appdrone_executor.py` : fermeture explicite dans `schedule_queue` et `schedule_plans` | 9 descripteurs stables (au lieu de +2/s), 19 pendant un vol complet |
| RC-04 | Refus « Commande manquante » (avant tout démarrage du simulateur) non reconnu comme sûr, donc file verrouillée | Message ajouté à `safe_preflight_refusal` (même correctif qu'ISS-51) | Nouveau test, 19/19 |
| RC-05 | Outils manquants sur l'hôte Fedora : `tmux` (lanceur) et `ffmpeg` (validation des photos : sinon `no_new_validated_observation` et sorties en boucle) | `dnf install tmux ffmpeg-free` | 2ᵉ vol : `acquired=3` dès la 1ʳᵉ sortie |
| RC-06 | Docker Desktop sans intégration WSL pour FedoraLinux-44 | `settings-store.json` (`IntegratedWslDistros`), copie `.bak_20261205` ; utilisateur ajouté au groupe `docker` | Docker et GPU utilisables depuis WSL |
| RC-07 | Chemins absolus `/home/amine/Project/<sous-projet>` (dépôt désormais dans `Project/Drone/`) | Liens symboliques `Project/{AppDrone,Autonomous-Drone-Inspection,PROJECT_FINALIZATION,ai_evaluation}` vers `Drone/…` | Montages Docker et services systemd OK |
