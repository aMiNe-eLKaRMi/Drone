# État de pause — réparation navigation (2026-11-09)

## Protection et périmètre

- Dépôt source : `/home/amine/Project/Autonomous-Drone-Inspection`, HEAD `52131dbea2a1c779db734bef9404e17d2ceab302` au début de l’intervention. Les modifications locales suivies et non suivies sont conservées dans ce dépôt.
- Copie de travail isolée : `/home/amine/Project/adi_nav_repair_worktree`. Elle contient les changements candidats et les données des essais. Ne pas écraser ou resynchroniser cette copie depuis le dépôt original sans comparer les deux états.
- Sauvegardes préexistantes : `/tmp/adi-repair-20261109/local-changes.patch`, `/tmp/adi-repair-20261109/untracked-files.tar`, et checkpoint protégé `/tmp/adi-repair-20261109/protected/saada_campaign_d72376fbab3ef62a/` (`coverage_checkpoint.json`, `exterior_coverage.json`, `last_sortie.json`). Les paramètres PX4 et ULogs originaux sont archivés sous `rosbags/px4_reference_archive_20261109/`.
- État SITL candidat séparé dans le volume Docker `adi_nav_repair_px4_build`. Les résultats de simulation sont sous `adi_nav_repair_worktree/rosbags/`.

## Processus à la pause

Vérification effectuée le 2026-11-09 : aucun processus hôte correspondant à `run_full_inspection`, PX4, Gazebo, ROS launch ou `saada_sorties`. Dans `uas_sim_repair`, aucun processus PX4/Gazebo/ROS de mission et aucun tmux. Le conteneur candidat `uas_sim_repair` et le conteneur d’origine `uas_sim` sont démarrés mais inactifs. Aucune simulation n’était en cours; aucun processus n’a été tué. Les deux conteneurs ont été laissés tels quels.

## Changements candidats et preuves

- La copie candidate évite le relais `/navigation/vehicle_pose` qui perdait des poses physiques : `path_follower.py` consomme directement `/gazebo/dynamic_pose`; `gazebo_pose_bridge.py` conserve le temps d’acquisition et applique l’offset monde/odom configuré. Les observations du run `full_inspection_20261109_145314_13910` montraient 4001 poses Gazebo à intervalle maximal 0,024 s contre 2365 poses relayées et un trou de 0,356 s. Le synchroniseur rejetait à juste titre une interpolation dont le bracket dépassait 0,1 s. Aucun seuil de sécurité n’a été élargi.
- Suite navigation candidate : 190 tests réussis, 2 ignorés, 6 avertissements (10,52 s). Tests ciblés bridge/synchronisation : 17 réussis, 6 avertissements (0,26 s). Ce sont des tests logiciels, pas une validation de vol.
- `full_inspection_20261109_144609_9627` : Mini City, SPEED≈1, délai volontaire 240 s; 17/99 points, 17 captures valides, puis arrêt sur place et atterrissage hors H à 6,79 m. Échec, pas de retour validé.
- `full_inspection_20261109_145314_13910` : Mini City, avant le contournement du relais. Échec avant capture par `physical:acquisition_bracket_too_wide` alors qu’armé/OFFBOARD; repli en atterrissage. Run utilisé pour mesurer la perte d’échantillons.
- `full_inspection_20261109_150622_17681` : candidat avec pose directe, Mini City, SPEED moyen 0,99948. Le flux vérité terrain est arrivé avec intervalle maximal 0,024 s; PX4 pose 0,044 s; setpoint 0,068 s. Pas d’armement ni capture : prévol bloqué car `/points`, `/points_clean` et `/octomap_point_cloud_centers` ne publiaient pas de nuages utilisables. Résultat `PREFLIGHT_FAILED`, 0/99 points. La vidéo est immobile. Il faut diagnostiquer le bridge/source de nuage pendant une exécution active; ne pas assouplir le prévol.

## Prochaine étape

1. Démarrer une seule exécution candidate diagnostique, puis mesurer en direct le capteur Gazebo `/rgbd_camera/points`, le bridge ROS `/points`, les topics profondeur et les fréquences/QoS avant nettoyage. Comparer au run `144609` où le prévol a passé. Modifier uniquement la chaîne démontrée fautive, sans réduire les contrôles.
2. Relancer le scénario Mini City complet à SPEED=1 et ne continuer vers Saada que si les journaux confirment captures, retour au H et atterrissage <0,5 m.
3. Les scénarios minimal deux axes, départ décalé/orienté, deux points Saada, sortie Saada longue, reprise après retour et deuxième sortie de campagne restent à réaliser. Aucun vol complet réussi n’est établi à cette pause.

