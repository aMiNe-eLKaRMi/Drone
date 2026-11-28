# Mise à jour prioritaire — pause du 27 novembre 2026, 19:27 UTC

Cette mise à jour remplace les états de reprise antérieurs ci-dessous. Les entrées historiques restent conservées, mais leurs compteurs, processus et instructions ne décrivent plus l’état actuel.

## État vérifié

- Mission de campagne : `c880868e-7eb0-4d77-8a2b-c7fb931100ed`. Le checkpoint `../Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json` contient **812 points distincts validés sur 1 628 (49,88 %), 816 restants**. Il contient 820 observations, donc 8 photos/observations supplémentaires sur des points déjà couverts. Les 820 références image et sidecar contrôlées existent. `unavailable_views` et `failed` sont vides.
- Couverture : bâtiments complets B01, B02, B03, B04, B05, B08, B09 et B13. B12 est partiel (30/112). Façades complètes : B01 (4), B02 (4), B03 (4), B04 (4), B05 (4), B08 (4), B09 (4), B12/FAC4 et B13 (4), soit 33 complètes; B12/FAC1 est partielle (6/32); les autres façades n’ont pas encore de photo validée. Le détail par façade figure dans `RAPPORT_GLOBAL_PROJET.md`.
- Dernière sortie avec photos : `full_inspection_20261127_140126_44731`, 57 nouvelles photos, mais retour échoué : demande coopérative à environ 65 % de batterie, échec de recherche de trajet (`search deadline after 992 nodes`), atterrissage hors H à **63,2846 m**. Le checkpoint conserve ce retour non confirmé comme `outside_H`.
- Dernier run créé : `full_inspection_20261127_191852_22654`. **Aucun décollage, armement ou point photo**. Prévol : 56/56 routes photo acceptées, aucune vue indisponible, mais `return_route: null`; le lanceur s’est arrêté avant navigation, pour ne pas armer sans retour sûr. `run_status.json` indique `startup_failed`, `navigation_launch_not_started`, export `csv_only`, et position au H à ~0 m issue du nettoyage au sol. Ce n’est pas un vol ni une validation de retour.
- Application : la ligne de mission correspondante est `failed`; l’erreur affichée était : `Lancement du contrôleur de navigation : Le processus ROS de navigation n’est pas resté actif; aucun journal navigation.log ni point photo n’a été produit. (run full_inspection_20261127_191852_22654)`. Le motif inférieur est le rejet prévol sans trajet de retour, mais `coverage_preflight.json` n’enregistre pas la raison détaillée de l’échec de recherche.

## Pause et preuves

- Aucun vol, Gazebo, PX4, contrôleur, enregistreur, Playwright, Chrome ou exécuteur WSL actif. Le port 8765 est libre. L’exécuteur a été arrêté proprement avant cette mise à jour; aucun nouveau départ ni enchaînement automatique n’est possible tant qu’il reste arrêté.
- `residia-web-1`, `residia-api-1` et `residia-db-1` sont sains. `uas_sim` et `uas_sim_repair` sont démarrés mais inactifs côté simulation. `residia-e2e-api-1` est arrêté/en état unhealthy. Les conteneurs Hadoop actifs sont sans lien avec Saada.
- Aucun fichier `stop.request` n’est présent. Le champ `stop_request_file` dans `app_mission.json` est un chemin de référence, pas la preuve que le marqueur existe; les demandes anciennes consommées restent dans l’archive de la mission. Ne pas supprimer manuellement `campaign.lock` ou `checkpoint.progress.lock`.
- Branches inchangées : AppDrone `test`, simulateur `main`; aucun worktree supplémentaire utilisé pour ce dernier essai. Les modifications locales, captures, logs et checkpoints sont conservés.
- Espace libre mesuré : WSL `/` **536 Go**; Windows `C:` monté sur `/mnt/c` **108 Go**.

## Dernier diagnostic et prochaine reprise

Le run `full_inspection_20261127_140126_44731` établit une défaillance du retour, pas sa cause profonde complète : la carte de clearance a invalidé le segment vers le H près d’un obstacle, puis la recherche bornée a dépassé 992 nœuds et le contrôleur a engagé `AUTO.LAND`. Les journaux `navigation.log` lignes 3013–3018 montrent le conflit, le délai et le repli; `run_status.json` donne l’atterrissage à 63,2846 m. Le run 191852 a ensuite échoué plus tôt, au prévol, car aucun trajet de retour sûr n’a été trouvé pour la sortie proposée.

La prochaine action est une inspection en lecture seule du résultat de recherche de trajet et de l’état `coverage_preflight.json` du run 191852, puis l’ajout d’un motif précis dans le diagnostic du prévol. Ne lancer un vol qu’après qu’un prévol complet fournisse un trajet de retour vérifié. Garder les seuils de fraîcheur, dégagement et atterrissage; ne pas fabriquer de preuve terminale ni réconcilier le dernier retour hors H comme réussi.

Commandes de reprise (ne pas exécuter pendant la pause) :

```bash
cd /home/amine/Project/AppDrone && docker compose up -d
cd /home/amine/Project/Autonomous-Drone-Inspection && python3 scripts/appdrone_executor.py --root /home/amine/Project/Autonomous-Drone-Inspection --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret
```

Consulter aussi `RAPPORT_AVANCEMENT.md` et `RAPPORT_GLOBAL_PROJET.md`, qui portent le même état courant.

---

## Mise à jour de pause — 26 novembre 2026, 09:50 UTC

Cette entrée est la référence la plus récente. Elle remplace les anciens états de campagne affichés plus bas; les rapports historiques sont conservés sans modification de leurs preuves.

### État réel à la pause

- Mission de résidence `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, état exécuteur `recovery_required`.
- Checkpoint `../Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json` : **516/1 628 points distincts**, soit **31,70 %**, **1 112 restants**. Il contient 522 observations; 516 sont des clés de couverture distinctes. Les 48 observations non vérifiées ne sont pas comptées.
- Aucun processus de vol, Gazebo, PX4, `path_follower`, lanceur, enregistreur, Playwright ou navigateur automatisé n’est actif. Le dernier run est terminé et ses exports sont clos.
- Exécuteur WSL : arrêté proprement après SIGINT; port **8765 libre**. L’état persistant SQLite est conservé.
- AppDrone principal reste sain : `residia-web-1` sur `127.0.0.1:8080`, `residia-api-1` sur `127.0.0.1:8000`, `residia-db-1`. Le conteneur `uas_sim` reste `Up`, mais il ne contient que son shell d’attente et le démon ROS 2; aucun simulateur ni enregistreur ne tourne.
- Une sonde GPS diagnostique qui était restée ouverte dans `uas_sim` a été arrêtée; ses fichiers déjà écrits sont conservés dans le dossier du run. Aucun `stop.request` n’est présent dans le dossier de mission. Les fichiers `campaign.lock` et `checkpoint.progress.lock` existent (vides) : ne pas les supprimer manuellement. Le statut `recovery_required` reste l’autorité pour la reprise.
- Espace libre mesuré : environ **550 Go sous WSL** et **131 Go sur C:**.

### Dernier lancement et résultat observé

- Run : `../Autonomous-Drone-Inspection/rosbags/full_inspection_20261126_090802_43210/`, même ID de mission.
- Depuis l’interface AppDrone, l’action de reprise de récupération a été utilisée. Le test Playwright `saada-outside-h-restart-live.spec.ts` a expiré en attendant une nouvelle clé de checkpoint; il n’a pas validé de vol ni de capture. Sa trace, son contexte et sa capture d’échec restent dans `AppDrone/frontend/test-results/saada-outside-h-restart-li-78e0b-uis-reprise-depuis-AppDrone/`.
- Le prévol a retenu deux routes sûres sur les 31 candidates; les autres recherches ont été différées après la limite de recherche A*. Le contrôleur a ensuite levé `NameError: name 'sys' is not defined` dans `navigation.log:180`, pendant l’appel à `_call_set_mode('OFFBOARD')`. Il n’y a **aucune photo valide** et aucune progression de checkpoint.
- `landing.log:2` et `lifecycle.jsonl` enregistrent le contact physique au H et le désarmement pendant le nettoyage. C’est une preuve de fin de nettoyage au sol, pas une sortie d’inspection réussie. `run_status.json` reste `runtime_failed`, export `csv_only`, code 1; il ne faut ni modifier ce résultat ni créer de preuve de vol.
- Avant la pause, `scripts/navigation/path_follower.py` a reçu l’import `sys`; le test ciblé `test_mode_requests_have_no_OFFBOARD_backlog_during_landing` a réussi. Toutefois le run ci-dessus a encore échoué avec l’ancienne erreur : l’import corrigé n’a donc **pas encore été validé dans un nouveau lancement réel**. Les ajustements de reprise sûre dans `scripts/appdrone_executor.py` et `backend/app/simulator.py` sont également à valider par tests ciblés et par le parcours de récupération navigateur.

### Changements de cette reprise à préserver

- Simulateur, `scripts/navigation/path_follower.py` : import `sys` pour le diagnostic de l’appel de mode; test unitaire ciblé ajusté pour vérifier l’appel sans backlog OFFBOARD.
- Simulateur, `scripts/appdrone_executor.py` : contrôles supplémentaires pour permettre, uniquement après preuves terminales complètes, la reprise d’un échec au sol sans capture et sans altérer le checkpoint.
- AppDrone, `backend/app/simulator.py` : route de reprise sûre étendue à un échec terminal au sol, sous contrôle final de l’exécuteur.
- Ces changements sont locaux, non commités, mêlés aux modifications antérieures des branches `test` (AppDrone) et `main` (simulateur). Aucun reset ou nettoyage n’a été effectué.

### Services et versions à reprendre

- Dépôts : AppDrone `/home/amine/Project/AppDrone`, branche `test`; simulateur `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main`.
- Les conteneurs AppDrone et `uas_sim` sont encore démarrés avec les volumes existants. L’exécuteur n’est plus en mémoire; après vérification du diff et des tests, il faudra le lancer en avant-plan pour que l’API puisse le joindre.
- Commandes existantes :
  ```bash
  cd /home/amine/Project/AppDrone && docker compose up -d
  cd /home/amine/Project/Autonomous-Drone-Inspection && python3 scripts/appdrone_executor.py --root /home/amine/Project/Autonomous-Drone-Inspection --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret
  ```
  Ne pas démarrer de mission avant d’avoir vérifié les changements et réconcilié `recovery_required`.

### Première action à la reprise

1. Vérifier le `git diff` des trois fichiers cités, puis exécuter uniquement les tests ciblés de `path_follower` et de la récupération sans décollage. Confirmer que l’exécuteur ignore sa propre sonde et rejette un état ambigu.
2. Redémarrer l’exécuteur en avant-plan, vérifier l’empreinte du code dans `uas_sim`, l’absence de processus de vol et l’état AppDrone de la mission.
3. Rejouer le parcours de récupération explicite dans `/app/inspections`; confirmer que le checkpoint reste à **516/1 628** et que le premier point sans capture reste à faire.
4. Lancer ensuite un unique essai court explicite. Le critère de passage est une photo valide persistée au checkpoint, puis retour au H et désarmement confirmés. Ne poursuivre les sorties automatiques qu’après ces preuves.
5. Diagnostiquer séparément pourquoi seulement 2/31 routes ont passé la recherche bornée, sans assouplir les sécurités ni compter les points non photographiés.

# Pause de l’intégration Saada — 12 novembre 2026

> **État de reprise le plus récent : voir « Mise à jour vérifiée — 22 novembre 2026, 17:50 (WSL) » plus bas.** Les compteurs historiques 24, 253 et 347/1 628, les anciens PID, l’état antérieur de `stop.request` et les anciennes commandes de reprise ne décrivent plus l’état courant. La campagne est à **368/1 628**, avec 1 260 points restants; le run le plus récent est `full_inspection_20261122_170123_37177`. Ne pas appliquer les anciennes étapes de reprise avant cette mise à jour. Les résultats historiques restent conservés comme preuves.

## État de la pause

- **AppDrone** : `/home/amine/Project/AppDrone`, branche `test`. Modifications locales conservées.
- **Simulateur** : `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main` (`origin/main`). Modifications locales conservées.
- Aucune branche n’a été changée. Les bases, captures, traces Playwright, journaux, bags, checkpoints et dossiers de missions sont conservés.
- Aucun vol, enregistreur, processus Playwright ou processus de lancement n’est actif.
- L’exécuteur WSL a été arrêté proprement avec Ctrl+C pour empêcher de nouveaux lancements pendant la pause. Sa base persistante reste à `Autonomous-Drone-Inspection/rosbags/app_missions/executor.sqlite3`.
- Le conteneur `uas_sim` est encore `Up`, mais il ne contient plus Gazebo serveur, PX4, le contrôleur de vol ni `ros2 bag record`. Seuls le démon ROS 2 et des commandes de lecture ponctuelle des statistiques Gazebo restent visibles. Il n’y a pas de simulation en cours.

## Vols réellement lancés

Il y a eu **trois runs simulés**, et non deux. Les trois dossiers et leurs preuves sont préservés.

| Mission AppDrone | Run | Résultat d’inspection | Atterrissage et captures |
|---|---|---|---|
| `b36b9deb-46b5-4eb2-a238-763f1d95d86a` | `Autonomous-Drone-Inspection/rosbags/full_inspection_20261112_211335_17054/` | 2/2 points, `succeeded`, export réussi | `landed_on_H`, erreur horizontale **0,0268 m**. Trois JPEG archivés, deux captures valides pour YOLO : `inspection_frames/initial_0000_1.jpg`, `initial_0000_2.jpg`, `initial_0001_1.jpg`. `navigation.log` lignes 860–862 confirme la fin et la pose au H. |
| `3c07406b-0ddf-45d9-b4fe-bd741fb5e300` | `Autonomous-Drone-Inspection/rosbags/full_inspection_20261112_212345_23151/` | 2/2 points et 2 captures valides; statut final `navigation_failed` à cause de `frame_sync_invalid: physical:no_acquisition_interpolation_bracket`; export réussi | `landed_on_H`, erreur horizontale **0,0766 m**. JPEG : `inspection_frames/initial_0000_1.jpg` et `initial_0001_1.jpg`. Le premier défaut est à `navigation.log:760`; le repli est confirmé à la ligne 792. |
| `c0eb3555-a623-4da7-9bd8-927265face14` | `Autonomous-Drone-Inspection/rosbags/full_inspection_20261112_213227_28304/` | Arrêt coopératif pendant le décollage, 0/2 points, 0 capture; `navigation_failed`, export réussi | Le contrôleur a reçu la demande à `navigation.log:200` et a annoncé `operator_requested_return_to_H` à la ligne 201. Il a ensuite rejeté le point de maintien : `Planning hold point is no longer safe` (ligne 207), puis est passé de `RETURN_HOME` à `EMERGENCY` (ligne 209) et a utilisé `AUTO.LAND`. `AUTO_LAND_CONFIRMED` et `LANDING_RESULT` aux lignes 213 et 228 attestent un atterrissage sur le H à moins de **0,0001 m** horizontalement. C’est un atterrissage de repli près du H, pas un trajet de retour réussi. Aucun JPEG. |

Les trois manifests `app_mission.json`, `run_status.json`, `anomalies/mission_summary.json`, bags et checkpoints de mission sont dans leurs dossiers respectifs. Le checkpoint de campagne complète n’a pas été utilisé par ces missions ciblées.

Un run supplémentaire n’a pas constitué un vol : mission `3d5f32af-6732-44d6-bbbf-6533a1178132`, dossier `Autonomous-Drone-Inspection/rosbags/full_inspection_20261112_210315_14416/`. Son prévol initial a dépassé les délais de recherche de routes avant armement; il a été conservé, sans capture d’inspection. Cette mission historique est réconciliée en `failed` dans SQLite.

## Tests navigateur

- `frontend/e2e/saada-landing-result.spec.ts` a réussi : **1 passed (2.1s)**. Il ouvre dans le navigateur le dossier de la mission `c0eb3555…`, vérifie « Inspection interrompue », le repli confirmé au H, la distance affichée et le motif dans les détails. Capture : `AppDrone/docs/validation/saada_browser_20261112/05-arret-retour-h.png`.
- Les captures navigateur existantes sont conservées dans `AppDrone/docs/validation/saada_browser_20261112/` : `01-preparation.png`, `02-suivi-vol.png`, `03-galerie-photo.png`, `04-suivi-avant-arret.png`, `05-arret-retour-h.png`.
- Le dernier `frontend/e2e/saada-stop-flight.spec.ts` a échoué **pendant la préparation**, après le clic sur « Calculer le plan », à l’assertion de `saada-stop-flight.spec.ts:45` : le texte `Essai court : 2 point(s)` n’est jamais apparu. L’appel `POST /api/saada/missions/plan` a reçu **HTTP 422** avec le détail exact `no safe inspection route and return-to-H route for this selection`. Le test n’a pas appelé `/start`; aucune nouvelle ligne de mission ni aucun nouveau `app_mission.json`/run n’a été créé. Un aperçu signé direct du même appartement effectué ensuite a répondu HTTP 200 avec 2 points et 2 transits; il n’a pas lancé de vol. Cette différence reste à diagnostiquer.
- Preuves du dernier échec :
  - Trace : `AppDrone/frontend/test-results/saada-stop-flight-Saada-ou-08865-second-vol-avec-retour-au-H/trace.zip`
  - Contexte : `AppDrone/frontend/test-results/saada-stop-flight-Saada-ou-08865-second-vol-avec-retour-au-H/error-context.md`
  - Capture d’échec : `AppDrone/frontend/test-results/saada-stop-flight-Saada-ou-08865-second-vol-avec-retour-au-H/test-failed-1.png`

## Processus et conteneurs

- **Exécuteur WSL** : arrêté proprement; port 8765 libre. État SQLite persistant conservé.
- **Playwright/Chromium** : aucun processus actif. Le dernier test est terminé en échec de planification.
- **`uas_sim`** : conteneur toujours démarré mais inactif côté vol; aucune instance `gz sim`, PX4, `navigation_launch`, `path_follower`, bag recorder ou analyse/export en cours.
- **Stack isolée de test AppDrone** : `residia-e2e-web-1` sur `127.0.0.1:8081`, `residia-e2e-api-1` sur `127.0.0.1:8001`, `residia-e2e-db-1`; tous sains et laissés en place avec leurs volumes.
- **Stack AppDrone principale** : `residia-web-1` sur `127.0.0.1:8080`, `residia-api-1` sur `127.0.0.1:8000`, `residia-db-1`; tous sains et laissés en place avec leurs volumes.
- Les conteneurs Hadoop `namenode`, `datanode`, `nodemanager` et `resourcemanager` tournent indépendamment; ils n’appartiennent pas aux essais Saada.
- La base persistante de l’exécuteur indique les trois missions lancées en `finished` après réconciliation; la mission initiale qui avait échoué au prévol est `failed`. La dernière erreur 422 est antérieure à la création d’une mission.

## Première étape à la reprise

Reproduire et tracer le 422 du calcul de plan pour `SAADA-PREVIEW-42-B01-E00-A02`, en conservant le prévol et les limites de sécurité. L’aperçu direct ayant ensuite réussi, comparer les détails renvoyés par l’API et l’exécuteur entre les deux requêtes. Ne lancer aucun vol avant d’avoir expliqué cette différence. Ensuite seulement, reprendre le test d’arrêt coopératif.

## Commandes de reprise

Démarrer AppDrone avec ses données et volumes existants :

```bash
cd /home/amine/Project/AppDrone
docker compose up -d --build
```

Démarrer l’exécuteur en mode normal, sans limite de points :

```bash
cd /home/amine/Project/Autonomous-Drone-Inspection
python3 scripts/appdrone_executor.py \
  --root /home/amine/Project/Autonomous-Drone-Inspection \
  --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret
