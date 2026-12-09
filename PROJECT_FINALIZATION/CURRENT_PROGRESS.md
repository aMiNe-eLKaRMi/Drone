# CURRENT PROGRESS — point de reprise

## 8 déc. 2026, soir — REFONTE WEB terminée et déployée

- Toutes les sections §1 à §22 de la mission « refonte fonctionnelle et visuelle » ont été traitées. Rapport : `FINAL_WEB_REDESIGN_REPORT.md` ; matrice : `FINAL_VALIDATION_MATRIX.md` (lignes W1 à W24).
- Production 8080/8000 en révision Alembic `gg0108`, avec les correctifs finaux SonarQube et interface.
- Tests :
  - pytest 143 + 1 ignoré ; Vitest 50/50 ; tsc et ESLint à 0 erreur ; build OK ;
  - Playwright : 21 réussis, 6 ignorés avec motif ;
  - scénario obligatoire 31/31 (deux fois) ; permissions et annulation 44/44 ; persistance OK.
- SonarQube : AppDrone PASSED. Simulateur ERROR sur la seule couverture du code nouveau (WR-04).
- Aucun commit ni push.


## 8 déc. 2026, 15 h — MASTER FINAL MISSION terminée
Toutes les sections ont été traitées. Statuts et preuves : `MASTER_TASKS.md` (tableau « Phase finale ») et `FINAL_VALIDATION_MATRIX.md`. Reprise : `HANDOVER_NEXT_SESSION.md`.

Résumé :
- vols de validation appartement et B12 (112 points, 2 sorties) posés sur le H ;
- 81,3 % de correspondance de référence ;
- vidéos validées dans Chromium ;
- Playwright à 0 problème sur 8081 et 8080 ;
- suites de tests vertes ;
- SonarQube : Quality Gates PASSED ;
- sauvegarde restaurable ;
- prod déployée.

Partiels :
- sortie 13 non observée en vol ;
- GPU ;
- sauvegarde hors disque ;
- couverture Sonar du simulateur.

Bloqué : mot de passe PostgreSQL de production. Pas de commit.

---

# CURRENT PROGRESS — point de reprise

## SESSION DU 4 DÉC. 2026 (mission « Groq, retrait de YOLO, nettoyage ») — état

### Mise à jour 4 déc., ~16:00 UTC (reprise « finalisation »)
- **Échec des démarrages de `capture_only_20261204` : cause trouvée.** 3 cycles sur 3 sont restés bloqués à « attente de la position PX4 » (PX4 : « no gyro selected », « ekf2 missing data »). La reconstruction complète avait installé 462 paquets système de versions différentes (Gazebo plus récent), alors que le volume `px4_build` est compilé contre `latest`. Le retrait de YOLO n'en est pas la cause. Image supprimée ; preuves dans `evidence/ros_startup/`.
- **Nouvelle image `uas/sim_stack:no_onboard_ai_20261204`** (7,38 Go) : dérivée de `latest` (désinstallation de torch, CUDA et ultralytics, puis aplatissement), avec les **1 817 paquets système identiques** à `latest`. Série de 12 cycles en cours : `evidence/ros_startup/series_12_no_onboard_ai_b`.
- **Cycle 1 de `series_12_no_onboard_ai_b` en échec, cause trouvée et corrigée.** Avec la nouvelle image, PX4 a bien fourni une position. En revanche, `ros2 launch` n'a pas trouvé `capture_validation_node.py` : le fichier, réécrit pendant cette session, avait perdu son bit exécutable (644), alors que l'installation en liens symboliques l'exige. Correction : `chmod 755`. Test de non-régression ajouté : `test_installed_programs.py`, qui échoue si le bit est retiré. Ce n'est pas un problème d'image.
- Première tentative (`series_12_no_onboard_ai`) : 2 refus du contrôle de ressources avant vol (mémoire disponible 10 064 Mo < 10 500 Mo). **Garde-fou non abaissé.** SonarQube a été arrêté (`docker stop sonarqube`, volumes conservés ; relance : `docker start sonarqube`), ce qui ramène la mémoire disponible à 11 680 Mo.
- Seuil d'espace libre sur C: : 35 Go pour 12 cycles (12 × ≈ 1,5 Go, plus le plancher de 15 Go du contrôle avant vol). Le seuil de 60 Go reste celui de la série de 50 ; or C: n'a que 58 Go libres. **Décision de l'utilisateur** : libérer de l'espace (par exemple le cache de construction Docker, 20,8 Go récupérables), sans que j'exécute moi-même de purge.
- **Pile isolée 8001/8081 reconstruite et vérifiée** : plafond journalier de 190 000 jetons, estimation en jours, `reasoning=medium`, prompt `facade-v1.6`.
- **Banc d'essai** : stratégies S1 à S5 sur `dev8` dans l'unité `groq-benchmark` (`run_dev_strategies.log`). Le plan figé précédent est arrêté ; ses résultats partiels sont gardés dans `archive_frozen_v1.6_partial/`.
- **Qualité** : AppDrone backend sans finding ruff (F/B/E9) ni Bandit de sévérité moyenne ou plus ; 122 réussis / 1 ignoré. Simulateur : ruff F/E9 propre, `shell=True` et chemins `/tmp` retirés, 587 réussis / 1 ignoré avant les dernières retouches (à relancer après la série). Détail : `CLEANUP_INVENTORY.md` §4 bis.
- **SonarQube** : `SONAR_TOKEN` toujours absent ; serveur arrêté pendant la série.

