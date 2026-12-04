# Correction détection → revisite → atterrissage — 21 octobre 2026

## Résultat et limites

Le crash `ObjectHypothesisWithPose.score` est corrigé. Un vol normal et un vol
avec injection SITL explicite ont terminé avec atterrissage/désarmement, sans
crash critique pendant la mission. Les vidéos sont décodables intégralement.

Les hypothèses `TEST_*` du second vol réussi sont synthétiques. Elles testent
le consommateur ROS, la géométrie à partir de profondeur réelle, A*, la navigation
et la terminaison. Elles ne constituent pas une détection YOLO ni une preuve
de précision du modèle. YOLO a analysé quatre captures sans défaut dans chacun
des deux vols réussis. La détection d'une vraie fissure reste à valider avec
un défaut réel visible et annoté dans la carte.

## Causes exactes

1. Les interfaces réellement inspectées dans `uas/sim_stack:latest` montrent que
   `vision_msgs/msg/ObjectHypothesisWithPose` contient `hypothesis` et `pose`.
   `ObjectHypothesis` contient `string class_id` et `float64 score`.
   Le producteur écrivait correctement `result.hypothesis.score`, tandis que
   le générateur de revisite lisait `result.score`, d'où le crash dès la première
   détection non vide.
2. Le générateur n'avait pas de limite sur la surface des boîtes. La lecture du
   score plantait avant même le filtrage existant. La bande d'ambiguïté arrêtait
   également les bonnes détections au-dessus de 0,70.
3. La projection utilisait la pose actuelle du drone après inférence, des
   intrinsèques fixes, un signe incorrect pour l'axe optique droit, et une portée
   fictive de 3 m en cas de profondeur invalide. Le calcul de standoff supposait
   toujours une façade orientée +Y.
4. Le suiveur remplaçait le yaw d'inspection par le cap vers la fin du chemin.
   La façade supposée à Y=5 m n'était pas le bâtiment réel du GLB. Le relevé des
   meshes, après la transformation du monde, place la face avant proche à
   Y≈11,728 m. Le modèle RGB-D PX4 est fixe, orienté vers +X du drone, sans gimbal.
   Le décalage réel du capteur est (0,13233 ; 0 ; 0,26078) dans `base_link`, ce qui
   correspond au TF existant.
5. Le suiveur déclarait toutes les étapes terminées juste après la couverture,
   avant que le planificateur ait consommé les revisites. Les états répétés
   pouvaient vider plusieurs entrées de queue. Le chemin de revisite pouvait
   être tronqué à l'horizon de 2 m sans conserver une replanification active.
6. Aucune phase normale de descente n'existait : le script arrêtait Gazebo après
   une attente en stationnaire. Le suiveur réimposait OFFBOARD pendant le vol,
   ce qui devait être désactivé explicitement pendant AUTO.LAND.
7. IMU, GPS, batterie et état d'atterrissage existaient, mais ne figuraient pas
   dans la liste de topics du rosbag.
8. Le premier nouvel essai a révélé un heartbeat PX4 à environ 0,28 Hz réel :
   le temps de Gazebo est ralenti par le rendu du GLB. La vérification prévol
   utilisait un seuil fixe de 0,50 Hz et une fenêtre réelle trop courte.
9. À la fermeture, le nettoyage envoyait SIGINT à `ros2 launch` ET à ses enfants.
   Le lanceur retransmettait donc un second signal, interrompant les destructions
   Python. Certains nœuds appelaient aussi `rclpy.shutdown()` après fermeture
   du contexte.

## Changements

- Accesseurs communs pour les structures imbriquées et plates : score manquant,
  non numérique, NaN, infini ou hors [0,1] rejeté sans AttributeError.
- Filtrage configurable : `confidence_threshold: 0.50`,
  `max_bbox_area_ratio: 0.85`, bande `[0.50, 1.0]`.
- Intrinsèques reçus de CameraInfo ; profondeur synchronisée (tolérance 0,15 s),
  médiane locale, prise en charge des profondeurs en mm ; rejet sans profondeur.
- Transformation optique RDF → capteur FLU → `odom` au temps de capture avec TF,
  incluant translation, roll et pitch. Standoff dans la direction de la cible,
  yaw vers le défaut, contrôle des limites de vol.
- Accusé de traitement par capture, état de queue du planificateur et attente
  de cinq secondes stables avant atterrissage. Une erreur critique dans YOLO
  ou la navigation fait échouer le run et déclenche la récupération.