## Empreintes de la copie candidate au dernier état consigné

- HEAD de base : `52131dbea2a1c779db734bef9404e17d2ceab302`.
- `navigation_frames.py`: `fb0f3a0f13568489592e366373a74bd0a86258cb8638ce302c53db5eeaeba889`
- `path_follower.py`: `d5a83e8e4caf220c79eed10e7cf325bd77c4f5ad00bb7b41fec76080f570bc7f`
- `tf_bridge_node.py`: `242a8f4cf8b467a95eb6c9bda7223c1bfcd28a42f3987872a7e30566f3fce43c`
- `gazebo_pose_bridge.py`: `39716d55377ba6a4c6564a154a4a76ecbb44e4598bfa9b5cda1505d8928f85d5`

## Mise à jour de pause — 2026-11-09, après reprise

Cette section remplace l’état opérationnel et la prochaine étape ci-dessus. Le dépôt source et ses modifications locales n’ont pas été touchés par cette reprise; le code candidat et tous les nouveaux essais sont dans `/home/amine/Project/adi_nav_repair_worktree`. Les vols ont utilisé uniquement le conteneur `uas_sim_repair` monté sur cette copie et le volume SITL candidat `adi_nav_repair_px4_build`. Le conteneur `uas_sim` d’origine est resté arrêté (`Exited 127`).

### Modifications et vérifications depuis la reprise

- Dans le worktree candidat, `scripts/navigation/communication_preflight.py` journalise maintenant, pour chaque nuage requis, l’horodatage d’acquisition, l’âge ROS et l’âge de réception, le frame, la forme, le pas de point/ligne et la taille. Quand le prévol échoue, le diagnostic distingue `no_message_received` d’un message trop rare ou retardé. Ces ajouts ne changent pas le gate ni les seuils.
- Dans `scripts/run_full_inspection.sh`, le moniteur de ressources cible maintenant `uas_sim_repair` et une mesure Gazebo bornée de `/rgbd_camera/points` est enregistrée dans `gz_points_frequency.log` au démarrage. Empreintes présentes dans le candidat : `communication_preflight.py` `5fefb4534b44ee6272f72459b66c5f802720175762bca4b1b26c4d2078125d88`; `run_full_inspection.sh` `26702ec3e3fb36329912ec88eb2360bc30cdd9e15a3933cefa6e3ef9f0976179`. Les empreintes des deux fichiers dans le conteneur correspondaient avant le run.
- Vérifications logicielles effectuées sur ces changements : `bash -n scripts/run_full_inspection.sh`, `python3 -m py_compile scripts/navigation/communication_preflight.py`; la syntaxe de `gz topic --frequency` a été vérifiée. Aucun test unitaire n’a été exécuté depuis la reprise. Les tests précédents (190 réussis, 2 ignorés; tests ciblés 17 réussis) restent ceux consignés plus haut.

### Dernier essai

- `rosbags/full_inspection_20261109_164703_17214/`, Mini City V2, `SPEED=1`, conteneur `uas_sim_repair`; état du code monté vérifié. L’export est réussi. Le run est un échec de navigation avant armement : 0/99 points, 0 capture; après le refus d’armer le repli a atterri sur H à `1.28e-10 m` d’erreur horizontale. La simulation a été arrêtée par le nettoyage normal du script après confirmation d’atterrissage; rosbag, vidéo, ULog et journaux sont conservés dans ce dossier.
- La chaîne de nuage était active sur cet essai : publisher Gazebo `/rgbd_camera/points` `8.05 Hz` (plage d’intervalles `0.098–0.161 s` pendant la mesure); `/points` ROS `8.00 Hz`; `/points_clean` mesuré entre `6.39` et `7.20 Hz`; OctoMap environ `1.20 Hz`. Au passage du prévol (lignes 118–121 de `navigation.log`), `/points` avait un âge d’acquisition de `0.076 s`, `/points_clean` `1.936 s`, l’OctoMap `2.424 s`. Le prévol a donc réussi sur ce run; le défaut initial d’absence de nuages n’a pas été reproduit.
- Le premier blocage de navigation est `No valid local position; refusing to arm` (`navigation.log:167`). Le synchroniseur utilise `sim_now - acquisition_stamp` dans `FrameSynchronizer.add`; les messages de pose ont ensuite été rejetés par `physical:acquisition_age_out_of_bounds` et `px4:acquisition_age_out_of_bounds`. Exemple enregistré : acquisition PX4 `50.528 s`, `receipt_sim_s=49.852 s`, âge calculé `-0.676 s`; valeurs ultérieures `-0.460`, `-0.700`, `-0.436`, `-0.212 s`. Au démarrage, une pose Gazebo `43.540 s` a rencontré `receipt_sim_s=0`, preuve que l’horloge ROS n’était pas initialisée dans ce callback.
- L’audit du rosbag montre que `/gazebo/dynamic_pose` contenait pourtant `3283` messages avec écart maximal de stamps d’acquisition `0.024 s`; PX4 `/uas1/local_position/pose` en contenait `1955`, écart maximal `0.048 s`. En corrélant les stamps de ces flux à la dernière valeur `/clock` reçue dans le rosbag : acquisition moins `/clock` p50 `0.224 s`, p95 `0.696 s`, maximum `0.784 s` pour Gazebo; PX4 p50 `0.228 s`, p95 `0.692 s`, maximum `0.772 s`. Le défaut immédiat est donc une comparaison à une valeur ROS `/clock` en retard (et non une absence des messages source ni un reset PX4). L’origine du retard `/clock` dans ce run reste à isoler; aucune correction de synchronisation ou de politique de commande n’a été appliquée.
- `gz_points_frequency.log`, `resources.jsonl`, `navigation.log`, `bag/`, `analysis/`, `landing.log`, `run_status.json` et les captures existantes sont préservés. Le checkpoint protégé Saada sous `/tmp/adi-repair-20261109/protected/saada_campaign_d72376fbab3ef62a/` n’a pas été modifié.