- **Sauvegardes** : `backups/20261204_groq_session/` (diffs, fichiers avant modification). Tags Docker de retour arrière : `residia-{api,web}:before_groq_20261204` (production) et `:e2e_before_groq_20261204`.
- **Groq (AppDrone)** : module `backend/app/ai/` (client, schémas stricts, quotas, file persistante, cache, modes standard/détaillé/adaptatif, promotion en anomalie après revue humaine), migration additive `ee0106`, page admin « Analyse intelligente ». Clé lue uniquement dans `GROQ_API_KEY` (jamais en clair, jamais côté navigateur) ; les identifiants d'organisation renvoyés par Groq sont masqués (`redact`). Tests : backend 118 réussis / 1 ignoré, couverture 87 % (`app/ai` 92 %) ; frontend tsc OK, Vitest 22/22.
- **Pile isolée 8001/8081** : nouveau code déployé et migré, worker actif, 1er travail réel (3 photos) terminé sans 429. Lancement : `./compose_with_groq.sh <env> -p residia-e2e ...`. **Production 8080/8000 non modifiée.**
- **Banc d'essai** (`evidence/ai_benchmark/`) : manifeste figé (dev 14 / sim 93 / réel 60). Mise au point sur dev uniquement : v1.2 14/14 `insufficient_quality` ; v1.3 et v1.4 14/14 `no_defect` ; v1.5 (observations d'abord) sans effet. Le modèle ne raisonnait pas (≈ 95 jetons de sortie). **Figé : v1.6 + `reasoning_effort=medium`** (premier vrai positif, image propre correcte).
- **Limite découverte** : Groq plafonne aussi à **200 000 jetons/jour** (fenêtre glissante), soit environ 55 à 75 analyses par jour avec raisonnement. L'application a maintenant un plafond `GROQ_MAX_DAILY_TOKENS` (190 000) et l'estimation affichée est en jours (1 628 photos ≈ 30 jours).
- Banc d'essai figé lancé dans l'unité utilisateur `groq-benchmark` (attend le quota, sans relance anticipée) : sim standard (1 image sur 3), réel (1 sur 2), adaptatif (1 sur 3), détaillé (1 sur 6). Suivi : `run_frozen_v1.6.log`. Référence YOLO sur les mêmes images : `yolo_baseline.py`.
- **Image simulateur** `uas/sim_stack:capture_only_20261204` : 7,37 Go (contre 18,6 Go). ros_gz épinglé sur 0.244.27. Série de 12 cycles au sol en cours (`evidence/ros_startup/series_12_capture_only`). `UAS_SIM_IMAGE` peut désigner une image candidate via le fichier de surcharge de chaque run.
- **YOLO retiré de l'architecture active du simulateur** : `capture_validation_node` remplace `detection_node` ; YOLO/RAG/GPU archivés dans `Autonomous-Drone-Inspection/archive/onboard_detection_20261204/` (SHA256SUMS avant/après identiques) ; lanceur, configs, scripts d'analyse (`perception.log`, `frames_valid`, compatibilité avec les anciens runs) et tests mis à jour. Tests : ROS 72/72, simulateur 515 réussis / 1 ignoré.
- **ISS-75 CORRIGÉ** : `uas_sim` démarré avant `uas_source_files` avait des montages vides. `ensure_docker_mounts.sh` le redémarre maintenant, uniquement s'il est inactif (aucun processus PX4/Gazebo/ROS).
- **Dépendances** : AppDrone backend et npm sans vulnérabilité connue ; image API : seul `pip` 25.0.1 est concerné (mis à jour dans le Dockerfile). Simulateur : 123 alertes dans 12 paquets, surtout des paquets système Ubuntu ; torch/filelock disparaissent avec la nouvelle image.
- **SonarQube BLOQUÉ** : `SONAR_TOKEN` absent de la session.