```

Les essais navigateur isolés utilisent `http://localhost:8081` et les conteneurs `residia-e2e-*`. Le test réussi sans nouveau vol peut être rejoué avec :

```bash
cd /home/amine/Project/AppDrone/frontend
E2E_HEADFUL=1 E2E_BASE_URL=http://localhost:8081 \
  npx playwright test e2e/saada-landing-result.spec.ts --reporter=line
```

La validation `saada-stop-flight.spec.ts` crée une vraie mission; ne la lancer qu’après avoir examiné l’erreur 422 et confirmé qu’aucune mission n’est active.

## Mise à jour de reprise / pause — 17 novembre 2026, 18:55 UTC

### Périmètre demandé

Reprise de la mission B13 `451c830f-8ec5-4102-868f-0fdc50ad7fc7`, run historique `full_inspection_20261117_175650_58759`, à la suite d’une perte de session WSL/Docker. L’ancien run ne fournit pas de preuve terminale d’atterrissage. Le checkpoint existant est conservé.

### État vérifié avant pause

- AppDrone : `/home/amine/Project/AppDrone`, branche `test`; simulateur : `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main`. Aucun changement de branche, reset ou nettoyage n’a été effectué.
- La base SQLite de l’exécuteur ne contient qu’une mission bloquante : B13 en `recovery_required`, PID enregistré `58568`. L’exécuteur est actuellement un processus lancé manuellement, PID hôte `6277`, chemin `/home/amine/Project/Autonomous-Drone-Inspection/scripts/appdrone_executor.py`; le service systemd `appdrone-executor.service` est inactif. Le processus PID 6277 charge l’ancienne version en mémoire, pas les modifications partielles décrites ci-dessous.
- La vérification Docker avec accès privilégié a montré `uas_sim` actif mais contenant uniquement `docker-init` et `bash`; aucun `gz sim`, PX4, contrôleur, enregistreur ou lanceur de vol n’était présent. Aucun processus de vol correspondant n’a été trouvé sur l’hôte. La session tmux `uas_obstacle` était absente. Ces mesures ne remplacent pas la vérification fraîche exigée au moment de reprendre.
- Stack AppDrone constatée active : `residia-web-1`, `residia-api-1`, `residia-db-1`; stack E2E également active : `residia-e2e-web-1`, `residia-e2e-api-1`, `residia-e2e-db-1`. Aucun Playwright n’a été lancé dans cette reprise.
- Run historique : `Autonomous-Drone-Inspection/rosbags/full_inspection_20261117_175650_58759/`. `run_status.json` et `landing.log` sont absents; ne pas créer d’attestation d’atterrissage. `live.json` contient des données périmées (`armed=true`, `OFFBOARD`, `return_result=null`) et n’a pas été modifié.
- Checkpoint : `Autonomous-Drone-Inspection/rosbags/app_missions/451c830f-8ec5-4102-868f-0fdc50ad7fc7/checkpoint.json`; il déclare 17/96 points, 17 observations, 0 preuve non vérifiée, donc 79 points restant à traiter selon son état actuel. Les 17 images et leur provenance restent dans le run original. La copie de sauvegarde préexistante est `checkpoint.pre_reconcile_20261117_182046.json`.

### Modifications partielles non encore intégrées ni validées

- Simulateur : `scripts/appdrone_executor.py` a reçu un état verrouillant `interrupted_sitl`, des contrôles d’absence du processus hôte/Docker/tmux, de mission concurrente, du verrou de campagne et de validation des 17 preuves, ainsi que des routes signées pour vérifier, confirmer la perte SITL et reprendre explicitement. La décision est prévue dans `recovery_decision.json`; le `run_status.json` ajouté lors de confirmation doit porter `landing_result.status=unconfirmed` et un état d’export non terminal. Le code doit être relu et testé avant chargement. Aucun endpoint de confirmation/reprise n’a été appelé et aucun fichier du run/checkpoint/live n’a été écrit par cette procédure.
- AppDrone : `backend/app/simulator.py` a reçu les routes administrateur de vérification, confirmation et reprise. `frontend/src/pages/InspectionsPage.tsx` a reçu les actions explicites et leur affichage, sans build ni test TypeScript. Les changements préexistants dans ces fichiers restent mêlés aux modifications locales de longue durée.
- Pas de nouveau fichier de test ajouté. `python3 -m py_compile scripts/appdrone_executor.py` avait réussi avant les dernières modifications d’endpoints; la version finale n’a pas encore été compilée ni testée. Aucun backend/frontend build, test unitaire, test Playwright ou vol n’a été lancé dans cette reprise.

### Première action à la reprise

1. Relire `scripts/appdrone_executor.py`, en particulier `sitl_loss_checks`, `record_sitl_loss_interruption` et les trois endpoints; compiler le fichier et corriger les incohérences avant tout redémarrage. Vérifier les montages/builds API et web et ajouter des tests ciblés.
2. Refaire juste avant décision le relevé des processus hôte, des sessions tmux, des processus dans tous les conteneurs SITL, des missions SQLite et du verrou de campagne. En cas de donnée inconnue ou de concurrence, garder `recovery_required`.
3. Charger le code corrigé dans l’exécuteur et l’API/web; ouvrir `/app/inspections` dans le navigateur admin. L’administrateur doit d’abord confirmer « perte de session SITL »; cette action doit uniquement marquer l’ancien run interrompu et préserver `live.json`, les captures et le checkpoint. Contrôler ensuite l’état `17/96` et l’atterrissage `non confirmé`.
4. Seulement après cela, cliquer explicitement « Reprendre l’inspection (17/96) ». Vérifier le nouveau run, le prévol et le premier waypoint encore sans capture avant d’autoriser le suivi de B13. Aucun nouveau départ ne doit avoir lieu automatiquement après la confirmation de perte.
5. Suivre B13 sortie par sortie jusqu’au résultat complet, avec preuve de retour/atterrissage au H à chaque sortie. La résidence entière ne doit pas être lancée tant que les 96 points et la couverture de toutes les façades inspectables de B13 ne sont pas démontrés.

## Mise à jour de pause — 18 novembre 2026, 22:05 UTC

Cette mise à jour remplace les compteurs précédents pour la mission B13. Les sections historiques ci-dessus sont conservées comme traces des états observés à leurs dates respectives.

### 1. Travail réalisé

- Le démarrage de la navigation a été corrigé dans le simulateur. `scripts/run_full_inspection.sh` invoque maintenant `scripts/navigation/launch_navigation.sh` comme fichier monté dans `uas_sim`, au lieu d’imbriquer un script shell dont les apostrophes empêchaient `ros2 launch` de démarrer. Les sorties du contrôleur sont conservées dans `navigation.log` et `navigation_launch_transport.log`.
- `scripts/analysis/write_run_status.py` distingue un échec de démarrage avant création du contrôleur d’un échec de vol. Un journal d’amorçage seul ne suffit plus à classer le run comme un vol commencé.
- Le test navigateur B13 accepte désormais le motif réel d’un échec de démarrage, au lieu d’exiger une ancienne chaîne d’erreur fixe.
- La reprise de B13 a fini le dernier point non photographié. Le checkpoint compte maintenant **96/96 clés photo terminées**, sans preuve non vérifiée. Le bâtiment B13 est couvert sur les quatre façades et les trois étages du plan.

Fichiers touchés lors de cette reprise :

- Simulateur : `scripts/run_full_inspection.sh`, `scripts/navigation/launch_navigation.sh` (nouveau), `scripts/analysis/write_run_status.py`, `tests/navigation/test_saada_runtime.py`.
- AppDrone : `frontend/e2e/saada-b13-resume-safe-landing.spec.ts`.
- L’image du frontend principal a été reconstruite depuis les sources locales et le conteneur principal a été recréé. Aucun autre fichier de résultat n’a été nettoyé.

### 2. Vérifications et vols

Vérifications de code déjà exécutées pour la correction du lancement : `bash -n scripts/run_full_inspection.sh scripts/navigation/launch_navigation.sh`, `python3 -m py_compile scripts/analysis/write_run_status.py`, et `python3 -m unittest discover -s tests/navigation -p test_saada_runtime.py` (**5 tests réussis**). La compilation de production du frontend a aussi réussi (`tsc -b && vite build`). Ces vérifications ne remplacent pas le vol ci-dessous.

Le test Playwright a utilisé l’interface AppDrone principale (`http://localhost:8080`) et a repris la mission existante. La dernière sortie réellement volée est :

| Mission | Run | Capture valide | Couverture ajoutée | Retour au H |
|---|---|---|---|---|
| `451c830f-8ec5-4102-868f-0fdc50ad7fc7` | `Autonomous-Drone-Inspection/rosbags/full_inspection_20261118_215434_102638/` | `inspection_frames/initial_0000_1.jpg` et son sidecar JSON; waypoint `WP_0032`, façade `FAC3`, étage `E02`, échantillon `0.94444444` | Dernière clé B13 manquante; le checkpoint est passé de 95/96 à 96/96. | `landed_on_H`, désarmement confirmé, erreur horizontale **0,0294741 m** (limite 0,5 m). `run_status.json` : inspection 1/1, retour `returned`, code de sortie 0. Export vidéo `succeeded`. |

Le journal établit les étapes du vol : `navigation.log:172` capture, `:187` fin du passage initial (1/1), `:199` retour au H, `:317` atterrissage et désarmement, `:319` mission terminée, `:321` résultat `landed_on_H`. `landing.log` confirme le désarmement à l’arrêt. `lifecycle.jsonl` enregistre `exit_trap_finished` avec `status=0; export=succeeded`. Le fichier `stages.jsonl` atteint `video_exported`.

Couverture B13 enregistrée dans le checkpoint, par façade (somme des trois étages) : **FAC1 27/27, FAC2 21/21, FAC3 27/27, FAC4 21/21**, soit **96/96**. Détail par étage : FAC1 et FAC3 ont 9 points par étage; FAC2 et FAC4 en ont 7 par étage. Il s’agit de couverture selon le plan généré et les preuves photo du checkpoint, pas d’une validation indépendante de chaque surface réelle.

Le test navigateur **n’est pas vert**. Après le vol et l’export, il a échoué à `frontend/e2e/saada-b13-resume-safe-landing.spec.ts:170` : `expect(final.observations).toHaveLength(96)` attendait 96 éléments et en a reçu **102**. Le checkpoint a pourtant 96 clés complétées, 96 clés planifiées et 0 clé non vérifiée; les observations sont des enregistrements, pas nécessairement une liste à cardinalité égale aux clés (réessais/observations multiples à examiner). Preuves Playwright conservées :

- `frontend/test-results/saada-b13-resume-safe-land-0e4a6-é-et-terminer-la-couverture/error-context.md`
- `frontend/test-results/saada-b13-resume-safe-land-0e4a6-é-et-terminer-la-couverture/trace.zip`
- `frontend/test-results/saada-b13-resume-safe-land-0e4a6-é-et-terminer-la-couverture/test-failed-1.png`
- Capture de sortie au H : `docs/validation/saada_b13_sitl_recovery_20261118/screenshots/06-b13-sortie-h-full_inspection_20261118_215434_102638.png`.

Les essais de démarrage précédents `full_inspection_20261118_202900_63644`, `205345_74387`, `210311_79588`, `213805_87643`, `214332_92469` et `215010_97936` n’ont pas décollé et n’ont produit aucune capture d’inspection. Leurs erreurs ont conduit au diagnostic de quoting ci-dessus; ils ne constituent pas des vols. Les anciens vols, leurs captures et leurs résultats restent détaillés dans les mises à jour historiques et leurs dossiers.

### 3. Point d’arrêt exact et état des verrous

- Mission B13 `451c830f-8ec5-4102-868f-0fdc50ad7fc7` : état SQLite de l’exécuteur **`finished`**; dernière sortie terminée et exportée. Le snapshot persistant contient encore un état de vol antérieur `running`, mais la ligne courante de la table `missions`, le `run_status.json`, `lifecycle.jsonl` et l’absence de processus concordent sur la fin. À la reprise, ne pas se fier au snapshot ancien seul.
- Checkpoint : `rosbags/app_missions/451c830f-8ec5-4102-868f-0fdc50ad7fc7/checkpoint.json`, **96/96**, zéro clé non vérifiée. Le run perdu du 17 novembre conserve toujours son atterrissage `unconfirmed`; aucune preuve d’atterrissage n’a été ajoutée à ce run.
- Le test navigateur a échoué uniquement à l’assertion finale `observations == 96`, après la capture, le retour au H et l’export réussis. La campagne entière n’a pas été lancée.
- Aucun exécuteur WSL, processus Playwright, lanceur de vol, PX4, Gazebo serveur, contrôleur ou enregistreur n’apparaît dans les processus hôte ou dans `docker exec uas_sim ps`. `uas_sim` reste démarré avec son shell et le démon ROS 2 seulement; pas de vol actif. Aucun processus correspondant n’écoute sur le port 8765. La tentative `tmux ls` n’a pas pu lire le socket tmux à cause des permissions (`Operation not permitted`); les processus hôte et conteneur ont été contrôlés indépendamment.
- Les fichiers vides `campaign.lock` et `checkpoint.progress.lock` existent dans le dossier de mission; aucun verrou noyau actif n’apparaît dans `/proc/locks`. Ne pas les supprimer : leur présence n’indique pas à elle seule un verrou détenu.