### État des processus et reprise

- Vérification après le run : aucun `run_full_inspection`, `gz sim`, PX4, `ros2 launch`, `path_follower`, bridge ou tmux de mission actif sur l’hôte ou dans `uas_sim_repair`. `uas_sim_repair` est `Up` mais inactif; il est laissé démarré pour préserver l’état candidat. Aucun essai ne tourne.
- Prochaine étape : corréler le retard `/clock` avec l’horodatage monotone de la réception des horloges, la charge du bridge et les temps d’acquisition Gazebo/PX4 dans ce run; ajouter un test qui reproduit le retard sans altérer les stamps; corriger la vérification d’âge pour qu’elle distingue vrai retard d’acquisition et `/clock` livré en retard, tout en échouant de façon contrôlée si la correspondance d’horloges est inconnue. Puis refaire un unique essai court à `SPEED=1`, vérifier prévol, décollage stabilisé, captures et retour à H avant de relancer Mini City plus long. Saada et la campagne restent suspendus jusqu’à une sortie Mini City réussie.

## Mise à jour de pause — 2026-11-09 22:00 UTC

### État vérifié et périmètre

- Dépôt source : `/home/amine/Project/Autonomous-Drone-Inspection`, HEAD `52131db`; ses modifications suivies et non suivies sont toujours présentes. Worktree candidat : `/home/amine/Project/adi_nav_repair_worktree`, HEAD de base `52131db`; aucun reset, stash, rebase ou copie entre arbres n’a été effectué.
- Les essais ont utilisé `uas_sim_repair`, monté sur le worktree candidat (racine inspection, scripts, configurations et `rosbags`) et le volume SITL `adi_nav_repair_worktree_px4_build`. `uas_sim` reste arrêté (`Exited 127`). La vérification Docker finale n’a trouvé aucun processus de vol ou recorder actif; le tmux `clock_nav_load` est absent. `uas_sim_repair` est `Up`, mais inactif.
- Les acquisitions et checkpoints antérieurs n’ont pas été touchés. Les seules nouvelles sorties sont dans `adi_nav_repair_worktree/rosbags/clock_bridge_probe_20261109_213207/` et `adi_nav_repair_worktree/rosbags/clock_consumer_probe_20261109_214620/`.

### Vérifications de l’horloge