- Queue FIFO avec états dédupliqués et chemin complet de revisite ; conservation
  du yaw fourni par les planificateurs. Les captures sont limitées à la couverture
  pour éviter une boucle de revisites déclenchées par leurs propres captures.
- Parcours du GLB : façade Y=11,728 m, centre paramétrique `wall_y=11.978`,
  position nominale drone Y=9,228 m. Inspection à partir de Z=2 m ; vitesse
  horizontale limitée à 1,5 m/s et inclinaison à 15° pour ce mode d'inspection.
- AUTO.LAND, confirmation ExtendedState au sol, désarmement automatique PX4 ou
  demande de désarmement uniquement au sol. Le script attend la confirmation
  avant d'arrêter rosbag et simulation. En cas d'échec de cette confirmation,
  Gazebo/PX4 restent actifs et le run est déclaré en erreur.
- Vérification réelle `ros2 topic list -t` et `ros2 topic hz`, enregistrement des
  capteurs, états de mission, queue, cibles et captures RGB-D éparses.
- Validation automatique du rosbag, des erreurs avant fermeture et du décodage
  complet MP4 ; création de `validation.json` et d'une planche vidéo.
- Prévol : fenêtre bornée adaptée au facteur de temps Gazebo pour le heartbeat,
  en conservant contrôle de fraîcheur, connexion PX4 et vérifications du graphe.
- Fermeture : un seul SIGINT via le lanceur pour ses enfants ; gestion des
  interruptions et du contexte ROS déjà fermé.

## Fichiers modifiés ou ajoutés pour cette correction

Python ROS :
- `src/uas_earthen_inspection/uas_earthen_inspection/detection_utils.py` (nouveau)
- `src/uas_earthen_inspection/uas_earthen_inspection/detection_node.py`
- `src/uas_earthen_inspection/uas_earthen_inspection/revisit_waypoint_generator.py`
- `src/uas_earthen_inspection/uas_earthen_inspection/per_waypoint_capture_node.py`
- `src/uas_earthen_inspection/uas_earthen_inspection/waypoint_reached_node.py`
- `src/uas_earthen_inspection/config/inspection_params.yaml`
- `src/uas_earthen_inspection/launch/inspection_pipeline.launch.py`
- `src/uas_earthen_inspection/package.xml` (dépendance tf2_ros)

Navigation et orchestration :
- `scripts/navigation/path_follower.py`
- `scripts/navigation/planner_3d.py`
- `scripts/navigation/navigation_launch.py`
- `scripts/navigation/communication_preflight.py`
- `scripts/navigation/tf_bridge_node.py` (fermeture)
- `scripts/navigation/depth_cloud_sanitizer.py` (fermeture)
- `scripts/navigation/coverage_planner.py` (fermeture)
- `scripts/navigation/land_and_wait.py` (nouveau)
- `scripts/run_full_inspection.sh`
- `scripts/simulation/cleanup_runtime.sh`

Vérification et documentation :
- `scripts/simulation/survey_glb.py` (nouveau)
- `scripts/analysis/audit_sensor_topics.py` (nouveau)
- `scripts/analysis/validate_inspection_run.py` (nouveau)
- `scripts/analysis/test_live_revisit.py` (nouveau, injection explicite, jamais lancée automatiquement)
- `scripts/analysis/test_clean_shutdown.sh` (nouveau, test isolé de fermeture)
- `src/uas_earthen_inspection/test/test_revisit_pipeline.py` (nouveau)
- `README.md`
- ce rapport.

La rotation du monde GLB corrigée dans l'échange précédent a été conservée.
Les autres modifications déjà présentes dans le dépôt n'ont pas été annulées.

## Commandes de rebuild et de test utilisées

```bash
docker exec uas_sim bash /home/uas/scripts/build_workspace.sh
```

Ce script source `/opt/ros/humble/setup.bash`, puis exécute uniquement :

```bash
cd /home/uas/ros2_ws
colcon build --symlink-install --packages-select uas_earthen_inspection
source install/setup.bash
```

Tests sur domaine ROS isolé de la mission :

```bash
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; ROS_DOMAIN_ID=98 python3 -m pytest -q -p no:cacheprovider /home/uas/ros2_ws/src/uas_earthen_inspection/test/test_revisit_pipeline.py'
bash -n scripts/run_full_inspection.sh
bash -n scripts/simulation/cleanup_runtime.sh
python3 -m compileall -q scripts/navigation scripts/analysis src/uas_earthen_inspection
git diff --check
```