### 4. Prochaines étapes, dans l’ordre

1. **Première vérification à la reprise :** relire cette note, puis comparer en lecture seule `checkpoint.json`, `run_status.json`, `lifecycle.jsonl` et la ligne SQLite de la mission. Résultat attendu : 96/96, run final exporté, mission terminée, aucun processus actif.
2. Examiner les 102 observations et leurs clés/provenances pour comprendre les six entrées au-delà des 96 clés; corriger l’assertion ou le calcul seulement après avoir établi le contrat attendu. Résultat attendu : test navigateur vert sans altérer le checkpoint ni les preuves.
3. Vérifier dans l’interface les résultats importés et la galerie de la mission B13. Résultat attendu : la capture finale est reliée à son run et au waypoint, et les 96/96 sont affichés comme progression cumulée.
4. Avant toute nouvelle campagne, confirmer explicitement son périmètre et créer/utiliser le checkpoint neuf séparé demandé dans la tâche antérieure. Puis seulement lancer « Toute la résidence » depuis AppDrone et suivre chaque retour, reprise, façade et preuve photo. Résultat attendu : couverture documentée par bâtiment/façade; ne déclarer la campagne achevée qu’après les preuves de toutes les façades inspectables.

Aucune nouvelle mission, aucun nouveau test ni build ne doit être lancé pendant cette pause.

### 5. Environnement laissé en pause

- AppDrone : `/home/amine/Project/AppDrone`, branche `test`, modifications locales préservées.
- Simulateur : `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main`, modifications locales préservées. Le conteneur `uas_sim` monte le code du dépôt depuis l’hôte, notamment les scripts sous `/home/uas/scripts`, le code sous `/home/uas/inspection`, les rosbags sous `/home/uas/rosbags` et les mondes sous `/home/uas/gz_worlds`.
- AppDrone principal laissé actif et sain : `residia-web-1` sur `127.0.0.1:8080`, `residia-api-1` sur `127.0.0.1:8000`, `residia-db-1` (5432 interne).
- Stack E2E laissée active : `residia-e2e-web-1` sur `127.0.0.1:8081`, `residia-e2e-api-1` sur `127.0.0.1:8001`, `residia-e2e-db-1` (5432 interne). Sa base E2E n’est pas la source de la mission B13; utiliser l’application principale pour cette mission.
- `uas_sim` est inactif côté vol mais reste démarré. Les conteneurs Hadoop (`namenode`, `datanode`, `nodemanager`, `resourcemanager`) sont indépendants et restent actifs.
- L’exécuteur WSL est arrêté; le redémarrer uniquement à la reprise :

```bash
cd /home/amine/Project/Autonomous-Drone-Inspection
python3 scripts/appdrone_executor.py \
  --root /home/amine/Project/Autonomous-Drone-Inspection \
  --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret
```

Pour démarrer les services AppDrone existants à la reprise, si nécessaire :

```bash
cd /home/amine/Project/AppDrone
docker compose up -d
```

Ne pas reconstruire ou relancer le test Playwright avant d’avoir compris l’écart 96/102. Aucun secret n’est consigné ici.
## Mise à jour de pause — 19 novembre 2026, campagne résidence entière

### État au moment de la pause

- Dépôts inchangés de branche : AppDrone `/home/amine/Project/AppDrone` (`test`) et simulateur `/home/amine/Project/Autonomous-Drone-Inspection` (`main`). Modifications locales et preuves préexistantes conservées.
- La vérification finale a trouvé l’exécuteur WSL PID 371 actif, même si un premier relevé l’avait manqué. Au moment de lui envoyer SIGINT, le processus avait déjà disparu; le port 8765 est désormais libre. Aucun processus Playwright, `saada_sorties`, `run_full_inspection`, `path_follower`, Gazebo ou PX4 n’est actif.
- `uas_sim` est encore démarré, mais son `ps` ne montrait que `docker-init`, le shell et le démon ROS 2. Il n’y a pas de vol à faire revenir au H.
- La stack AppDrone principale reste disponible : `residia-web-1` (8080), `residia-api-1` (8000), `residia-db-1`. `residia-e2e-web-1` redémarre; `residia-e2e-db-1` est actif. Les conteneurs Hadoop sont indépendants. Aucun rebuild ni arrêt de conteneur n’a été effectué pour cette pause.

### B13 et correction du test des observations

- Mission B13 `451c830f-8ec5-4102-868f-0fdc50ad7fc7` : checkpoint conservé à 96/96 points photo distincts, couverture planifiée FAC1 27/27, FAC2 21/21, FAC3 27/27, FAC4 21/21. Les 102 observations sont 102 captures uniques vérifiées par SHA-256, associées à 102 identifiants de requête uniques. Six clés de couverture possèdent chacune une seconde capture légitime; il ne s’agit pas de doublons d’import.
- La page compte les points de couverture distincts, et le test accepte plusieurs captures légitimes d’un même point. Le test navigateur `saada-b13-resume-safe-landing.spec.ts` a réussi (1 passé), vérifiant 96/96 et l’ouverture d’une photo de la galerie. Captures conservées sous `docs/validation/saada_b13_sitl_recovery_20261118/screenshots/98-b13-couverture-complete-96-sur-96.png` et `99-b13-galerie-ouverte.png`.
- Dernier run B13 : `Autonomous-Drone-Inspection/rosbags/full_inspection_20261118_215434_102638/`; atterrissage confirmé au H à 0,0295 m, export réussi.

### Campagne « Toute la résidence » — arrêt précis

- La mission `c880868e-7eb0-4d77-8a2b-c7fb931100ed` a été préparée et lancée depuis `/app/inspections` avec le périmètre « Toute la résidence », sans limite de points ou de sorties. Le plan contient 1 628 points photo, 16 bâtiments, 77 segments de transit et aucune cible indisponible. Son checkpoint dédié est `Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json` : 0/1 628 captures validées, une sortie enregistrée, motif `navigation_failure: frame_sync_invalid: estimator_reset_during_armed_epoch:single_counter,position_continuity,velocity_continuity`.
- Run unique : `Autonomous-Drone-Inspection/rosbags/full_inspection_20261119_132140_5173/`. La navigation a échoué avant la première photo (0/24 de la première sortie). Le run a exporté ses résultats et confirme `return_result=returned`, `landing_result=landed_on_H`, désarmement et erreur horizontale de 0,1167 m. Il n’a donc pas ajouté de couverture au checkpoint.
- Le test navigateur de campagne est en échec et ses preuves restent sous `frontend/test-results/saada-residence-full-campa-17edf--neuf-et-reprises-vérifiées/` (trace, contexte d’erreur, capture). La capture du plan est sous `docs/validation/saada_full_campaign_20261119/01-plan-residence-entiere.png`.

### Diagnostic disponible et incertitudes

- Dans le run, `px4_gz.log` contient `EKF2_GPS_CHECK: 245 -> 0`, `EKF2_MAG_CHECK: 1 -> 0`, `EKF2_REQ_NSATS: 6 -> 0` (lignes 72–74), puis `Preflight Fail: No valid data from Compass 0`, `Failsafe: blind land` et `Failsafe activated` (lignes 113, 116, 118). `mavros_tmux.log:153` indique `GP: No GPS fix`. L’état PX4 enregistré passe armé à 54 s simulées, OFFBOARD à 55 s, ALTCTL à 59 s, puis désarmé au sol à 62 s (`analysis/state.csv`).
- `navigation.log:121–124` rapporte un saut de compteur MAVLink ODOMETRY de 11 à 13 sur 0,064 s, une discontinuité positionnelle de 0,0533 m (limite 0,025 m) et une variation de vitesse de 0,1834 m/s (limite 0,1 m/s); la détection déclenche l’invalidation et le repli. Cette observation est cohérente avec une discontinuité mesurée, mais le compteur et les corrections PX4 de l’ULog n’ont pas encore été extraits. Le fichier source est `rosbags/full_inspection_20261119_132140_5173/px4/13_22_23.ulg`; son SHA-256 est dans `px4_archive.log`.
- Les logs ne suffisent pas encore à identifier la cause racine entre entrée magnétomètre/GPS manquante, configuration bridge/modèle, paramètres effectivement chargés et reset de l’estimateur. Ne pas désactiver les garde-fous, assouplir les seuils de reset ni reprendre la campagne avant cette vérification.

### Première étape à la reprise

1. Vérifier à nouveau les processus et l’état du verrou de mission; garder le checkpoint dédié et l’unique ID de mission ci-dessus.
2. Décoder l’ULog avec une version de `pyulog` compatible et comparer les compteurs/corrections `vehicle_local_position` (position, vitesse et cap), les messages d’état de l’EKF et les timestamps autour de 54–60 s simulées avec `navigation.log`, `px4_gz.log`, `mavros_tmux.log`, `analysis/gps.csv` et `analysis/state.csv`.
3. Tracer l’entrée GPS/magnétomètre depuis le modèle Gazebo jusqu’aux données réellement consommées par PX4; corriger la source démontrée sans neutraliser les contrôles PX4 ou le détecteur de reset.
4. Refaire d’abord une validation courte contrôlée, puis reprendre explicitement cette mission et son checkpoint dédié depuis l’interface. La campagne entière n’est pas validée; ne déclarer la couverture que depuis les captures validées et le rapport par bâtiment/façade.

### Commandes et contexte

- AppDrone : `cd /home/amine/Project/AppDrone && docker compose up -d`.
- Exécuteur WSL (après vérification de l’absence de processus et de vol actif) : `cd /home/amine/Project/Autonomous-Drone-Inspection && python3 scripts/appdrone_executor.py --root /home/amine/Project/Autonomous-Drone-Inspection --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret`.
- Aucune simulation n’est à reprendre au milieu d’un vol. Utiliser `/app/inspections` et l’action de reprise sûre proposée pour la mission existante; ne pas créer de nouvelle mission ni réutiliser le checkpoint de campagne globale.

## Mise à jour de pause — 19 novembre 2026, reprise de la campagne interrompue

### Ce qui a été fait

- La reprise « après retour confirmé au H » était refusée à tort par `scripts/appdrone_executor.py:562–563` : la vérification commune exigeait une décision de perte SITL, alors que cette sortie avait un atterrissage au H confirmé. Le garde-fou est désormais limité à sa procédure de récupération SITL dédiée; la reprise sûre continue d’exiger les preuves de retour, de désarmement, d’export, l’intégrité du checkpoint, le verrou et l’absence d’autre mission.
- Fichiers modifiés dans le simulateur : `scripts/appdrone_executor.py` et nouveau test `tests/analysis/test_executor_safe_resume.py`. Le test ciblé passe; `py_compile` et `git diff --check` passent.
- L’exécuteur a été redémarré avant la reprise. Depuis le navigateur, le premier clic a exposé l’erreur HTTP 409 ci-dessus; après correction, le bouton de reprise a renvoyé HTTP 200 et a réutilisé l’ID de mission existant.

### Vol et preuves réellement obtenues

- Mission : `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, périmètre « Toute la résidence », plan complet de 1 628 points, checkpoint dédié conservé à `Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json`.
- Run repris depuis l’interface : `full_inspection_20261119_135114_13067/`.
- L’inspection du run a atteint 24/24 points photo. Les 24 JPEG et leurs sidecars sont conservés; les 24 observations du checkpoint passent la vérification SHA-256 et le marqueur `accepted=true`. Répartition dans le checkpoint : B13/FAC4 21 points, B13/FAC1 3 points. Progression cumulée : **24/1 628**. Aucune couverture totale ou de bâtiment n’est déclarée.
- Le contrôleur a demandé `RETURN_HOME` après `all_inspection_waypoints_and_revisits_completed`. La dernière télémétrie persistée, à `live.json` (13:56:45, horloge hôte), donne `position_world=[49.4860,-37.2948,4.4985]`, `armed=true`, `mode=OFFBOARD`, phase `RETURN_HOME`. C’est environ **8,08 m horizontalement du H**, à **4,50 m d’altitude**. Il n’existe pas de preuve terminale d’atterrissage ou de désarmement pour ce run.
- Le contrôle de la chaîne GPS, caméra et horloges est archivé dans `rosbags/full_inspection_20261119_135114_13067/gps_chain/`. Jusqu’à l’arrêt de l’horloge à 269,912 s simulées : NavSat natif Gazebo 7 848 messages (dernier timestamp 269,908 s); `/clock` ROS 65 167; `/uas1/global_position/global` 13 034 (tous `status=0`); GPS raw ROS 2 086 (`status=0`); magnétomètre ROS 3 682. Les derniers messages de ces flux sont reçus vers 13:56:45. Aucun défaut GPS n’est reproduit dans cette fenêtre. Le PX4 ULog n’a pas été archivé, donc la continuité de `sensor_gps` côté PX4 n’est pas prouvée pour ce run.
- Le run est à l’adresse `Autonomous-Drone-Inspection/rosbags/full_inspection_20261119_135114_13067/`. `run_status.json` indique `mission=runtime_failed`, 24/24 points photo, `return_result.status=pending`, `export=recorder_close_failed`. `landing.log` contient `Cannot connect to the Docker daemon at unix:///var/run/docker.sock`.
- Capture de l’écran après demande de reprise : `docs/validation/saada_full_campaign_20261119/04-reprise-demandee.png`. Elle prouve l’acceptation UI, pas un retour au H.

### Point exact de pause et état courant

- Pendant la phase de retour, Docker n’a plus répondu. Le lanceur a écrit `landing_requested`, puis `landing_unconfirmed`; il n’a pas enregistré de retour au H ni de désarmement. Le nettoyage a échoué avec `recorder_close_failed`; le rosbag `bag/bag_0.db3` (environ 5,5 Go) et les journaux sont préservés, mais l’export/fermeture n’est pas confirmé.
- `uas_sim` est arrêté (`Exited (127)`). La dernière inspection Docker indiquait, lors de sa tentative d’initialisation, l’erreur exacte : `failed to create task ... error mounting .../.Xauthority ... not a directory: Are you trying to mount a directory onto a file (or vice-versa)?`. Le fichier local `rosbags/full_inspection_20261119_135114_13067/Xauthority` est un fichier ordinaire vide. Cette erreur explique le redémarrage échoué; elle n’établit pas seule la cause initiale de l’arrêt du processus de simulation.
- Mission `c880868e-7eb0-4d77-8a2b-c7fb931100ed` : état de l’exécuteur **`recovery_required`**. Ne pas supprimer le verrou, ne pas fabriquer une preuve de retour et ne pas relancer la mission avant la récupération explicite. Les 24 preuves validées restent conservées.
- Aucun processus de vol, lanceur, contrôleur, recorder, Playwright ou Chromium ne tourne. L’exécuteur WSL est actif, PID 257, port 8765. AppDrone principal : `residia-web-1` sain sur 8080, `residia-api-1` sain sur 8000, `residia-db-1` sain. `residia-e2e-web-1` est en redémarrage; `residia-e2e-api-1` est arrêté (127), `residia-e2e-db-1` est sain. Les conteneurs Hadoop restent actifs. Aucune commande de démarrage ou de nettoyage n’a été exécutée après le constat d’arrêt.

### Reprise : première vérification et prochaines étapes

1. Première commande : `docker inspect uas_sim --format '{{.State.Status}} {{.State.ExitCode}} {{.State.Error}}'`, puis vérifier `ps` dans l’hôte et `docker ps -a`. Résultat attendu : instance SIM absente ou arrêtée et aucun lanceur/contrôleur actif; sinon, conserver `recovery_required`.
2. Vérifier et réparer le montage `.Xauthority` en comparant le fichier source du run, `gui.compose.yml` et la configuration Docker effective. Ne pas supprimer/recréer le run ni ses preuves. Vérifier que l’erreur de montage est levée sans démarrer de mission.
3. Revoir les dernières données persistées et enregistrer la perte de session SITL par le parcours administrateur prévu, avec `landing_confirmed=false` et `disarm_confirmed=false`. Ne pas classer cette sortie comme atterrissage réussi.
4. Reprendre explicitement la même mission depuis `/app/inspections`, sous le même ID et le checkpoint dédié de 24/1 628, avec prévol normal; n’autoriser le décollage qu’après action UI explicite. La prochaine sortie doit reprendre au premier point sans preuve et produire un atterrissage vérifié avant la suivante.
5. Après une sortie sûre, contrôler le PX4 ULog, les horodatages et `sensor_gps` de ce run; puis poursuivre la campagne en contrôlant chaque retour, chaque export et le checkpoint. La résidence complète n’est pas validée.

### Environnement à reprendre