## SESSION DU 3 DÉC. 2026 (prompt « reprise et finalisation ») — état

- **Sauvegarde** : `backups/20261203_session_start/` (archives + diffs des deux dépôts).
- **SonarQube** : serveur 26.11 UP. `SONAR_TOKEN`/`SONAR_HOST_URL` **absents** de l'environnement de la session (profils Bash et Windows vérifiés, sans afficher de valeur). Aucun contournement. `sonar-project.properties` prêts dans les deux dépôts ; scanner npm `@sonar/scan` 5.1.0 dans le scratchpad. Analyses **non faites** : il faut lancer Claude dans un shell où la variable est exportée.
- **ISS-64 CORRIGÉ** (cause réelle : `path_follower` à 90 % d'un cœur, file DDS de 5 poses écrasée pendant un gel de l'interpréteur ; Gazebo et le pont étaient réguliers à 20 ms, prouvé par le rosbag). Fichiers : `stream_drain.py` (nouveau), `path_follower.py`, `safety/obstacles.py`, `safety/visualization.py`, tests. Seuils inchangés. Preuves : `evidence/iss64_flight/` (nominal 0,062 m ; charge + 14 gels de 0,41 s : 0,019 m). Contre-épreuve `pose_loss` en cours.
- **ISS-67 CORRIGÉ** : `appdrone-docker-mounts` abandonnait après 5 min ; montages de l'API vides en production. Relance systemd + contrôle DataSum.
- Tests de référence : simulateur 486 réussis/1 ignoré, ROS 75/75 (avant correctifs) ; simulateur vert après correctifs.
- **ISS-64 contre-épreuve** `pose_loss` : AUTO.LAND immédiat, atterrissage laissé NON confirmé, session arrêtée et mission close par l'API (`d7540104`, pile isolée).
- **ISS-68 CORRIGÉ** : `write_run_status.py` plantait si `landing_result` est null ; prévol planté si aucun point restant.
- **Exécuteur au repos** : sortie anticipée + cache JSON (`read_json_cached`) ; effet CPU à remesurer.
- **Profil VO** (evidence/vo_flights) : vo1 et vo2 NON valides pour la VO (0 puis 28 échantillons, EKF2 `cs_ev_*`=0). Causes prouvées : (1) plugin MAVROS `odometry` non installé (mavros_extras absent, le doc 20 était faux) ; (2) `rgbd_odometry` en BEST_EFFORT → 1,5 Hz ; (3) EKF2 exige < 200 ms entre mesures (4 Hz impossible) ; (4) appariement EKF2/VO. Correctifs : `mavlink_odometry.py`, `vo_velocity.py`, `vo_bridge.py` (vitesse seule, EV_CTRL=4), caméra 6 Hz pour ce profil. Banc au sol bench3 : `cs_ev_vel=1`, 385 échantillons. Vol vo3 en cours.
- Drop-in VO temporaire RETIRÉ (copie dans evidence/vo_flights) ; profil stable par défaut. Vol vo3 terminé PASSED ; CPU exécuteur au repos 4,8 % (60 s).
- **Séries de démarrage (4 déc.)** : `series_50_iss69` (référence) : 2 échecs de démarrage sur 14 (abonnements gz-transport de PX4 perdus). La reprise sur place a échoué et a été retirée. `series_50_gzip` (GZ_IP=127.0.0.1) : 42/42 démarrages réussis, cycle 42 bloqué à l'arrêt (ISS-72). `series_12_udp` (correctif ISS-72) : 12/12, atterrissage confirmé en 3 à 5 s. Vol de validation ISS-72 : `evidence/iss64_flight/iss72_flight.*`.
- Exécuteur actif, profil stable par défaut.
- **À refaire** : série de 50 démarrages après correctifs (l'ancienne, 16 cycles, précède ISS-60/63 : non comparable).
- `audit_logs` : pas de nouvelle accumulation (21 à 52 lignes/jour).


## ✅ CAMPAGNE GLOBALE TERMINÉE (2 déc. 01:39) ET EXPORTÉE — voir `32_GLOBAL_CAMPAIGN_FINAL_RESULTS.md`

1 628/1 628 points, 16 bâtiments, 64 façades, 56 étages. Dernier atterrissage sur le H à 0,016 m, désarmé. Export : `DataSum/campagne_globale_3348e5b1` (1 628 photos, SHA-256 vérifiés, accessibles depuis Docker). **Attention** : la racine historique de DataSum est vide depuis le 1er déc. 14:41 (hors session) ; décision de restauration attendue de l'utilisateur.

## (historique) ⏸ PAUSE DEMANDÉE PAR L'UTILISATEUR (1er déc., 21:22 UTC)

Campagne globale unique `3348e5b1` (production 8080, résidence, 1 628 points, profil stable) **en pause** :
- arrêt opérateur pendant la sortie 13 ; retour au H, posé à 0,038 m, désarmé ; PX4 arrêté ; état `finished` (arrêt opérateur) ;
- **checkpoint : 1 285 / 1 628 points vérifiés**, 13 sorties (11 sur le H, 1 démarrage refusé sans vol, 1 hors H à 117 m) ;
- suivi : `evidence/global_campaign/follow.jsonl` ; C: 66 Go libres.

**Pour reprendre la MÊME campagne** (ne jamais en lancer une nouvelle) :
1. Le backend `retry-safe-startup` n'accepte que `failed` ou `recovery_required`. L'exécuteur, lui, autorise déjà la reprise d'une mission `finished` dont la dernière sortie est réussie, posée sur le H et le checkpoint incomplet (`successful_partial`). Il faut donc ajouter au backend le cas « `finished` avec checkpoint incomplet », avec un test. Ne contourner aucun contrôle.
2. Puis `POST /api/saada/missions/3348e5b1-…/retry-safe-startup` et relancer `python3 evidence/global_campaign/follow.py evidence/global_campaign/follow.jsonl` (sans `--start`).
3. Attention : les commandes d'attente ne doivent pas utiliser `pgrep -f "follow.py"` (elles se trouvent elles-mêmes).
4. Après la réussite complète seulement : export DataSum dans un sous-dossier dédié, avec `DATASUM_MISSION=3348e5b1-0034-4311-8737-cb3cae4f30c9 DATASUM_OUT=/home/amine/Project/DataSum/campagne_globale_3348e5b1 python3 scripts/analysis/build_datasum.py`. Les photos réellement capturées seront peut-être moins de 1 628 : documenter, ne rien fabriquer.
5. À déployer ensuite : ISS-61 (libellé de phase, frontend déjà modifié).

## CONSIGNE EN VIGUEUR (1er déc., ~14:50) : « 15. Validation finale — une seule simulation globale et export des photos »

La consigne précédente (centralisation permanente dans DataSum) est **annulée** par l'utilisateur.
- Architecture, stockage habituel des simulations et DataSum **inchangés**. Aucune redirection automatique des captures.
- Corriger d'abord ce qui compromettrait la campagne, puis lancer **une seule** campagne globale. Mission de production `3348e5b1` (résidence, plan réel : 1 628 points, 16 bâtiments, 64 façades, 56 étages, profil stable), planifiée par l'utilisateur à 14:42.
- Après la réussite complète seulement : **export ponctuel** des photos de cette campagne dans un **sous-dossier dédié** de DataSum, avec `build_datasum.py` (`DATASUM_MISSION`, `DATASUM_OUT`). La racine historique est refusée par le script.
- Interruption : corriger la cause et **reprendre la même campagne** depuis son checkpoint ; ne jamais en relancer une nouvelle.

## État au ~15:05

- WSL a redémarré à 14:22 (troisième fois aujourd'hui). La série de cycles s'est arrêtée à 16 cycles (`evidence/ros_startup/series_50/`).
- **Blocage trouvé et corrigé** : la mission de production `f005501d` (résidence, 14:24) a échoué à l'alignement des repères. Cause : l'abonnement Gazebo du pont des poses (`gazebo_pose_bridge.py`), créé pendant le chargement du monde, était **mort** ; un nouvel abonné recevait 45 Hz. Correctifs :
  - réabonnement automatique si rien n'arrive pendant 2 s ;
  - attente de poses réelles avant l'alignement ;
  - arrêt de la session si la navigation n'a jamais démarré.

  `f005501d` a été close par l'application (arrêt de la session conservée, puis clôture sans vol) : `failed`, aucun vol.
- Appliqués aussi au dépôt : relance bornée de PX4 sur délai d'horloge `gz_bridge`, échec rapide si PX4 disparaît, export OctoMap en fin de run. Tests : simulateur 483 réussis, 2 ignorés (environnement) ; ROS 75/75.
- **En cours** : vol de validation court sur la pile isolée (`evidence/pre_campaign/`), avant la campagne.

## Règles permanentes (rappel)

- Aucun `rm -rf`, `git reset --hard`, `git clean`, `docker … prune`, `compose down -v`, formatage.
- Aucune suppression de runs ni de données sans accord ; DataSum en **lecture seule**.
- Aucun commit ni push sans accord. Purge `audit_logs` en production : **accord requis**.
- Injections de panne uniquement sur la pile isolée (8081/8001).
- Ne pas modifier les scripts du simulateur pendant une mission utilisateur : ses sorties suivantes relisent les scripts.

## État des services

- **Production 8080/8000** : redéployée le 1er déc. à ~09:10 (galerie archivée ISS-39, routes ISS-48).
  - Images précédentes : `residia-{api,web}:before_gallery_20261201`.
  - Sauvegarde : `backups/20261201_phase3_deploy/` (dump vérifié, 32 tables ; `.env` ; compose).
  - Retour arrière : `docker tag residia-api:before_gallery_20261201 residia-api:latest` (idem web), puis `docker compose up -d --no-deps api web`.
- **Pile isolée 8081/8001** : reconstruite à la même version (images précédentes `residia-*:e2e_before_gallery_20261201`).
- **DataSum** monté en lecture seule dans les deux API (`/simulator/datasum:ro`, écriture refusée et vérifiée).
- **Exécuteur** : redémarré à ~09:09 avec les routes ISS-48. Profil **stable**, rendu logiciel.

## Fait dans ce cycle

| Sujet | État | Détail |
|---|---|---|
| ISS-45 (retour au H) | **Corrigé, mesuré hors vol** ; vols de validation en cours | doc 18. 24 cas réels, sous charge : p95 69,8 s → 4,1 s ; maximum 73,0 → 6,0 s ; réussite 75 % → 95,8 % (100 % des départs valides). Causes : GIL partagé, test de dégagement en Python, budgets cumulés. |
| ISS-39 (galerie) | **Corrigé, déployé sur 8080** | `gallery.spec.ts` réussit sur 8080, assertions inchangées. Backend `archive_gallery.py` : SHA-256 vérifié, miniatures en mémoire, administrateur uniquement, anomalies rattachées seulement si même run et même point. |
| ISS-48 (session conservée) | **Implémenté et testé (unitaire)** ; interface et validation en vol à faire | Exécuteur : `/recovery/kept-session/{check,stop}` ; sonde `probe_vehicle_state.py` en lecture seule. Backend : `kept-session-check` et `-stop`, audit y compris des refus. |
| Démarrages ROS (ISS-41/50) | Analyse en cours | 2 causes distinctes sur les 2 refus récents : nœud `communication_preflight` silencieux (`…002601`) ; profondeur à 0 Hz malgré un pont créé (`…204455`). Mode de mesure prévu : `SAADA_GROUND_DIAGNOSTIC=1` (prévol sans armement), 50 cycles. |

**Tests** :

| Suite | Résultat |
|---|---|
| Simulateur | **464 réussis**, 1 ignoré |
| ROS | 75/75 |
| Backend | **78/78** (avec le fichier de métadonnées Saada fourni au conteneur jetable) |
| Vitest | 11/11 |
| tsc | OK |

Sauvegardes de ce cycle :
- `backups/20261201_phase3_iss45/` : versions du dépôt avant application et SHA-256 ;
- `backups/20261201_phase3_gallery/` : avant les modifications de l'application ;
- `backups/20261201_phase3_deploy/` : base, configuration et compose avant déploiement.

Copie de développement : `PROJECT_FINALIZATION/dev_iss45/`, appliquée au dépôt à 09:05, après la fin de la mission utilisateur `b7c2c294` (`finished`).

## En cours

- WSL a encore été arrêté proprement à 11:42 (session fermée depuis Windows) ; série reprise à 13:20 (le script reprend après le dernier cycle enregistré).
- **Série de 50 cycles de démarrage au sol** (Phase 2), lancée à ~11:30 par `evidence/ros_startup/run_series.sh`, pour environ 2 h. **L'exécuteur est ARRÊTÉ pendant la série** : l'application affiche « exécuteur hors ligne ». Après une interruption : `systemctl --user start appdrone-executor`. Résultats : `evidence/ros_startup/series_50/cycles.jsonl`. Mission support : `cc43ea51` (pile isolée, planifiée, jamais lancée).
- Vols ISS-45 terminés : stable 0,072 m et capteurs 0,033 m, sur le H. ISS-48 validé en vol (`dacef752`).

- **Vol ISS-45, profil capteurs** (L13/L14, pile isolée), lancé à ~10:35 par `evidence/iss45_flights/run_sensor_flight.sh`. Ce script installe le fichier temporaire `30-navigation-profile.conf` et le **retire à la fin**. Après une interruption, vérifier qu'il n'est plus dans `~/.config/systemd/user/appdrone-executor.service.d/`, puis `systemctl --user daemon-reload && systemctl --user restart appdrone-executor`.

## Fait depuis 09:25

- **Vol ISS-45, profil stable** (`…090944_20154`) : retour planifié en 0,78 s depuis environ 90 m, posé sur le H à 0,07 m.
- ISS-52 (boucle de relance), ISS-53 (imports concurrents), ISS-55 (hôte éteint avant le run) : corrigés.
- ISS-54 : outil de test, navigateur pendant le vol ; contourné par les vols pilotés par l'API.
- **IA (ISS-56)** : `yolo_saada_ft1` testé sur 40 000 patchs réels (doc 23). Rappel 0,34 %, ROC-AUC 0,54 : non fonctionnel sur le réel.
- Profil 3 (odométrie visuelle → EKF2) **codé et testé unitairement**, pas encore volé :
  - `vo_alignment.py` et `vo_bridge.py` ;
  - `navigation_launch.py` (`visual_odometry:=`) ;
  - paramètres PX4 `EKF2_EV_CTRL=7` ;
  - profil `sensors_vo_experimental`.
- Phase 2 : outils prêts (`startup_cycles.sh`, `classify_startup_cycle.py`, mode `SAADA_GROUND_DIAGNOSTIC_LIGHT`, sonde au blocage). Situation de départ : 35/37 démarrages réussis. Cycles **pas encore lancés** : il faut arrêter l'exécuteur pendant la série.
- Inventaire du stockage : `evidence/storage/`, lecture seule.
- Documents : 18, 22 et 23 créés ; suivi à 56 problèmes.

## À faire ensuite (ordre)

1. Vol ISS-45 en profil capteurs (L13/L14).
2. Panneau ISS-48 dans l'interface, puis scénario en vol : MAVROS coupé sans redémarrage → arrêt refusé ; MAVROS relancé → arrêt autorisé ; puis procédure SITL et clôture.
3. 50 cycles de démarrage au sol (Phase 2).
4. RTAB-Map → EKF2 (Phase 3), cartographie (Phase 4).
5. IA sur données réelles (Phase 6).
6. Base de données : prévention des doublons (Phase 8).
7. Sécurité (Phase 9), interface (Phase 10), stockage (Phase 11), Git (Phase 12).
8. Validation de bout en bout (Phase 13), documents 19 à 25.

## Contradictions à corriger dans 17

- « 17 nouveaux problèmes (ISS-34 à ISS-50), dont 13 corrigés » : il y en avait 18 (jusqu'à ISS-51), dont 14 corrigés.
- Le message final du cycle précédent disait « Tests finaux, tous verts » alors que `gallery.spec.ts` échouait (ISS-39). Il passe désormais.

## Décisions attendues de l'utilisateur

- Purge `audit_logs` en production (07 §1 bis).
- Commit et push.

## Prêt mais non appliqué ou non déployé (attendre la fin de la série)

- `PROJECT_FINALIZATION/dev_iss45/scripts/simulation/run_obstacle_flight.sh` : relance bornée de PX4 sur « gz_bridge timed out waiting for clock message » (cause n° 4, cycle 2).
- `dev_iss45/scripts/run_full_inspection.sh` :
  - échec rapide si PX4 disparaît pendant l'attente de sa position ;
  - export de l'OctoMap (`analysis/octomap.ply`) en fin de run.

  Avant d'appliquer, recopier ce fichier depuis le dépôt s'il a changé entre-temps.
- AppDrone, non déployé :
  - `run_map.py` + `RunMapPanel.tsx` : carte reconstruite, trajectoires planifiée et parcourue, positions EKF2 ;
  - backend 80 réussis, 1 ignoré ; tsc OK.
- IA : `scripts/evaluation/real_crack_experiments.py` et `ai_evaluation/real_world/run_crack_experiments.sh`. Jeu de segmentation réel préparé, découpage 320/69/69. Lancer après la série (GPU et environ 3 Go de RAM).

## 4 déc. 2026 — clôture de la finalisation
- P1 à P11 traités : voir `FINAL_VALIDATION_MATRIX.md` (statuts) et `FINAL_PROJECT_STATUS.md`.
- Déployé en production à environ 05:32 UTC (`FINAL_DEPLOYMENT_REPORT.md`). Retour arrière : images `:pre_20261204`.
- SonarQube BLOQUÉ (jeton absent) : `sonar_scan.sh` est prêt.
- Reprise : `HANDOVER_NEXT_SESSION.md`.

## 09/12/2026 — Corrections finales
Voir `FINAL_FIXES_20261209.md` : validation groupée, validation d'inspection avec rapport PDF automatique versionné, page Rapports, Saada/Inspections corrigés, migration hh0109 déployée en production.