- La sonde sans nœuds de navigation, à `SPEED=1`, a comparé l’horloge native Gazebo et `/clock` ROS : 2 843 paires sur 15 s; différence Gazebo−ROS p50 `0 ms`, p95 `20 ms`, min `−92 ms`, max `+52 ms`. Réception native moins réception ROS : médiane `−0,238 ms`. Elle ne démontre pas de retard intrinsèque du bridge.
- Une sonde de poses séparée a mesuré 751 poses Gazebo et 422 poses PX4 : pose Gazebo contre horloge Gazebo, stamps identiques; pose PX4 moins `/clock` ROS, p50 `−4 ms`, p95 `+32 ms`, maximum `+40 ms`, minimum `−8 ms`.
- Test ROS du consommateur sous trafic, sans publication de préflight : `path_follower` a été lancé par ROS Launch avec `use_sim_time=true`, la configuration Mini City du run de référence, et `require_preflight=true`. Comme aucun nœud de préflight n’était présent, aucun armement n’était possible. Sur 30 lignes `[COMMAND]`, âge physique et PX4 p50 `28 ms`, p95 `32 ms`, maximum `36 ms`; skew de la paire p50/p95 `0`; aucun `[FRAME_REJECT]`; compteur de reset observé `9` (valeur de base). La transformation et ses petits pas ont été journalisés. Ce résultat est un diagnostic désarmé, pas une validation de navigation/vol.
- Pendant ce consommateur, les sondes passives ont relevé 4 303 paires d’horloge (écart native−ROS p50 `0 ms`, p95 `16 ms`, min `−100 ms`, max `32 ms`) et 1 575 observations de poses (Gazebo/native p50 `0 ms`, p95 `8 ms`, plage `−16…+28 ms`). Le retard d’environ `0,7 s` du run `full_inspection_20261109_164703_17214` n’a pas été reproduit.
- Le test ciblé `tests/navigation/test_simulation_clock.py` a réussi dans le conteneur candidat : `1 passed in 0.53s`. Il confirme que l’isolation existante du callback `/clock` empêche la famine quand le groupe de callbacks par défaut est bloqué; il ne reproduit pas le défaut intermittent du run.
- Un enregistrement curaté d’environ 30 s murales sous charge a aussi été fait dans `rosbags/clock_consumer_probe_20261109_214620/recorder_load_probe/`. `/clock` natif−ROS : 5 832 paires, p50 `0 ms`, p95 `40 ms`, min `−48 ms`, max `76 ms`. Le rosbag contient `111 028` messages, durée enregistrée `275,016 s`, mais occupe `44 Go`. Le recorder a reçu SIGINT et écrit `metadata.yaml`; le fichier DB3 est conservé. Il reste environ `845 Go` libres dans le volume de travail.

### Lancements diagnostiques non probants et résultats sauvegardés

- Une première exécution directe de `path_follower.py` n’a pas hérité des arguments ROS et a remplacé `PYTHONPATH`; elle a échoué à importer `geometry_msgs`. Une tentative ROS Launch suivante a échoué car le chemin GLB absolu du YAML d’archive ne correspondait pas au montage du conteneur. Ces deux tentatives n’ont pas armé. Elles sont conservées dans `path_follower.log` et `path_follower_roslaunch.log`.
- La sonde ROS Launch corrigée charge une copie de configuration locale pointant vers `/home/uas/inspection/gazebo_simulation/worlds/environments/moroccan_mini_city_v2.glb`; le YAML d’origine n’a pas été modifié. Aucun fichier de commande de vol ni seuil de sécurité n’a été changé durant cette reprise.
- Sonde clock sans navigation : `clock_comparison.jsonl`, `pose_clock_domains.jsonl`, ULog et logs sous `clock_bridge_probe_20261109_213207/`.
- Sonde consommateur : `clock_roslaunch.jsonl`, `clock_roslaunch2.jsonl`, `pose_roslaunch2.jsonl`, `path_follower_roslaunch.log`, `recorder.log`, et le rosbag ci-dessus sous `clock_consumer_probe_20261109_214620/`.
- Arrêt final : `scripts/simulation/stop_simulation.sh` avec `UAS_SIM_CONTAINER=uas_sim_repair` et `UAS_OBSTACLE_TMUX_SESSION=clock_nav_load`; il a confirmé `simulation runtime clean`. Aucun vol, capture de mission, checkpoint ou essai d’atterrissage n’a été effectué.

### Conclusion et prochaine étape

La cause du retard de `/clock` dans le run fautif n’est pas confirmée. Les preuves actuelles réfutent un retard constant du bridge et montrent que le synchroniseur et le consommateur correctement lancés fonctionnent avec des âges de quelques dizaines de millisecondes. Le recorder curaté seul n’a pas reproduit un retard de `0,7 s`; l’écart de charge restant est le lancement complet (planificateur, SLAM, profondeur/OctoMap, captures et enregistrement vidéo) ou une remise à zéro/ordonnancement propre à l’essai initial.

À la reprise : conserver et inspecter le bag de `44 Go` sans le réécrire; lancer une seule scène diagnostique avec le graphe complet, mais rendre le préflight volontairement bloquant/non publiant, puis mesurer en même temps `/clock` natif, réception ROS monotone, `/clock` local du consommateur, poses, temps de callback et charge recorder. N’appliquer aucune tolérance plus large ni changement de commande avant reproduction et localisation du retard. Après correction prouvée, reprendre les validations à `SPEED=1` depuis un prévol désarmé, puis vol court, Mini City, Saada et campagne; aucun retour au H ni sortie complète n’est validé à cette pause.