- AppDrone : `/home/amine/Project/AppDrone`, branche `test`, modifications locales préservées.
- Simulateur : `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main`, modifications locales préservées.
- Services principaux déjà actifs : `cd /home/amine/Project/AppDrone && docker compose up -d` (commande disponible, non exécutée pendant la pause). Exécuteur : service utilisateur `appdrone-executor.service`, port 8765; vérifier son PID et son état avant toute action. Secret conservé dans le fichier local, non consigné ici.
- Ne pas lancer `uas_sim` avant d’avoir réparé et vérifié le montage; ne pas relancer la campagne complète avant d’avoir traité le verrou de récupération et confirmé le prévol.

## Mise à jour de pause — 19 novembre 2026, campagne globale après reprise

Cette section remplace l’état opérationnel précédent ci-dessus. Les anciens runs et leurs preuves restent inchangés.

### État de la mission et des sorties

- Mission unique : `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, périmètre « Toute la résidence », checkpoint dédié `Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json`.
- La campagne a repris sous le même ID après vérification du retour au H de la première sortie. Trois sorties successives ont réussi l’inspection prévue de leur lot et ont confirmé atterrissage/désarmement au H :

| Run | Captures valides | Motif de retour | Batterie dans les preuves | Erreur au H |
|---|---:|---|---|---:|
| `full_inspection_20261119_144011_13923` | 24 | Tous les points du lot terminés | Audit de batterie à reprendre si besoin | 0,0178 m |
| `full_inspection_20261119_150536_29463` | 21 | `all_inspection_waypoints_and_revisits_completed` | Minimum observé 55 %; le résumé à 100 % est post-recharge | 0,0281 m |
| `full_inspection_20261119_151439_40767` | 24 | `all_inspection_waypoints_and_revisits_completed`; journal `navigation.log:800` indique 66 % au déclenchement | 66 % au retour demandé; aucun déclenchement du seuil nominal de 15 % | 0,0576 m |

- Les trois runs ont produit 69 nouvelles captures valides. Avec les 24 preuves antérieures du checkpoint, le total persistant avant la sortie suivante était de 93/1 628.
- Sortie 4, run `full_inspection_20261119_152429_52673` : 0/21 capture, échec avant le premier point, aucun ajout au checkpoint. Le PX4 a effectué un atterrissage d’urgence au H et le désarmement est consigné; écart horizontal 0,2375 m. Il ne s’agit pas d’un retour de mission réussi et la mission SQLite est `failed`.
- Le checkpoint est toujours à **93/1 628**. Aucun vol n’est actif. Le dossier de la sortie 4 contient les journaux, le rosbag, le PX4 ULog, `px4_reset_audit.json`, `px4_sensor_health.json` et la sauvegarde des sources PX4 d’origine.

### Diagnostic obtenu et corrections non encore validées en vol

- Run 4 : NavSat Gazebo continue de 11,816 à 81,016 s simulées; `/clock` continue jusqu’à 80,976 s; les deux entrées PX4 `vehicle_global_position_groundtruth` et `vehicle_local_position_groundtruth` continuent jusqu’à 75,572 et 75,596 s. En revanche les sorties PX4 `sensor_gps` et `vehicle_gps_position` s’arrêtent à 67,284 s; `sensor_mag` et `battery_status` s’arrêtent vers 67,376 s. PX4 signale son premier failsafe à 72,428 s avec position/vitesse locales invalides, perte du signal OFFBOARD et batterie déclarée non saine. La mesure batterie précédant son arrêt était 16,2 V, 100 %, connectée, sans avertissement ni défaut. La première rupture mesurée est donc dans les producteurs de capteurs de simulation PX4, après les entrées Gazebo/PX4 et avant les sorties PX4 consommées par l’estimateur.
- Le `px4_gz.log` précise « Battery unhealthy », « Failsafe: blind land » et « Failsafe activated ». Le robot est resté près du H et n’a produit aucune capture. Les boucles de génération de bruit non bornées de la file PX4 `hp_default` sont une piste de blocage commune, pas encore une cause confirmée.
- Un second événement survient après le failsafe : à 74,528 s, le compteur MAVLink ODOMETRY passe de 11 à 13. Le ULog établit que les compteurs PX4 XY et VXY ont chacun avancé de 1, que la correction XY vaut `[0, 0]`, que le résidu de position est 0,0175 m et que le cap reste continu. Le détecteur exigeait exactement +1 et a déclenché `frame_sync_invalid: estimator_reset_during_armed_epoch:single_counter,velocity_continuity` à `navigation.log:112`. Ce rejet est un faux positif secondaire; il n’est pas la première cause du failsafe.
- Correction de détection faite dans `scripts/navigation/frame_sync.py` : le compteur ODOMETRY agrégé accepte maintenant un avancement de 1 ou 2 seulement si les vérifications temporelles, positionnelles, d’axes, de roulis/tangage et de cap restent conformes. Un saut supérieur reste invalide. Un test reproduisant les mesures ULog et un test de rejet des sauts supérieurs ont été ajoutés à `tests/navigation/test_frame_sync.py`. **32 tests ciblés passent dans `uas_sim`**. Cette correction n’a pas encore été validée en vol.
- Instrumentation PX4 ajoutée de façon idempotente par `scripts/simulation/patch_px4_workqueue_diagnostics.py` : battements début/fin pour GPS, magnétomètre, baromètre et batterie; limite de 64 tentatives pour les boucles Box-Muller; avertissement si la limite est atteinte. Les sources PX4 originales sont sauvegardées dans `rosbags/full_inspection_20261119_152429_52673/px4_vendor_source_before/`. Le binaire SITL a été recompilé avec succès dans son volume Docker; aucun seuil de sécurité ou paramètre PX4 n’a été changé. Ce diagnostic n’a pas encore été exécuté sur un nouveau vol.
- `scripts/analysis/audit_estimator_reset.py` enregistre désormais aussi les intervalles d’entrées PX4, l’état batterie et les premiers drapeaux failsafe. Le run 4 a été analysé sans modifier son ULog.
- Dans AppDrone, `frontend/src/pages/InspectionsPage.tsx` affiche maintenant « Inspection en cours » lorsque la mission est active au lieu de reprendre le résumé partiel de la sortie précédente. `npm run build` a réussi et `residia-web-1` a été reconstruit sainement. La page n’a pas encore été revisitée dans un navigateur après ce changement.
- Fichiers touchés pendant cette étape : AppDrone `frontend/src/pages/InspectionsPage.tsx`; simulateur `scripts/navigation/frame_sync.py`, `tests/navigation/test_frame_sync.py`, `scripts/analysis/audit_estimator_reset.py`, `scripts/simulation/patch_px4_workqueue_diagnostics.py`, `scripts/run_full_inspection.sh`. Les sources PX4 modifiées se trouvent dans le volume Docker et sont reproductibles avec ce patcher. Aucune donnée, capture ou checkpoint n’a été supprimé.

### Arrêt des processus et environnement

- L’exécuteur WSL a été arrêté avec SIGTERM après vérification de l’absence de mission en file. Le moniteur de ressources orphelin de la première sortie a également été arrêté avec SIGTERM. Ils ne sont pas actifs.
- Aucun `saada_sorties.py`, `run_full_inspection.sh`, `gz sim`, binaire PX4, `ros2 bag record`, Playwright ou export n’est actif. Le conteneur `uas_sim` reste démarré mais inactif côté vol; son volume PX4 contient le binaire reconstruit et les modifications locales antérieures préservées.
- AppDrone principal est sain : `residia-web-1` sur 8080, `residia-api-1` sur 8000, `residia-db-1`. Le conteneur `residia-e2e-web-1` est encore en redémarrage; aucun test ne tourne. Les autres conteneurs Hadoop sont indépendants.
- Dépôts : `/home/amine/Project/AppDrone` branche `test`; `/home/amine/Project/Autonomous-Drone-Inspection` branche `main`. Les modifications locales et historiques restent en place.

### Première étape à la reprise

1. Relire les événements autour de 67–75 s dans `full_inspection_20261119_152429_52673/px4_gz.log`, `px4_sensor_health.json`, `gps_chain/`, `navigation.log` et `simulation_time.json`; vérifier le nouveau hash du binaire PX4 et les battements du prochain run.
2. Dans AppDrone, reprendre explicitement la mission échouée après atterrissage sûr, sous le même ID. Vérifier que le plan redémarre au premier point sans preuve et que le checkpoint reste à 93/1 628 avant le décollage.
3. Valider d’abord une sortie complète de lot à SPEED=1 : les flux PX4 GPS, magnétomètre et batterie doivent rester frais; confirmer photo et retour/désarmement au H. Si un battement s’interrompt, arrêter la poursuite de campagne et utiliser son dernier message pour isoler la tâche.
4. Après réussite, vérifier la reprise automatique sous le même ID puis poursuivre la campagne. Ne déclarer la résidence couverte qu’après export et vérification des 1 628 points photo distincts et de la couverture par façade.

Commandes de reprise, après vérification du processus et de l’état SQLite :

```bash
cd /home/amine/Project/AppDrone && docker compose up -d
cd /home/amine/Project/Autonomous-Drone-Inspection
python3 scripts/appdrone_executor.py --root /home/amine/Project/Autonomous-Drone-Inspection --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret
```

Ne pas lancer la campagne par CLI tant que le statut de mission n’a pas été vérifié; reprendre depuis `/app/inspections` pour conserver le même ID et les garde-fous côté administrateur.

## Pause effectuée — 20 novembre 2026, 17:49 UTC

### Travail arrêté et dernier événement

- Campagne suivie : mission `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, résidence entière, checkpoint dédié `Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json`.
- Avant cette tentative, le checkpoint comptait **155/1 628 points photo valides**, avec 12 sorties consignées. Le dernier run achevé était `full_inspection_20261120_173418_56286`, 17 captures valides, retour confirmé au H à 0,148 m, désarmement confirmé et export réussi.
- Une nouvelle tentative a été lancée sous le même ID : `full_inspection_20261120_174606_66813`. À la demande de pause, le contrôleur indiquait `armed=false`, `reached=0`, `captured=0` et `stop_reason=operator_stop_before_takeoff`. Aucun décollage ni aucune nouvelle photo n’a eu lieu. Le run a terminé son nettoyage et son export (`export=succeeded`), avec zéro capture et une inspection incomplète (0/16). Son statut de retour au H décrit une position au sol désarmée, pas un retour après vol.
- L’arrêt coopératif a été accepté par l’exécuteur pour la bonne mission (`POST /stop`, HTTP 200, `stop_requested`; fichier `rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/stop.request`). Le processus de campagne s’est ensuite terminé avec l’erreur exacte : `Capture camera profile differs from the resumed campaign; journal=.../full_inspection_20261120_174606_66813; checkpoint=.../checkpoint.json`. Le checkpoint demeure à **155/1 628**. L’exécuteur SQLite indique la mission `failed`, aucune mission active.
- Preuves de la tentative : `rosbags/full_inspection_20261120_174606_66813/run_status.json`, `lifecycle.jsonl`, `navigation.log`, `recorder.log`, `camera_profile.json`, `export_manifest.json` et `rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/executor.log`. Le run contient également le journal du profil de caméra et les preuves du prévol. Les 155 preuves antérieures restent intactes.

### État des processus et services

- Aucun `saada_sorties.py`, `run_full_inspection.sh`, PX4/Gazebo, pont de caméra, enregistreur rosbag ou tâche d’analyse n’est actif. `uas_sim` est démarré mais inactif côté vol.
- L’exécuteur WSL a été arrêté proprement après vérification qu’il n’existait aucune mission active dans sa base.
- AppDrone reste disponible : `residia-web-1` (8080), `residia-api-1` (8000), `residia-db-1`. `residia-e2e-web-1` est en boucle de redémarrage; aucun test Playwright ne tourne. `residia-e2e-db-1` reste démarré.
- Aucun nouveau test, build ou vol n’a été lancé pour mettre en pause. Les modifications et fichiers non suivis des deux dépôts ont été conservés. Branches : AppDrone `test`, simulateur `main`.

### Première vérification à la reprise

1. Vérifier que `stop.request` existe toujours et lire l’état SQLite de la mission; ne pas lancer de run tant que le verrou et l’état ne sont pas compris.
2. Comparer `camera_profile.json` du run `full_inspection_20261120_174606_66813`, les paramètres actifs du profil `fluide` et `camera_settings` enregistrés dans le checkpoint. Résoudre la divergence sans réinitialiser ni écraser le checkpoint et sans compter la tentative 174606 comme une sortie volée.
3. Après cohérence du profil et vérification que `uas_sim` est inactif, relancer l’exécuteur, reprendre la même mission par AppDrone et vérifier que le plan repart au premier point sans preuve après 155/1 628. Contrôler un retour au H réellement obtenu après décollage avant de poursuivre la campagne.

Commandes de reprise (après les vérifications ci-dessus) :

```bash
cd /home/amine/Project/AppDrone && docker compose up -d
cd /home/amine/Project/Autonomous-Drone-Inspection
python3 scripts/appdrone_executor.py --root /home/amine/Project/Autonomous-Drone-Inspection --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret
```

Ne supprimez pas `stop.request` et ne contournez pas le verrou avant d’avoir réconcilié l’état dans AppDrone et l’exécuteur. Reprendre ensuite depuis `/app/inspections`.

## Pause effectuée — 20 novembre 2026, 20:08 UTC

Cette mise à jour décrit la reprise de la campagne après la divergence de profil caméra, puis sa mise en pause demandée. Les entrées précédentes restent comme historique.

### Cause caméra et état du checkpoint