Vols et injection contrôlée pendant le troisième essai :

```bash
bash scripts/run_full_inspection.sh
# Dans un autre terminal, uniquement pour le test explicite :
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/analysis/test_live_revisit.py'
```

L'injection attend un drone devant la façade et utilise les vrais messages
RGB-D synchronisés. Elle publie TEST_LOW (0,25), TEST_OVERSIZED (0,73, boîte
639×473) et TEST_ACCEPTED (0,73, boîte 80×80). Le test est identifié dans
`test_injection.log` et dans le rosbag ; il ne modifie pas le modèle YOLO.

Analyse automatique, également appelée par le script complet :

```bash
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/analysis/validate_inspection_run.py /home/uas/rosbags/full_inspection_20261021_162310_7336'
rg -n 'ERROR|WARN|Traceback|AttributeError|REVISIT|DETECTION|confidence|Landing|disarm|MISSION' rosbags/full_inspection_20261021_162310_7336/*.log
```

## Résultats observés

| Exécution | Résultat |
|---|---|
| `full_inspection_20261021_161511_5010` | Prévol bloqué par le seuil de heartbeat ; essai interrompu désarmé au sol. Vidéo statique rejetée par le validateur. Cause corrigée avant la relance. |
| `full_inspection_20261021_161921_6080` | Sortie 0. Couverture + quatre inférences YOLO sans défaut, atterrissage et désarmement confirmés. Aucun crash pendant la mission. MP4 : 1 818/1 818 images, ~141,8 s. |
| `full_inspection_20261021_162310_7336` | Sortie 0. Deux rejets de test et une acceptation ; une cible publiée, un chemin A*, une revisite atteinte, puis atterrissage/désarmement. MP4 : 2 065/2 065 images, ~163,1 s. |

Le troisième run enregistre les transitions :

```text
COVERAGE_ACTIVE → COVERAGE_DONE → REVISIT_ACTIVE
→ REVISIT_LEG_DONE → LANDING → MISSION_COMPLETE
```

Cible générée : environ **(-3,88 ; 10,92 ; 2,54) m** dans `odom`.
Le chemin A* atteint la cellule de résolution 0,2 m **(-3,8 ; 11,0 ; 2,6)**,
avec la tolérance de suivi de 0,2 m. Le journal confirme `[REVISIT] Target reached`.

Troisième rosbag : 3 406 messages IMU, 3 407 GPS, 34 batterie, 350 ExtendedState,
quatre captures RGB, cinq profondeurs capturées (dont une injection de test),
cinq accusés de traitement, une cible de revisite et un chemin A*.
État final : `landed_state=1` (au sol), `armed=false`, `connected=true`.
Les images de la façade sont visibles dans la planche vidéo du run ; la caméra
reste fixe et le mouvement est plus doux avec les limites PX4 appliquées.

**Tests de régression : 10 réussis.** Vérifications syntaxiques et diff : OK.

Test séparé du dernier correctif de fermeture : **cinq nœuds arrêtés proprement**,
aucun `Traceback`, `RCLError` ou `process has died`. Journal conservé dans
`rosbags/shutdown_validation/shutdown.log`. Aucun Gazebo ni armement dans ce test.
Commande reproductible :

```bash
docker run --rm --network none \
  -v "$PWD/scripts:/home/uas/scripts:ro" \
  -v "$PWD/rosbags/shutdown_validation:/evidence" \
  --entrypoint bash uas/sim_stack:latest \
  /home/uas/scripts/analysis/test_clean_shutdown.sh
```

## Points restant à valider

- Une vraie fissure produisant une bonne détection YOLO : les deux vols naturels
  de couverture n'ont produit aucun défaut. La revisite positive a été validée
  avec une hypothèse synthétique explicitement marquée, pas avec un vrai défaut.
- Des avertissements initiaux de TF et des rejets de fermeture de boucle RTAB-Map
  pour manque de caractéristiques subsistent ; ils n'ont pas interrompu les vols.
- Le GLB simplifié est une carte de simulation : textures et géométrie ne prouvent
  pas la fidélité nécessaire à une évaluation scientifique des petits défauts.
- Les deux vols réussis précèdent le dernier correctif de double SIGINT ; les
  traces de fermeture de ces fichiers historiques restent conservées. Le correctif
  de fermeture fait l'objet d'un test isolé séparé, sans vol.