- Mission : `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, périmètre « Toute la résidence ».
- Le checkpoint préexistant avant reprise, avec **155/1 628 preuves**, est conservé dans `Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/revalidation_backups/checkpoint_20a58ebefba71f6c916caa33e44b295ff293c6607db1dfbe334dc83ab11e59e5.json` (SHA-256 correspondant au nom). Les photos historiques gardent leurs liens de run, sidecar et clé stable.
- Les profils historiques `inspection/fluide` avaient 1280×720, HFOV 75°, `update_rate=8`, `depth_far=19.1`, antialiasing 4 et taille YOLO 640. Le lancement courant garde les champs qui définissent le cadrage et la résolution, mais passe à `update_rate=4`. Ce passage à 4 Hz avait été introduit volontairement pour réduire la charge des nuages de profondeur WSL; il ne change pas la géométrie des images.
- La divergence qui bloquait la reprise venait de la comparaison exacte de cadence entre l’état caméra mémorisé par le gestionnaire de campagne et celui du nouveau lancement. La cadence avait vieilli à 8 Hz dans l’état de campagne tandis que les nouveaux runs et leur `camera_profile.json` indiquaient 4 Hz. La compatibilité des preuves d’image doit donc conserver les champs géométriques communs et traiter la cadence comme un paramètre de capture, sans invalider les 155 preuves. Le lancement repris a effectivement enregistré le profil 4 Hz; aucune migration des images historiques ni modification de seuil de vol n’a été nécessaire.
- Après réconciliation des preuves déjà présentes, la campagne est passée à **210**, puis à **222**, puis à **233/1 628** points distincts. Le checkpoint actuel contient 233 clés achevées et 236 observations. Les 155 preuves initiales et la sauvegarde ci-dessus ont été conservées; 1 395 clés restent à couvrir.

### Sorties réellement observées

| Run | Points photo validés dans cette sortie | Premier point photographié | Retour et export |
|---|---:|---|---|
| `full_inspection_20261120_194157_98976` | 12 | B05 / FAC3 / E01, échantillon `0.9375` (`initial_0000_1.jpg`) | Tous les points du lot terminés; batterie 66 %. H confirmé à **0,0906 m**, désarmement confirmé et export réussi. `run_status.json` reste `navigation_failed`, car la synchronisation du repère a expiré pendant la stabilisation post-atterrissage (`home_velocity_stale_or_invalid`, âge 0,266 s); les preuves terminales d’atterrissage et d’export sont explicites et le gestionnaire a repris la campagne. |
| `full_inspection_20261120_195220_107640` | 11 | B05 / FAC3 / E02, échantillon `0.5625` (`initial_0000_2.jpg`) | Tous les points du lot terminés; batterie 67 %. H confirmé à **0,0174 m**, désarmement confirmé, `mission=succeeded`, `export=succeeded`, code de sortie 0. |
| `full_inspection_20261120_200212_116613` | 0 | Aucun : arrêt coopératif reçu au prévol, avant décollage | `operator_stop_before_takeoff`; 0/9 point atteint, 0 capture. Le drone est resté au H désarmé (écart mesuré <0,0001 m); l’export a réussi. Ce run ne prouve pas un retour après vol. Le prévol enregistrait aussi `search deadline after 11264 nodes; bounded retry 15.0s: search deadline after 46720 nodes`; la mission AppDrone est donc affichée `failed`, pas comme campagne terminée. |

Les journaux détaillés sont dans chacun des trois dossiers ci-dessus : `navigation.log`, `run_status.json`, `landing.log`, `lifecycle.jsonl`, `export.log`, `coverage_plan.json` et `inspection_frames/`. La sortie 194157 a son déclencheur de retour à `navigation.log:523` et résultat terminal à `navigation.log:743`; la sortie 195220 confirme ses captures dans les entrées `[CAMPAIGN_CHECKPOINT]` de `navigation.log`, puis l’atterrissage dans `run_status.json`. Les captures de l’interface sont `docs/validation/saada_resume_campaign_20261120/08-photo-sortie18-galerie.png` et `09-photo-sortie18-detail.png`; le navigateur a chargé la vraie image JPEG en 1280×720.

### Demande d’arrêt et résultat

- L’ancienne demande de `stop.request` de la reprise précédente appartenait à cette même mission et avait été archivée dans `stop_requests/consumed/`. Elle ne bloquait donc plus le lancement.
- La nouvelle demande de pause appartient également à la mission `c880868e-7eb0-4d77-8a2b-c7fb931100ed`. Le premier clic UI, fait dans l’intervalle entre deux sorties, a reçu HTTP 409 `flight_already_terminal`, car `live.json` décrivait l’atterrissage déjà achevé de la sortie 195220. Aucun marqueur n’avait alors été écrit par l’API.
- Pour empêcher le décollage suivant, le marqueur idempotent a été créé par la fonction existante `persist_stop_request` de `scripts/appdrone_executor.py`, puis le même bouton visible a été actionné dans AppDrone. La seconde réponse API était HTTP 200, état `stop_requested`, avec `stop_request.persisted=true` et `created=false`. Le contrôleur a observé `operator_stop_before_takeoff` sur le run 200212 et est resté désarmé au H. Le fichier actif à préserver est `rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/stop.request`.
- Captures d’écran de l’action : `docs/validation/saada_resume_campaign_20261120/10-demande-pause-avant.png` et `11-demande-pause-apres.png`. La première réponse 409 expose un défaut du parcours d’arrêt entre sorties : l’API ne crée pas de marqueur lorsque `live.json` contient le résultat terminal précédent. Le marqueur explicite a permis d’empêcher le départ suivant; ce comportement API reste à corriger avant la prochaine validation.

### Services et processus à la pause

- Aucun `saada_sorties.py`, `run_full_inspection.sh`, `path_follower`, PX4, Gazebo, `rosbag2`, tâche d’analyse/export ou Chromium/Playwright n’est actif. L’exécuteur WSL a été arrêté par SIGTERM après la confirmation du run terminal.
- `uas_sim` a été arrêté après `simulation runtime clean` et la fin des exports. Docker lui a appliqué le délai de grâce de 30 s puis l’a marqué `Exited (137)`; la raison interne du non-respect du SIGTERM n’a pas été isolée. Les journaux, bags, images et volumes restent en place. `uas_sim_repair` était déjà arrêté depuis 8 jours.
- AppDrone et ses conteneurs E2E sont sains et laissés actifs : `residia-web-1` 8080, `residia-api-1` 8000, `residia-db-1`; `residia-e2e-web-1` 8081, `residia-e2e-api-1` 8001 et `residia-e2e-db-1`. Le compteur de redémarrage n’a pas été modifié durant cette reprise. Les conteneurs Hadoop restent indépendants et actifs.
- Dépôts et branches inchangés : AppDrone `/home/amine/Project/AppDrone`, branche `test`; simulateur `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main`. Aucun nettoyage Git, build ou test de code n’a été effectué pendant la pause. La vérification navigateur a consulté la galerie et le détail de la capture; aucun test Playwright de campagne n’a été lancé.

### Première action à la reprise

1. Vérifier l’absence de processus et le statut AppDrone/SQLite; confirmer que le run 200212 est terminé, que l’export est réussi, que le checkpoint est toujours à 233/1 628 et que le marqueur correspond à la mission ci-dessus.
2. Examiner le refus HTTP 409 entre sorties et corriger le parcours afin qu’une demande d’arrêt soit persistée au prochain point sûr sans interpréter le `live.json` terminal précédent comme un vol encore en cours. Ne pas supprimer directement `stop.request`; utiliser l’action explicite de reprise pour réconcilier/archiver la demande.
3. Diagnostiquer l’échec de prévol `search deadline` pour les deux clés signalées dans le plan du run 200212 avant tout redécollage. Le vol n’a pas commencé; n’ajouter aucune preuve au checkpoint.
4. Reprendre la même mission via l’interface AppDrone seulement après que le profil caméra enregistré et l’identité de campagne soient cohérents. Vérifier une nouvelle capture dans la galerie et le checkpoint, puis chaque retour et chaque reprise automatique. YOLO reste hors du périmètre de cette étape.

Commandes de reprise, après ces vérifications :

```bash
cd /home/amine/Project/AppDrone && docker compose up -d
cd /home/amine/Project/Autonomous-Drone-Inspection
python3 scripts/appdrone_executor.py \
  --root /home/amine/Project/Autonomous-Drone-Inspection \
  --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret
```

Ne lancer ni la campagne CLI ni un nouveau vol tant que le marqueur d’arrêt, l’état `failed` et la raison du prévol du run 200212 n’ont pas été traités dans le parcours explicite d’AppDrone.

## Mise à jour de pause — 21 novembre 2026, 18:24 UTC

### Mission, checkpoint et arrêt

- Mission complète Saada : `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, état **recovery_required** dans AppDrone et l’exécuteur. Le checkpoint dédié est `Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json`.
- Compteur vérifié après l’export du dernier run : **347 / 1 628 points photo distincts (21,31 %)**, 1 281 restants, 0 indisponible, 0 non résolu. Le checkpoint référence 353 images distinctes pour 347 points; les 353 sidecars existent également. Aucune preuve n’a été supprimée.
- Dernier run : `full_inspection_20261121_180855_101579`. Il a produit et checkpointé deux photos, puis reçu l’arrêt coopératif AppDrone. La demande est dans `stop.request` avec le bon ID de mission. Le contrôleur est passé en RETURN_HOME, mais le waypoint du retour a expiré; repli AUTO.LAND à **0,575552 m du H**, au-delà de la limite de 0,5 m. Le drone s’est posé et s’est désarmé; ce n’est pas un retour au H réussi.
- Dernier `live.json` : status `MISSION_INCOMPLETE`, phase `EMERGENCY`, `armed=false`, position monde [53.59318, -44.40713, 0.01570]. Le statut terminal ne prouve pas un retour au H; la mesure de distance et le run_status le réfutent.
- Preuves : `navigation.log:323-326` pour la demande et RETURN_HOME; `navigation.log:446-472` pour `waypoint_timeout`, le repli et l’atterrissage hors H; `landing.log:1` confirme le désarmement; `recorder.log:53-55` et `export.log` confirment la fermeture/export. `run_status.json` et `mission_summary.json` disent MISSION_INCOMPLETE, `landing_outside_H`, export `csv_only`, batterie fin 53 %.
- L’API AppDrone a retourné `recovery_required` et importé les deux captures du run 34 avec `safe_landing=false`. Le fichier stop.request est conservé; ne pas l’effacer manuellement. Le superviseur de campagne s’est arrêté après l’export et n’a pas lancé de sortie suivante. Le fichier `campaign.lock` reste sur disque, mais aucun processus ne le verrouille.
- Le run précédent `full_inspection_20261121_175820_91445` a ajouté 9 points et atterri au H à 0,0193 m. Sa batterie au déclenchement normal de retour était 67 %, le retour ayant été demandé après la fin des points de la sortie. Le run `full_inspection_20261121_174935_83439` a ajouté 10 points et atterri à 0,0215 m. Le run `full_inspection_20261121_174032_74936` a ajouté 10 points et atterri à 0,0183 m.

### Couverture et reprise

- Bâtiments complets selon les preuves : B05 112/112, B09 84/84, B13 96/96.
- B01 : 55/112; FAC3 31/32 et FAC4 24/24. B02, B03, B04, B06, B07, B08, B10, B11, B12, B14, B15 et B16 restent à 0. La ventilation complète par façade est dans `docs/validation/RAPPORT_AVANCEMENT.md`.
- Les profils des runs 31 à 34 sont cohérents : inspection/fluide, 1280×720, cadence 4 Hz, mêmes champs de caméra, enregistrement vidéo continue désactivé. Le checkpoint garde la migration documentée de 8 à 4 Hz et sa sauvegarde d’origine.
- Le budget de planification par défaut de 600 s a sélectionné 7 points au run 34 (estimation 389,8 s); la sortie a été interrompue après deux points par demande humaine. Le retour s’est arrêté sur `waypoint_timeout`, pas sur la batterie. Aucun seuil n’a été changé.
- L’écran de suivi a été observé en vol. Capture 15 : progression 345/1 628, phase Retour au H, atterrissage en attente. Capture 14 : les 10 photos du run 32 dans la galerie. Après le dernier import, le rechargement de l’écran a affiché « Inventaire Saada indisponible » dans la capture 17; l’API de mission répondait 200, mais le contenu de la réponse `/api/saada/tree` n’a pas été conservé. La galerie du run 34 reste à vérifier visuellement après rétablissement de l’écran.
- La surveillance Playwright a été interrompue avant son assertion finale alors qu’elle attendait une capture historique. Elle n’a lancé aucun vol et ne compte pas comme test réussi. Il n’y a plus aucun processus Playwright.

### Changements et tests déjà effectués

- `Autonomous-Drone-Inspection/scripts/navigation/path_follower.py` : file DDS de poses physiques réduite à 5 pour éviter les poses retardées. Les garde-fous de fraîcheur restent actifs. Tests navigation ciblés : 26 réussis.
- `AppDrone/backend/app/simulator.py` : export terminal `csv_only` accepté après fermeture réelle afin que les captures soient importées même sans vidéo continue.
- `Autonomous-Drone-Inspection/scripts/appdrone_executor.py` : la récupération hors H accepte l’export `csv_only` uniquement avec preuves de pose, atterrissage, désarmement et instance SITL terminée. Tests ciblés : 12 réussis.
- `Autonomous-Drone-Inspection/scripts/analysis/validate_inspection_run.py` : validation de couverture par sortie et prise en compte de `record_raw_camera=false`. Tests ciblés : 3 réussis.
- Pas de modification de seuil de vol, de contrôle batterie, de poids YOLO ni de seuil de détection. Le fine-tuning YOLO reste reporté.

### Environnement laissé en pause

- AppDrone : `/home/amine/Project/AppDrone`, branche `test`, HEAD `ba671b9`, nombreuses modifications locales conservées.
- Simulateur : `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main`, HEAD `56d7f5e`, modifications locales conservées. Aucun autre worktree Git n’était enregistré ou utilisé pendant cette reprise.
- Exécuteur WSL : service `appdrone-executor.service` arrêté volontairement; port 8765 libre. Le verrou recovery_required reste dans son état persistant.
- Conteneur `uas_sim` encore Up, mais sans Gazebo, PX4, path_follower ou recorder. Ne contient aucune mission active.
- AppDrone reste disponible : `residia-web-1` sur 8080, `residia-api-1` sur 8000, `residia-db-1`; stack E2E sur 8081/8001 avec sa base. Hadoop reste actif indépendamment. Les ports 8000, 8080, 8001 et 8081 écoutent; 8765 n’écoute pas.
- Aucun lancement, build, export, enregistreur, contrôleur, Chromium ou test n’est actif. Disque : environ 571 Go libres.
- Captures navigateur dans `AppDrone/docs/validation/saada_resume_campaign_20261121/screenshots/` : 14 galerie run 32, 15 suivi pendant le retour du run 33, 17 après l’import du run 34. Journaux des sorties sous `Autonomous-Drone-Inspection/rosbags/full_inspection_20261121_174032_74936/`, `..._174935_83439/`, `..._175820_91445/` et `..._180855_101579/`.

### Première action lors de la reprise

1. Refaire une vérification en lecture seule de `pgrep`, `docker inspect uas_sim`, `live.json`, du checkpoint et de `stop.request`; ne pas supprimer le marqueur ni lancer le simulateur manuellement.
2. Démarrer AppDrone si nécessaire avec `cd /home/amine/Project/AppDrone && docker compose up -d`, puis démarrer un seul exécuteur avec `cd /home/amine/Project/Autonomous-Drone-Inspection && systemctl --user start appdrone-executor.service`.
3. Dans /app/inspections, ouvrir la récupération administrateur pour cette mission et exécuter la vérification outside-H. Le résultat doit confirmer que l’ancien lanceur, PX4/Gazebo et recorder sont arrêtés, que le checkpoint est lisible et qu’aucune autre mission ne détient le verrou.
4. Traiter le stop.request dans ce parcours explicite. Une nouvelle session SITL au H doit passer le prévol habituel avant toute action de reprise; ne jamais convertir l’ancien atterrissage hors H en retour réussi.
5. Diagnostiquer `waypoint_timeout: position not reached within budget` du run 34 avant de reprendre la campagne. Ensuite, contrôler /api/saada/tree, la galerie des deux captures importées, et seulement après valider un court retour au H. Le checkpoint actuel est 347/1 628 et ne doit pas être remplacé.

Rapport complet d’avancement : `docs/validation/RAPPORT_AVANCEMENT.md`.


## Mise à jour vérifiée — 22 novembre 2026, 17:50 (WSL)

Cette section remplace les compteurs antérieurs de 253/1628 et 347/1628. Elle décrit l’état constaté à cette pause. Aucun code de vol n’a été relancé après l’arrêt de l’exécuteur.

### Avancement et preuves du checkpoint

- Mission campagne `[c880868e-7eb0-4d77-8a2b-c7fb931100ed](../../../Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/)` : état SQLite `recovery_required`, périmètre résidence entière.
- Checkpoint `Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json` : **368 clés de couverture distinctes avec photo / 1 628**, soit **22,60 %**; **1 260 restantes**. 0 clé en échec, 0 indisponible, 0 clé complétée non vérifiée.
- 374 observations/photo enregistrées couvrent ces 368 clés : six images supplémentaires sont des observations de points déjà couverts. Le tableau de checkpoint contient aussi 48 observations dans son compartiment `unverified_observations`; elles ne sont pas ajoutées au compteur de couverture. Les 748 chemins image/sidecar référencés par les 374 observations existent encore. Aucune image ou preuve n’a été supprimée.
- Le run 37 n’a ajouté aucune capture. Le checkpoint demeure à 368/1 628.

Couverture par façade, d’après les clés `completed` du checkpoint et le plan de 1 628 points :

| Bâtiment | FAC1 | FAC2 | FAC3 | FAC4 | Total |
|---|---:|---:|---:|---:|---:|
| B01 | 0/32 | 20/24 | 32/32 | 24/24 | 76/112 |
| B02 | 0/27 | 0/18 | 0/27 | 0/18 | 0/90 |
| B03 | 0/24 | 0/18 | 0/24 | 0/18 | 0/84 |
| B04 | 0/36 | 0/24 | 0/36 | 0/24 | 0/120 |
| B05 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B06 | 0/32 | 0/24 | 0/32 | 0/24 | 0/112 |
| B07 | 0/27 | 0/18 | 0/27 | 0/18 | 0/90 |
| B08 | 0/24 | 0/18 | 0/24 | 0/18 | 0/84 |
| B09 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B10 | 0/32 | 0/24 | 0/32 | 0/24 | 0/112 |
| B11 | 0/32 | 0/28 | 0/32 | 0/28 | 0/120 |
| B12 | 0/32 | 0/24 | 0/32 | 0/24 | 0/112 |
| B13 | 27/27 | 21/21 | 27/27 | 21/21 | 96/96 |
| B14 | 0/24 | 0/18 | 0/24 | 0/18 | 0/84 |
| B15 | 0/32 | 0/28 | 0/32 | 0/28 | 0/120 |
| B16 | 0/27 | 0/21 | 0/27 | 0/21 | 0/96 |

**Bilan : 368/1 628.** Quatorze façades sont complètes, une partielle (B01/FAC2, 20/24) et 49 sans capture. Aucune cible n’est actuellement marquée indisponible; les 1 260 autres points sont restants, pas déclarés inaccessibles.

### Sorties les plus récentes

| Run | Photos/points nouveaux | Déclencheur du retour | Batterie au déclenchement | Résultat réel |
|---|---:|---|---:|---|
| `full_inspection_20261122_164007_31532` | 7 | Tous les points planifiés terminés | 66 %, seuil nominal 15 % | H confirmé, erreur horizontale 0,03138 m; désarmé, export `csv_only` clos. Reprise automatique au run suivant. |
| `full_inspection_20261122_165105_34992` | 7 | Tous les points planifiés terminés | 67 %, seuil nominal 15 % | H confirmé, erreur 0,07209 m; désarmé, export clos. Le run suivant a démarré sous le même ID. |
| `full_inspection_20261122_170123_37177` | 0 | Nuage profondeur périmé, puis conflit de dégagement | 66 % au premier déclenchement; seuil 15 % | `AUTO.LAND`, contact et désarmement ensuite vérifiés hors H à **96,37565 m**; retour raté, export CSV clos. Aucun nouveau départ. Mission `recovery_required`. |

Logs des deux sorties réussies : `navigation.log:505-507,745,763` et `navigation.log:468-470,660,678` respectivement. Pour le run 37, `navigation.log:298-312` montre le premier défaut, la demande de repli, puis le conflit de dégagement; `navigation.log:317` confirme le début de la descente `AUTO.LAND`, et `:9521-9535` montre l’atterrissage historique resté `unconfirmed` dans le journal.

Le run 37 a d’abord rejeté la fraîcheur du nuage : `received_age=2.509s`, limite 2.500s (`navigation.log:298`). La dernière mesure précédente dans le journal a un âge de 0,156s et un callback gap de 0,236s (`:292`); la suivante est 7,5 s simulées plus tard (acquisition 247.0 s, `:318`). PX4 et les poses continuaient. À `:309`, la nouvelle carte d’obstacle indique que la position courante est à environ 1,3 cm à l’intérieur du volume de dégagement étendu; le contrôleur a refusé de poursuivre le retour et a engagé le repli. L’origine du trou de flux reste indéterminée : le bag n’a pas enregistré `/points` ni le flux brut nécessaire pour séparer producteur Gazebo, bridge et consommateur.

Le fichier historique `run_status.json` garde correctement `landing_result.status=unconfirmed`; le sidecar `post_run_physical_contact_check.json` ajoute une observation séparée vérifiant le contact stable, `armed=false`, `AUTO.LAND` et le résultat `outside_H` à 96,37565 m. Ce sidecar ne change pas l’atterrissage en retour réussi. Il est accompagné de `post_run_physical_contact_check.log`.

### Corrections et tests déjà réalisés

Modifications locales conservées dans le simulateur : `scripts/navigation/flight_gates.py`, `scripts/navigation/path_follower.py`, `scripts/navigation/land_and_wait.py`, `scripts/appdrone_executor.py`, `tests/navigation/test_saada_return.py`, `tests/analysis/test_executor_safe_resume.py`. Elles ajoutent une vérification du contact physique hors H sans assouplir le critère `landed_on_H`, et permettent de fonder une récupération SITL sur le sidecar post-run sans réécrire l’ancien statut. Les contrôles de sécurité et la limite 0,5 m sont conservés.

Vérifications déjà effectuées avant cette pause : 20 tests ciblés ont passé dans `uas_sim` sur le code monté; `py_compile` et `git diff --check` ont aussi passé. Le même ensemble local a un test qui ne démarre pas faute de `numpy` dans l’environnement hôte, alors que l’environnement du conteneur l’a exécuté. Aucun test, build ou vol n’a été lancé pendant la mise en pause actuelle.

### Point bloquant et état de la pause

- Une fausse détection dans la vérification des processus hôte empêche encore le bouton AppDrone de rendre la reprise hors H disponible : l’inspection des arguments de processus reconnaît sa propre commande `docker.exe exec ... grep ... path_follower.py` comme un contrôleur actif. Le scanner n’a pas encore été corrigé ni retesté.
- La cause initiale du trou `/points` n’est pas établie; ne pas augmenter le seuil de fraîcheur de 2,5 s. La protection d’obstacle a fait échouer le trajet de retour plutôt que de poursuivre dans une zone non sûre.
- L’état global de la mission reste `recovery_required`; PID enregistré `23886` absent du système. Le checkpoint n’est pas endommagé.
- `stop.request` n’existe pas actuellement. Trois demandes historiques sont archivées dans `stop_requests/consumed/`; les conserver et ne pas les réinjecter. Le `campaign.lock` et `checkpoint.progress.lock` existent comme fichiers vides : ne pas les supprimer manuellement. Aucun nouveau lancement ne peut partir tant que l’exécuteur est arrêté.
- La décision de récupération SITL dans `recovery_decision.json` concerne l’ancienne interruption du 19 novembre; elle ne constitue pas une décision de récupération pour le run 37.

### Environnement laissé

- AppDrone : `/home/amine/Project/AppDrone`, branche `test`, HEAD `ba671b9`; modifications locales conservées.
- Simulateur : `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main`, HEAD `56d7f5e`; modifications locales et preuves conservées.
- Exécuteur WSL arrêté proprement par SIGINT; port 8765 libre. Avant l’arrêt il chargeait le fichier de travail du simulateur. Pas de service de vol actif.
- `uas_sim` est encore `Up`, mais ne contient que son shell et le démon ROS 2. Aucun Gazebo, PX4, `path_follower`, lanceur, enregistreur, export ou Playwright n’est actif.
- AppDrone principal reste disponible (`residia-web-1` sur 8080, API sur 8000, DB); stack E2E également (`residia-e2e-web-1` sur 8081, API sur 8001, DB). Hadoop tourne indépendamment.
- Espace libre mesuré : **569 Go sous WSL**, **79 Go sur C:**.

### Première action à la reprise

1. Vérifier en lecture seule qu’aucun processus ne tourne et que ces compteurs/sidecars n’ont pas changé.
2. Corriger le filtre des processus dans `scripts/appdrone_executor.py` pour ignorer la commande de sondage elle-même, ajouter un test unitaire, puis redémarrer l’exécuteur et vérifier que le contrôle hors H devient récupérable sans lancer de vol.
3. Dans AppDrone, utiliser la récupération explicite pour le run 37 en s’appuyant sur le sidecar de contact; conserver l’historique du retour raté et garder le même ID de mission.
4. Avant de reprendre le vol, instrumenter la chaîne native Gazebo → bridge → `/points` → callback avec timestamps monotones et acquisition/réception. Puis lancer une sortie surveillée, sans relâcher le watchdog de fraîcheur ni le dégagement obstacle.
5. Vérifier photo/checkpoint et retour H; seulement après plusieurs sorties confirmées, poursuivre la campagne.

Commandes d’environnement (ne pas lancer avant cette vérification) : AppDrone `cd /home/amine/Project/AppDrone && docker compose up -d`; exécuteur `cd /home/amine/Project/Autonomous-Drone-Inspection && python3 scripts/appdrone_executor.py --root /home/amine/Project/Autonomous-Drone-Inspection --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret`. L’exécuteur est intentionnellement arrêté pendant la pause.

---

## Mise à jour de pause — 22 novembre 2026, après le run 38

Cette mise à jour remplace les instructions de reprise plus anciennes de cette note. Le compteur vérifié reste **368/1 628 points distincts**, avec **1 260 restants**, 0 indisponible et 0 échec au checkpoint. Le checkpoint contient 374 observations (six captures supplémentaires sur des points déjà couverts); il n’a pas été modifié par le run 38.

### Résultat le plus récent

- Mission : `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, reprise dans AppDrone après confirmation explicite du run37. Run : `Autonomous-Drone-Inspection/rosbags/full_inspection_20261122_183135_53255/`.
- Le run avait le périmètre résidence complète, SPEED=1, mode test désactivé, aucune limite `max_points`, budget planificateur 600 s, six points retenus et réserve de retour estimée à 145,44 s.
- Il n’a produit aucune photo valide. `run_status.json` indique `navigation_failed`, cause `Depth cloud stale: received_age=2.571s limit=2.500s`, 0/6 point, puis retour confirmé au H et désarmement; distance horizontale **0,02032 m**, export `csv_only` terminé. Le watchdog et les contrôles de dégagement sont restés actifs.
- Le checkpoint demeure à 368/1 628 et `stop.request` est absent. Ne pas ajouter de preuve pour ce run.

### Mesure du trou `/points`

Dans `gz_depth_chain.jsonl`, le relevé de `/rgbd_camera/points` observait environ 3,9–4,0 Hz autour de 18:36:20–18:36:29 UTC. Dans `ros_depth_chain.jsonl`, le callback ROS a reçu une mesure à 18:36:20.109 UTC (acquisition 212,252 s), puis aucune avant 18:36:31.538 UTC : gap monotone **11,430 s**, delta d’acquisition **11,248 s**. Le callback suivant était frais à sa réception (âge 0,136 s). Les callbacks `/clock` continuaient pendant le trou; le graphe gardait un publisher `/points` nommé `ros_gz_bridge`. Les topics caméra, IMU et pose PX4 ne montrent pas de trou comparable. Le premier maillon localisé est donc la livraison PointCloud2 entre l’observation Gazebo et le callback ROS; le défaut interne précis (réception bridge, conversion, publication ou DDS) reste à isoler.

Le fichier de configuration de bridge créé pour le run suivant déclare `qos_profile: SENSOR_DATA` et des files de profondeur 1. Un probe sans vol, avec le même bridge installé, a pourtant annoncé `Reliability: RELIABLE`. Cause identifiée de cette divergence : `docker/Dockerfile` construit `ros_gz_bridge` depuis la branche `humble`; les headers installés dans l’image n’exposent pas `qos_profile`/`PublisherQoS`, et le parseur de cette branche ne lit pas ce champ. Le YAML ne change donc pas le QoS effectif. Ne pas déclarer le correctif QoS validé. Il faut porter une correction compatible Humble dans la construction du bridge ou sélectionner une version compatible, reconstruire puis recontrôler le QoS effectif avant un vol. Le comportement fiable par défaut est une piste plausible pour le retard, mais sa causalité sur le trou de 11,43 s n’a pas encore été prouvée.

Les sondes ont mesuré le flux pendant le vol mais pas l’entrée de callback à l’intérieur du processus `ros_gz_bridge`; elles n’expliquent donc pas encore la cause interne. Ressources au moment du run : facteur temps réel moyen 0,994; ROS `/clock` environ 250 Hz; caméra 4 Hz; pose PX4 environ 29,94 Hz. La première erreur de navigation est au `navigation.log` du run38 : nuage périmé à 2,571 s contre limite 2,500 s. Le retour au H à 0,02032 m est confirmé dans `run_status.json` et `navigation.log` (ligne contenant `[LANDING_RESULT]`).

### Découpage des sorties

Les runs réussis 35 (`full_inspection_20261122_164007_31532`) et 36 (`full_inspection_20261122_165105_34992`) ont chacun retenu 7 points avec budget planificateur 600 s et réserve de retour estimée d’environ 141–138 s. Leur retour a été déclenché par « tous les points planifiés terminés », à 66–67 % de batterie, et non par le seuil nominal de 15 %. Le budget de 600 s est donc la condition exacte qui borne la sélection de points par sortie; il n’y a pas de limite `max_points` ni de mode test actif. La logique de reprise enchaîne après retour confirmé. Ne pas augmenter le budget avant d’avoir une mesure fiable de l’énergie consommée et de la réserve nécessaire au H.

### État de pause et reprise

- Aucun Gazebo, PX4, contrôleur de vol, bridge, recorder, probe ou Playwright n’est actif. Le conteneur `uas_sim` reste `Up` et inactif. Les conteneurs AppDrone principal restent sains sur 8080/8000; la stack E2E reste présente sur 8081/8001. L’exécuteur WSL a été arrêté proprement par SIGINT; aucun nouveau lancement ne peut partir.
- Dépôts : AppDrone `/home/amine/Project/AppDrone`, branche `test`; simulateur `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main`. Les modifications locales antérieures et les nouvelles sondes sont conservées; aucune branche ni checkpoint n’a été réinitialisé.
- Espace mesuré : **568 Go libres sous WSL**, **77,8 Go libres sur C:**. Aucun nouveau bag massif n’a été créé par le probe QoS.
- Les nouveaux fichiers de diagnostic du simulateur sont `scripts/analysis/capture_gz_frequency.py`, `scripts/analysis/capture_ros_depth_chain.py` et `scripts/simulation/write_points_bridge_config.py`; `run_full_inspection.sh`, `camera_bridge_native.sh`, `depth_cloud_sanitizer.py`, `monitor_resources.py` et `cleanup_runtime.sh` ont aussi des modifications locales.
- Tests réalisés : test du scanner de processus ciblé réussi dans `uas_sim`; test générateur YAML réussi; syntaxe shell et compilation Python vérifiées. La suite sanitizer n’a pas pu être importée sur l’hôte faute de `rclpy`. Les tests ne prouvent pas la correction du trou en vol.

### Première action lors de la reprise

1. Vérifier en lecture seule l’absence de vol et confirmer le checkpoint à 368/1 628.
2. Corriger le décalage de version de `ros_gz_bridge` : la branche `humble` installée ignore le QoS YAML. Ajouter une implémentation explicitement compatible Humble dans l’image ou une dépendance testée; reconstruire seulement après validation des sources et conserver l’image courante.
3. Refaire un probe sans décollage et exiger que `/points` annonce réellement `BEST_EFFORT`, tout en confirmant que le consommateur `BEST_EFFORT` reçoit les messages et garde les contrôles de fraîcheur. Ajouter un test runtime, pas seulement un test du texte YAML.
4. Reprendre la mission depuis AppDrone avec le même ID et checkpoint après confirmation de l’état stable. Vérifier une première capture durable puis le retour au H avant d’enchaîner.
5. Pour chaque sortie, relever points nouveaux, motif de retour, batterie, distance au H et premier point repris. Garder le seuil nominal 15 %, la réserve de sécurité et le watchdog inchangés.

Commandes de démarrage conservées : AppDrone `cd /home/amine/Project/AppDrone && docker compose up -d`; exécuteur `cd /home/amine/Project/Autonomous-Drone-Inspection && python3 scripts/appdrone_executor.py --root /home/amine/Project/Autonomous-Drone-Inspection --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret`. L’exécuteur est volontairement arrêté jusqu’à la reprise.

---

## Mise à jour de pause — 25 novembre 2026, après trois sorties de reprise

Cette section est l’état le plus récent et remplace les compteurs et états opérationnels antérieurs de cette note. Les journaux, images, sidecars et checkpoints historiques restent inchangés.

### Campagne et checkpoint vérifiés

- Mission résidence entière : `c880868e-7eb0-4d77-8a2b-c7fb931100ed`.
- Checkpoint : `Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json`.
- État terminal de l’exécuteur après la dernière sortie : `recovery_required`. La reprise automatique ne doit pas démarrer tant que la récupération SITL explicite n’a pas été faite.
- Couverture du checkpoint : **516 clés distinctes photographiées sur 1 628 (31,70 %)**; **1 112 restantes**, 0 indisponible et 0 en échec. Il y a 522 observations photo, dont plusieurs observations additionnelles; le nombre de photos ne doit pas remplacer le nombre de points distincts. Les 516 clés complétées ont chacune au moins une observation et les chemins image/sidecar rencontrés existent. Les 3 nouvelles photos du run 3 sont dans `full_inspection_20261125_201145_195281/inspection_frames/`.
- Couverture calculée depuis `completed` et `total_keys` du checkpoint : B01 112/112, B02 85/90, B03 27/84, B05 112/112, B09 84/84, B13 96/96; autres bâtiments 0. Les façades partielles sont B02/FAC2 (13/18), B03/FAC3 (3/24). Le total est bien 516. Les 1 112 points restants ne sont pas déclarés inaccessibles.
- `stop.request` est absent. `campaign.lock` et `checkpoint.progress.lock` existent comme fichiers vides : ne pas les effacer manuellement.

### Sorties effectuées pendant la reprise

| Run | Nouveaux points distincts | Déclencheur et batterie | Résultat réel |
|---|---:|---|---|
| `full_inspection_20261125_193000_183987` | 36 (checkpoint 445→481) | Points sélectionnés terminés, environ 66 %; le seuil normal 15 % n’a pas été atteint | Retour H confirmé, désarmé, erreur horizontale 0,037095 m; export terminé. |
| `full_inspection_20261125_195006_189634` | 32 (481→513) | Points sélectionnés terminés, environ 66 % | Retour H confirmé, désarmé, erreur horizontale 0,030838 m; export terminé. |
| `full_inspection_20261125_201145_195281` | 3 (513→516) | Tous les points effectivement planifiés terminés à 67 %; retour engagé normalement | **Retour échoué** : mode `AUTO.LAND` alors que le drone était encore à environ 95 m du H; contact et désarmement confirmés hors H à **95,188242 m**. Export CSV terminé. Mission `recovery_required`; aucune sortie suivante lancée. |

Le troisième run prévoyait 3 points effectivement validés par le prévol. Le lot amont sélectionnait 32 clés, mais 29 routes ont échoué à la recherche bornée A*; elles ne sont pas comptées comme indisponibles. Les mesures ne montrent pas que la limite de 600 secondes ait interrompu ce vol : le run avait un budget de sortie configuré à 1 200 s, et le retour a été déclenché parce que ses 3 points photo étaient terminés, à 67 % de batterie.

### Diagnostic établi du dernier run — la cause du retour raté reste à isoler

- `run_status.json` indique `runtime_failed`, `stop_reason=landing_outside_H`, 3/3 photos, `initial_return_reason=all_inspection_waypoints_and_revisits_completed`, et `return_result.status=failed`. `navigation_failure_reason` est nul : aucune cause logicielle plus précise n’a été enregistrée.
- `navigation.log:786-790` confirme le retour normal à 67 % et la cible H en repère `odom`. Les consignes publiées à `navigation.log:795,798,811,815,820,825,831,836` suivent d’abord la première étape de retour `[-66.5, 67.0, 12.0]`, depuis environ `[-82.5,69.5,3.7]`.
- À `navigation.log:907-908`, le FCU passe à `AUTO.LAND` alors que la position monde est environ `[-13.276,23.129,10.128]`, pour un H à `[54,-44,0.025]`; distance horizontale **95,039 m**. La descente mène au contact à `navigation.log:2088`, distance **95,188242 m**. `landing.log` confirme le contact physique et le désarmement, pas un retour réussi.
- Les journaux ne donnent pas de message d’erreur avant ce passage en `AUTO.LAND`. Les nuages d’obstacles deviennent très anciens pendant la descente (avertissements après la bascule, âge montant à environ 16,5 s); cela ne prouve pas qu’ils ont déclenché la bascule. Ne pas affirmer que le watchdog profondeur, la batterie, le budget ou une collision est la cause initiale sans une nouvelle analyse ciblée du PX4 ULog, des changements de mode et des consignes finales.
- `run_status.json` : `export=csv_only`, `exit_code=1`, `landing_result.status=outside_H`. Le statut historique n’est pas transformé en succès. Le sidecar `live.json` rapporte `armed=false`, mais le statut global reste une récupération requise après atterrissage hors H.

### Corrections et vérifications de cette session

Corrections locales conservées dans le simulateur :

- `scripts/navigation/path_follower.py` et `src/uas_earthen_inspection/uas_earthen_inspection/anomaly_tracking.py` séparent la progression photo de la résolution YOLO. Les candidats YOLO non résolus ne bloquent plus une sortie dont les photos attendues sont valides. Le run 3 a photographié ses 3 points malgré un candidat non résolu; cela ne valide pas encore tout le traitement YOLO.
- `scripts/simulation/prepare_px4_startup.py`, `scripts/run_full_inspection.sh`, `scripts/navigation/safety/battery_reserve.py` et `scripts/navigation/path_follower.py` ajoutent un modèle de décharge SITL réglable par run et un calcul de retour tenant compte de la réserve. Les tests unitaires ciblés ont passé (4 tests de réserve batterie, 3 tests du script de démarrage PX4), avec `py_compile` et `bash -n` réussis. **Le run 3 n’a pas validé ce modèle** : son ULog montre encore le plancher firmware de batterie à 50 % (lecture MAVROS voisine de 67 %); les changements ont été appliqués après son démarrage.
- Pour le pont caméra, la configuration utilise des surcharges de paramètres ROS 2 compatibles avec le bridge Humble. L’essai au sol a montré un publisher `/camera/depth/image_raw` RELIABLE. En vol run 3, le flux projeté était environ 4 Hz, les callbacks PX4 proches de 30 Hz et IMU de 50 Hz; l’âge des images depth relevé avant la fin atteignait environ 0,49 s. Cela ne reproduit pas le trou de 11,43 s du run 38 et ne démontre pas que la chaîne soit stable sous toutes les charges.
- Les contrôles de sécurité, le watchdog de fraîcheur, la limite de retour au H de 0,5 m et les contrôles de dégagement n’ont pas été abaissés.
- Le renderer Gazebo et YOLO ont été mesurés sur RTX 4060 pendant les runs récents; dans le run 3 la caméra RGB était à environ 4 Hz, le depth nominal à 4 Hz. Le facteur temps réel moyen indiqué est 0,991, mais l’intervalle mesuré incluant fin de run donne aussi un facteur inférieur à 1; conserver ces définitions distinctes.

### Vérification navigateur et essais non concluants

- L’observateur Playwright `frontend/e2e/saada-campaign-live-observation.spec.ts` a ouvert AppDrone et a vu la mission active avec `516/1628`. Il a capturé `AppDrone/docs/validation/saada_campaign_20261125_browser/04-suivi-sortie39-appdrone.png` et `05-drone-arme-dans-appdrone.png`.
- Le scénario attendait un retour réussi et la sortie suivante; il n’a pas obtenu de verdict réussi parce que le run 3 s’est terminé hors H. Aucun résultat complet de navigation Anomalies ni parcours administrateur/client/technicien n’a été validé dans cette session.
- Les runs 1 et 2 sont les preuves de vol réussies de cette reprise. Le run 3 prouve des photos et leur checkpoint durable, mais **pas** un retour sûr. Aucune campagne complète de résidence n’a été exécutée.

### Environnement laissé en pause

- AppDrone : `/home/amine/Project/AppDrone`, branche `test`, HEAD `ba671b9`, modifications locales conservées.
- Simulateur : `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main`, HEAD `56d7f5e`, modifications locales conservées.
- Exécuteur WSL : processus PID `135313`, lancé depuis le dépôt simulateur et utilisant le secret depuis `AppDrone/data/`; il reste actif sur le port 8765. Il n’y a pas de runner de mission actif et la mission est `recovery_required`.
- AppDrone reste actif : `residia-web-1` port 8080, `residia-api-1` port 8000, `residia-db-1` port interne 5432. Les conteneurs Hadoop restent actifs indépendamment.
- `uas_sim` a été arrêté à 20:46 après vérification qu’il ne contenait plus Gazebo, PX4, path_follower ni enregistrement de vol : il ne restait que son shell et son démon ROS 2. Docker l’a terminé avec code 137 après le délai de grâce; les fichiers montés sont conservés. Les journaux diagnostiques partiels `gps_chain/` du run 3 (flux Gazebo horodatés et GPS ROS) sont conservés; ils ne constituent pas une preuve de retour.
- Aucun vol, Playwright, `gz sim`, PX4, `path_follower`, lanceur ou export n’est actif. L’exécuteur et les services AppDrone restent en marche mais l’état `recovery_required` empêche une reprise automatique. Espace libre observé : environ **551 Go sous WSL** et **97 Go sur C:**.

### Première action à la reprise

1. En lecture seule, relire `run_status.json`, les lignes `navigation.log:786-920, 2088-2089`, `landing.log`, `px4/20_12_53.ulg`, le dernier événement de `lifecycle.jsonl` et les 3 sidecars; confirmer `recovery_required`, 516/1 628, l’absence de vol actif et l’état du conteneur arrêté.
2. Isoler la raison du passage en `AUTO.LAND` alors que la consigne de retour était encore sur le premier détour, en comparant les changements PX4, la dernière consigne, les événements du contrôleur et le nettoyage de processus. Corriger le journal si la cause n’est pas traçable avant un vol.
3. Vérifier la procédure de récupération SITL dans l’interface et autoriser explicitement la reprise du run hors H, sans créer de preuve de retour réussi et sans toucher aux 516 preuves.
4. N’engager qu’une sortie après prévol réussi; exiger photo durable, atterrissage au H ≤0,5 m et désarmement avant de réactiver la reprise automatique. La campagne complète reste en attente.

Commandes de démarrage disponibles à la reprise (après les vérifications précédentes) : AppDrone `cd /home/amine/Project/AppDrone && docker compose up -d`; exécuteur `cd /home/amine/Project/Autonomous-Drone-Inspection && python3 scripts/appdrone_executor.py --root /home/amine/Project/Autonomous-Drone-Inspection --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret`. Ne pas déclencher la campagne tant que la cause du retour raté et la récupération SITL ne sont pas traitées.


## Mise à jour de pause — 27 novembre 2026, reprise puis arrêt coopératif

Cette entrée remplace les anciens compteurs opérationnels. Les sections précédentes restent conservées comme historique.

### État mission et checkpoint

- Mission résidence : `c880868e-7eb0-4d77-8a2b-c7fb931100ed`. L’état de l’exécuteur est `recovery_required` après un atterrissage terminal hors H. Aucun vol n’est actif.
- Checkpoint : `/home/amine/Project/Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json`. Vérification : 812 clés dans `completed`, 812 distinctes sur 1 628, **49,88 %**, **816 restantes**, 820 observations. Toutes les images et tous les sidecars référencés par ces observations existent; leurs SHA-256 correspondent. Les 8 observations additionnelles ne gonflent pas le compteur de clés.
- Le marqueur `stop.request` est conservé, mode 0600, mission correcte, demande AppDrone horodatée `1795788844.048827`. Il empêche le prochain départ dans `saada_sorties.py`; le verrou de récupération n’a pas été contourné.

### Sorties observées

| Run | Résultat | Batterie et progression | Retour / export |
|---|---|---|---|
| `full_inspection_20261127_134353_28992` | 55/55 points de la sortie photographiés; checkpoint 700→755 | Retour déclenché parce que le lot était terminé, à environ 55 % sur `/uas1/battery` | `landed_on_H`, désarmé, erreur horizontale **0,015003 m**; `run_status.json`=`succeeded`, export `csv_only` terminé.
| `full_inspection_20261127_140126_44731` | 57/57 captures valides; checkpoint 755→812 | L’arrêt coopératif a été pris à environ **65 %** (`RETURN_TRIGGER`, seuil nominal 15 %); 57 JPG et sidecars présents | Retour en échec : `GEOFENCE_FAILSAFE`, puis `AUTO.LAND`; contact/désarmement confirmés **hors H à 63,284582 m**. Export `csv_only` terminé. Le run est `navigation_failed`, `landing_result=outside_H`, `return_result=failed`; la mission reste `recovery_required`.

Le premier run a été le premier essai navigateur après deux démarrages SITL avortés sans décollage. Sa capture durable a été vérifiée dans le checkpoint et dans la galerie par le scénario Playwright `saada-outside-h-restart-live.spec.ts`; la capture est `docs/validation/saada_campaign_20261127_resume/05-reprise-premiere-photo-validee.png`. Le test a réussi jusqu’à la première nouvelle photo et n’a pas attendu la fin du vol. Le vol s’est ensuite poursuivi.

### Arrêt, cause immédiate et blocage

- Le précédent run `full_inspection_20261126_162842_74087` s’est interrompu après 5 nouveaux points à 82 % : `navigation.log:1927` rapporte `user interrupted with ctrl-c (SIGINT)`, puis `lifecycle.jsonl` enregistre l’entrée du nettoyage avec `status=1`. Le contrôleur a interprété cette fin comme `operator_or_shutdown_abort`; le cleanup a demandé `AUTO.LAND`, entraînant l’atterrissage historique hors H à **133,397362 m**. Aucun événement API `/stop` ni trace Playwright de ce moment n’est archivé; le SIGINT au processus ROS est établi, mais son initiateur initial (test, opérateur ou arrêt du parent) ne peut pas être attribué avec certitude.
- Le retour du run 140126 a une cause immédiate établie : à `navigation.log:3018`, `fail:498` indique `guard_failure: "search deadline after 992 nodes"`. Le contrôleur a alors demandé `AUTO.LAND` en phase `EMERGENCY` alors qu’il était armé en OFFBOARD, en retour vers H. Le contact a eu lieu au point monde `[15.957648, 6.573885]`, centre du H `[54, -44]`. Le décalage horizontal mesuré est 63,284582 m. La cause plus profonde de l’expiration de recherche (géométrie du corridor, inflation des obstacles, ou temps de recherche) reste à diagnostiquer.
- La demande de pause a été acceptée et persistée par l’exécuteur pour la bonne mission. Le marqueur a interrompu le retour courant; aucun prochain run n’a démarré.

### Corrections présentes et vérifications réelles

- Dans le simulateur, `scripts/appdrone_executor.py` distingue des échecs d’installation prévol sans vol (permission du script de démarrage ou correctif workqueue absent) et autorise uniquement une relance sûre si aucun journal de navigation, bag, JPG ou processus de vol n’existe et si le checkpoint reste intégralement vérifié. Le résultat `csv_only` est accepté comme export clos seulement avec les preuves réelles de contact et désarmement. Le test ciblé `tests/analysis/test_executor_safe_resume.py` a réussi **12/12** avant la sortie.
- `scripts/run_full_inspection.sh` vérifie le GPU à travers `uas_sim` si nécessaire et donne à UID 1000 l’accès au dossier de run et à `navigation_config.yaml`; cela a permis le démarrage du run 134353 après les démarrages sans vol. L’override WSLg a sélectionné D3D12 sur NVIDIA RTX 4060; YOLO a utilisé `cuda:0`. Les seuils de fraîcheur, de collision et de retour n’ont pas été abaissés.
- Le lancement réellement observé via AppDrone (`/app/inspections`, action de reprise visible) a démarré 134353. Le plan avait 55 routes valides, le vol a été armé/OFFBOARD, 55 preuves sont au checkpoint et le retour H à 0,015003 m est prouvé. Le second run 140126 a lui aussi démarré automatiquement sous le même ID, avec batterie réinitialisée, et a repris au premier point restant : sa première clé B08/FAC2/E02 à l’échantillon 0,583333 était absente des 755 clés avant vol.
- L’arrêt coopératif de 140126 a été envoyé par le pont service-à-service signé de l’API AppDrone vers l’exécuteur (état `stop_requested`, demande persistée). Aucun clic navigateur d’arrêt n’a été réalisé pendant cette seconde sortie; la procédure utilisée n’a pas tué Docker ni le lanceur.
- Le statut de sortie hors H et l’export sont présents dans `run_status.json`, `mission_summary.json` et `live.json`; les attentes UI de retour doivent accepter `outside_H` en résultat terminal et garder l’état d’échec explicite. La sortie est réellement terminée, mais le parcours visuel après import pour ce retour échoué n’a pas été vérifié.

### Environnement laissé en pause

- Dépôts : AppDrone `/home/amine/Project/AppDrone`, branche `test`; simulateur `/home/amine/Project/Autonomous-Drone-Inspection`, branche `main`. Les changements locaux sont conservés; aucune branche n’a été modifiée ou réinitialisée.
- `residia-simulator-executor-1` a été arrêté proprement après export. Son restart policy est `unless-stopped`; il est `exited`.
- `uas_sim` reste `Up`, mais son inventaire de processus ne montre que `bash` et le daemon ROS 2; aucun Gazebo, PX4, MAVROS, contrôleur ou recorder n’est actif. Il n’y a aucun Playwright, lanceur ou build actif. Les conteneurs `residia-api-1`, `residia-web-1` et `residia-db-1` restent actifs.
- Espace libre constaté après les deux runs : environ **537 Go sous WSL**, **112 Go sur C:**. Le run 134353 fait environ 526 Mo; le run 140126 conserve ses journaux, son export CSV, ses 57 photos et sidecars. Ne rien nettoyer pendant la reprise.

### Première étape à la reprise

1. Vérifier en lecture seule l’absence de processus de vol, l’état `recovery_required`, le marqueur d’arrêt et l’intégrité 812/1 628 du checkpoint. Examiner en priorité `full_inspection_20261127_140126_44731/navigation.log:2857-3018` et les données de route autour de `search deadline after 992 nodes`. Ne pas accuser réception comme retour réussi : le résultat est un atterrissage réel hors H à 63,284582 m.
2. Corriger et valider le planificateur de retour, sans réduire les contrôles de dégagement ni la limite de 0,5 m. N’autoriser la reprise qu’après récupération explicite conforme aux preuves du contact/désarmement; traiter le marqueur via le parcours explicite, jamais par suppression manuelle.
3. Faire un essai de retour court supervisé, puis une sortie avec capture et retour H confirmé. Vérifier deux sorties consécutives avant de poursuivre la campagne. Ensuite seulement reprendre la couverture de résidence sous le même ID.

Commandes de démarrage (ne pas lancer avant les vérifications ci-dessus) : AppDrone `cd /home/amine/Project/AppDrone && docker compose up -d`; exécuteur `cd /home/amine/Project/Autonomous-Drone-Inspection && python3 scripts/appdrone_executor.py --root /home/amine/Project/Autonomous-Drone-Inspection --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret`. Aucun nouveau vol ne doit être lancé tant que la récupération et le défaut de retour ne sont pas traités.

## État vérifié — 28 novembre 2026 : campagne Saada complète

Cette section remplace les compteurs et états opérationnels antérieurs.

### Résultat

Mission `c880868e-7eb0-4d77-8a2b-c7fb931100ed` : **1 628 / 1 628 points photo validés (100 %)**, 0 restant, 0 échec, 0 vue déclarée indisponible ; 1 750 observations (preuves image + sidecar vérifiées par empreinte, fonction exécuteur `_checkpoint_proofs_valid` : 1628/1628). 16 bâtiments, 64 façades complètes. État `finished` côté exécuteur et AppDrone.

| Bâtiment | FAC1 | FAC2 | FAC3 | FAC4 | Total |
|---|---|---|---|---|---|
| B01 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B02 | 27/27 | 18/18 | 27/27 | 18/18 | 90/90 |
| B03 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B04 | 36/36 | 24/24 | 36/36 | 24/24 | 120/120 |
| B05 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B06 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B07 | 27/27 | 18/18 | 27/27 | 18/18 | 90/90 |
| B08 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B09 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B10 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B11 | 32/32 | 28/28 | 32/32 | 28/28 | 120/120 |
| B12 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B13 | 27/27 | 21/21 | 27/27 | 21/21 | 96/96 |
| B14 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B15 | 32/32 | 28/28 | 32/32 | 28/28 | 120/120 |
| B16 | 27/27 | 21/21 | 27/27 | 21/21 | 96/96 |

### Sorties 27–28 novembre (après corrections)

| Run | Nouveaux points | Cumul | Premier point repris | Motif du retour / batterie | Atterrissage / désarmement |
|---|---:|---|---|---|---|
| 202921_51949 | 0 (113 déjà validés, checkpoint dégradé) | 812 | — | `frame_sync_invalid` à 24 % (surcharge hôte causée par mes tests) | hors H 32,8 m / oui |
| 205752_107339 | 123 | 935 | B12/FAC1/E00/0.8125 | batterie 27,0 % ≤ 27,1 % | H 0,038 m / oui |
| 212207_117825 | 72 | 1 007 | B16/FAC2/E02 → B11/FAC3/E00 | batterie 25,0 % ≤ 25,6 % | H 0,025 m / oui |
| 214901_127954 | 43 | 1 050 | B11/FAC3/E00/0.9375 | sortie de plancher non récupérée (dérive hauteur PX4) | hors H 68,7 m / oui |
| 220649_158553 | 124 | 1 174 | B11/FAC1/E00/0.0625 | batterie 22,0 % ≤ 22,6 % (plancher récupéré en 3 s) | H 0,028 m / oui |
| 223143_169175 | 106 | 1 280 | B07/FAC1/E00/0.0556 | batterie 23,0 % ≤ 26,0 % | H 0,020 m / oui |
| 225612_179001 | 86 | 1 366 | B06/FAC1/E00/0.0625 | batterie 26,0 % ≤ 26,0 % | H 0,024 m / oui |
| 231953, 232149, 232333 | 0 | 1 366 | — | PX4 « gz_bridge timed out waiting for clock » ×3 (reprise auto 2/2 puis arrêt) | jamais armé, au sol sur H |
| 232932_221489 | 131 | 1 497 | — | batterie 24,0 % ; `frame_sync_invalid` au retour (swap épuisé) | hors H 25,2 m / oui |
| 20261128_011237_39618 | 131 | **1 628** | B10/FAC1/E00/0.0625 | tous les points terminés (batterie 26 %) | H 0,064 m / oui |

La recharge simulée et la reprise automatique au premier point sans photo valide ont été observées entre toutes les sorties réussies consécutives (205752→212207, 220649→223143→225612). Chaque photo est écrite dans le checkpoint pendant le vol (compteur vérifié en vol).

### Causes établies et corrections

1. **Recherche du retour (prévol 191852)** : plafond de 25 000 nœuds atteint avec frontière ouverte (pas épuisée). `safety/trajectory.py` : résultat structuré (found/exhausted/node_cap/deadline), budget de retour borné (200 000 nœuds), même planificateur au prévol et en vol. Rejeu : route trouvée (46 310 nœuds, 4 s, 7 segments contrôlés).
2. **Retour en vol (140126, 63 m)** : A* trop lent sur la carte vivante → repli historique contrôlé à la marge nominale → drone 1 mm dans l’enveloppe d’un toit → AUTO.LAND. `safety/obstacles.py` : élagage exact des voxels inclus dans un volume statique (décisions identiques testées, A* ~5× plus rapide) ; repli à marge de retour d’abord ; sortie d’enveloppe peu profonde vérifiée (`safety/recovery.py`).
3. **Plancher geofence** (214901) : l’estimation de hauteur PX4 (GPS) dérive de ±1,3 m ; l’évasion verticale visait seulement +0,55 m. Cible portée à plancher +1 m (mêmes contrôles) ; récupérée en 3 s ensuite.
4. **PX4 « timed out waiting for clock »** : gz_bridge n’attend que 10 s l’horloge après le spawn de la caméra de profondeur. Correctif idempotent (`patch_px4_workqueue_diagnostics.py`) : 120 s ; plus aucun échec ensuite. Une sortie non armée prouvée au sol est relancée automatiquement (≤ 2).
5. **Mémoire hôte** : le serveur Gazebo croît d’environ 300–430 MB/min (déjà présent le 26 nov.) ; en fin de sorties longues le swap s’épuisait pendant le retour (32,8 m et 25,2 m hors H). Retour anticipé quand mémoire disponible + swap < 2,5 Go (`host_memory_reserve`, compté comme retour planifié). La cause interne de la croissance Gazebo n’est pas identifiée (capture nuage de points et GPS écartées par mesure).
6. **Statuts** : run jamais armé → `return_result=not_attempted` ; retour planifié (batterie, budget, mémoire, points terminés) avec atterrissage H ≤ 0,5 m et désarmement → `succeeded` ; motif de prévol exact.
7. **Exécuteur** : faux négatifs de vivacité (lecture /proc vide) → mission relabellisée pendant un vol ; vivacité robuste + réadoption. Service systemd `appdrone-executor` : ajout `KillMode=process` (un redémarrage ne tue plus une campagne).
8. **Découpage** : estimation ×1,9 trop haute ; sorties ~155 points, arrêtées par la réserve batterie (22–27 %) ; réserve de retour live depuis la position.

### Incidents causés pendant la session (réparés)

- Le nettoyage a retiré `environment.glb`, que la revalidation hache : checkpoint réduit à 143 au début du run 202921. GLB recréés en liens physiques (85 runs, empreinte enregistrée vérifiée), checkpoint 812 restauré depuis sauvegarde automatique ; aucune photo perdue.
- Tests navigateur/backend lancés pendant un vol : surcharge (Chrome headless ~400 % CPU) et atterrissage hors H (202921). L’observateur Playwright interroge désormais l’API page fermée.

### Après redémarrage de la machine (28 nov.)

Docker Desktop a démarré les conteneurs avant que les dossiers WSL soient disponibles : montages vides (secret exécuteur, rosbags) → AppDrone « exécuteur hors ligne ». Correction : `cd AppDrone && docker compose up -d --no-deps --force-recreate api simulator-files`. Ce cas se reproduira à chaque redémarrage tant qu’une étape de démarrage ne recrée pas ces conteneurs.

Preuves : `docs/validation/saada_campaign_20261127_soir/` (journaux Playwright, captures, `sorties.jsonl`), `NOTE_TRAVAIL_20261127.md`, `NETTOYAGE_ROSBAGS_20261127.md`.

## Audit de l’application — 28 novembre 2026

Essais navigateur Playwright (formulaires et boutons visibles), sur la pile isolée `residia-e2e` (ports 8081/8001, base séparée, `FRONTEND_URL` isolé) pour les écritures, et sur l’application réelle (8080) pour les parcours Saada. `SMTP_HOST` est vide : aucun courriel réel n’est envoyé (les envois sont enregistrés `SMTP_NOT_CONFIGURED`). Preuves : `docs/validation/saada_app_audit_20261128/` et `saada_campaign_20261127_soir/`.

| Fonctionnalité | Test effectué | Résultat | Erreur corrigée | Preuve | Limite restante |
|---|---|---|---|---|---|
| Connexion / déconnexion / session | Formulaire visible, 4 comptes (admin, 2 clients, technicien), déconnexion | OK | Specs : boutons de rôle supprimés → formulaire | `application.spec.ts`, `business-v2.spec.ts` | Limite 10 connexions/15 min par compte : lancer les suites par lots |
| Espace client et technicien | Connexion client/technicien desktop et mobile | OK après correction | **Écran blanc après connexion (React #130)** : entrée de menu `reopens` sans icône (`Layout.tsx`) | `client-crash-probe.spec.ts` | — |
| Utilisateurs | Création technicien, modification, désactivation, connexion refusée côté serveur, réactivation | OK | — | `accounts-apartments.spec.ts` | — |
| Achat → activation → signalement photo → intervention → clôture | Parcours complet navigateur | OK | Environnement : liens d’activation pointaient vers 8080 | `application.spec.ts` | — |
| Résidences / bâtiments / zones / appartements | 18 pages admin sans erreur ; création/modification/suppression d’une résidence ; formulaire vide refusé ; double clic = 1 enregistrement | OK | — | `page-titles-probe`, `forms-notifications.spec.ts` | — |
| Client multi-appartements | Association de 2 appartements Saada (B02, B05) ; le client voit exactement ces 2 ; dissociation effective | OK | — | `accounts-apartments.spec.ts` | — |
| Droits côté serveur | Matrice API : admin, 2 clients, technicien, anonyme ; accès direct aux fiches, PDF de rapports, photos Saada | Aucune fuite | — | `e2e/access_matrix.py` | `/saada/tree` et `/action-center` filtrés par rôle (vérifié) |
| Inspections (listes par rôle) | `/app/inspections` client et technicien | OK après correction | **Client/technicien recevaient la page Saada admin vide** ; inspections manuelles admin déplacées vers « Inspections terrain » | `role-inspections-probe.spec.ts` | — |
| Planification Saada (résidence, bâtiment, appartement) | Sélection, calcul du plan, avis de portée réelle « Appartement à confirmer » | OK après correction | **Plan appartement B03-E01 en échec** : pas de connecteur de départ à la marge de retour (couloir étroit) → recherche élargie (≤ 8 cellules) et repli à la marge d’inspection | `saada-ui-flows.spec.ts` (`01-plan-appartements.png`) | — |
| Lancement / double clic / vols concurrents | Double clic : 1 seule requête ; 2e mission mise en file, jamais en vol simultané, annulable avant décollage | OK | Libellé « Annulée avant décollage » (au lieu de « Mission terminée ») | `saada-ui-flows.spec.ts` | Le 2e lancement est accepté en file (pas refusé) |
| Arrêt demandé | Bouton visible + confirmation ; retour au H 0,039 m, désarmé, 9 photos conservées | OK | Approche H bloquée en centrage par la dérive verticale PX4 → critère de stabilité accepte un drone centré légèrement bas | `saada-stop-active.spec.ts` (`02`, `03`) | Validé en test unitaire, à revoir au prochain vol |
| Exécuteur indisponible | Service arrêté : message « hors ligne », calcul de plan désactivé | OK | Après redémarrage machine : montages Docker vides → recréer `api` et `simulator-files` | `executor-offline.spec.ts` (`04`) | Recréation manuelle tant qu’aucune étape de démarrage ne le fait |
| Vue 3D / télémétrie | Position réelle et âge de la mesure pendant un vol | OK | — | `02-vol-suivi-3d.png` | Marqueur drone petit au zoom initial |
| Historique / progression / galerie / photo | 1 750 photos de campagne | OK après correction | **Galerie chargeait toutes les photos → `ERR_INSUFFICIENT_RESOURCES`, panneau de reprise absent** : chargement à la visibilité + pagination par 60 | `saada-outside-h-probe.spec.ts` | — |
| Reprise après atterrissage hors H / échec de démarrage | Actions visibles et vérifications serveur | OK | Bouton « Réessayer après échec avant armement » ; statuts « Aucun décollage » | `saada-campaign-sorties.spec.ts` | — |
| Anomalies | Affichage des candidats YOLO, photo, mission/run, lien inspection, attribution | OK | — | `anomalies-probe.spec.ts` (`05`) | Toutes « Appartement à confirmer » (pas de limites de logement) ; qualité YOLO hors périmètre |
| Rapports | Prévisualisation/publication PDF au client concerné, téléchargement | OK | — | `application.spec.ts` | Pas d’envoi de rapport par email dans l’application (rien à rediriger vers un destinataire de test) |
| Rendez-vous / techniciens / interventions | Rendez-vous confirmé, note privée, reprise client motivée, technicien zone commune | OK | — | `business-v2.spec.ts` | — |
| Notifications / journal | Liste, « Tout marquer comme lu » (29 → 0) ; journal sans erreur | OK | — | `forms-notifications.spec.ts` | — |
| Tests unitaires/API | Backend 48/53, simulateur navigation 293/298, analyse 31/32 | 5+5+1 échecs **antérieurs** (vérifiés sans mes changements) | — | — | Ces échecs anciens restent à traiter |

Le fine-tuning et la qualité YOLO restent hors périmètre ; une détection non résolue ne bloque plus la validation d’une sortie (run 011237 : 131/131 points, candidat non résolu).

## Correction — 28 novembre 2026 : 44 points sans preuve valide

L’affirmation « 1 628 / 1 628 points avec preuves valides » des sections précédentes est inexacte. Le checkpoint compte bien 1 628 clés dans `completed`, mais pour **44 points** la seule observation est listée dans `rejected_evidence` du même checkpoint :

- 36 points du run `full_inspection_20261125_165239_118789` : « exposure left the validated waypoint tolerance » (0,51 à 0,78 m) ;
- 8 points du run `full_inspection_20261120_190044_58549` : « stable coverage key mismatch ».

Répartition : B01/FAC1 E00–E03 (32), B01/FAC2 E03 (4), B05/FAC3 E00 (8). La vérification utilisée (`_checkpoint_proofs_valid`) contrôle l’existence et l’empreinte des fichiers, pas leur rejet ; elle ne détecte donc pas ce cas.

**Couverture réelle avec preuve valide : 1 584 / 1 628.** Le checkpoint n’a pas été modifié. Action nécessaire : retirer ces 44 clés de `completed` par une revalidation corrigée, puis les rephotographier par une sortie ciblée.

Les 1 584 photos valides sont regroupées dans `/home/amine/Project/DataSum` (une par point, `index.csv`, `metadata/`, `README.md` ; script : `Autonomous-Drone-Inspection/scripts/analysis/build_datasum.py`).

## Rectification — 28 novembre 2026 (audit) : 1 628 / 1 628 points avec preuve valide

La section « Correction : 44 points sans preuve valide » ci-dessus est **inexacte** et est remplacée par celle-ci. Les 44 photos listées dans `rejected_evidence` y ont été inscrites par d’anciennes vérifications : `commit()` ajoute les rejets de chaque sortie sans jamais les réévaluer. Le vérificateur actuel (`capture_evidence.verify_run`, tolérance de pose 0,3 m inchangée) les accepte toutes (36/36 et 8/8) ; leur erreur de pose est ≤ 0,204 m (médiane 0,094 m). L’ancien rejet venait du calcul de la position attendue, qui appliquait deux fois la rotation optique de la caméra.

- Couverture avec preuve valide selon le vérificateur actuel : **1 628 / 1 628**.
- Le checkpoint n’a pas été modifié (empreinte `a8eb8d6d…` inchangée).
- Correction du code : la revalidation remplace désormais `rejected_evidence` par le verdict courant et conserve les anciens dans `rejected_evidence_history` (vérifié sur une copie : 1 628 points, 0 rejet courant, 44 en historique, rien retiré).
- `DataSum` contient 1 628 photos ; les 44 sont signalées dans la colonne `checkpoint_history` de `index.csv`.

Détails : `AUDIT_GLOBAL_20261128.md`.
