# 3D Navigation Stack (A* + OctoMap)

This stack provides autonomous navigation for the drone in Gazebo.

## Geofence par environnement GLB

Le lanceur `bash scripts/run_full_inspection.sh` sélectionne la carte et charge
`config/environments/<nom_du_GLB>.yaml`. Une carte inconnue est refusée jusqu'à
la création de son profil. Les limites sont exprimées en mètres dans `odom`
(ENU), après application de `map_pose` et `world_to_odom` à la géométrie.

| Profil | X | Y | Z | Marge intérieure |
| --- | --- | --- | --- | --- |
| `custom_map` | −35 à 35 | −15 à 35 | 1 à 10 | 0,5 m |
| `moroccan_mini_city` | −40 à 40 | −5 à 76 | 2 à 24 | 2 m |
| `moroccan_mini_city_v2` | −25 à 25 | −25 à 25 | 2 à 20 | 2 m |

Ces limites sont celles des profils de simulation fournis. La zone de vol
retire la marge sur les six faces. Par exemple, la v2 autorise des consignes
de X/Y entre −23 et 23 m et de Z entre 4 et 18 m.

Le chargement refuse un décollage ou une couverture hors de cette zone, une
garde au sol insuffisante et des budgets de recherche invalides. Les objectifs
ponctuels hors limites sont corrigés vers la zone intérieure, puis vérifiés
avec les obstacles. Le suivi déclenche un retour à vitesse réduite à l'approche
des limites et utilise le mécanisme de secours configuré en cas d'échec.
Les poses de contrôle doivent être dans `odom` ; un autre repère nécessite
une transformation avant publication.

Pour un lancement ROS direct avec une carte GLB, fournir à la fois
`environment_config:=/chemin/profil.yaml` et `environment_glb:=/chemin/carte.glb`,
ainsi que les paramètres de décollage correspondants. Fournir seulement le GLB
est refusé pour éviter de désactiver les protections par omission.

Vérification locale sans ROS :

```bash
python3 scripts/navigation/environment_config.py \
  gazebo_simulation/worlds/environments/moroccan_mini_city_v2.glb \
  --validate 26.3 5.2 8
python3 -m unittest discover -s tests/navigation -v
```

Dans RViz, `/navigation/geofence` affiche les limites physiques en rouge et
la zone intérieure en vert ; `/navigation/validated_path` affiche le trajet validé.

### Gazebo se ferme sous WSL

Si le journal contient `D3D12: Removing Device` puis `Segmentation fault`,
le pilote graphique a échoué avant la réception des images. Le mode
`UAS_GZ_RENDERER=auto` choisit désormais llvmpipe sous WSL pour contourner ce
crash ; le rendu utilise le CPU et peut être plus lent. YOLO conserve CUDA.
Sur Linux natif, `auto` conserve le rendu GPU.

```bash
UAS_GZ_RENDERER=software bash scripts/run_full_inspection.sh
# Essai du rendu GPU après correction/mise à jour du pilote WSL :
UAS_GZ_RENDERER=gpu bash scripts/run_full_inspection.sh
```

L'attente caméra s'interrompt si le serveur meurt ou signale une erreur fatale.
Les journaux du serveur et de la fenêtre sont conservés dans le dossier du run
sous `gazebo.log` et `gazebo_gui.log`.

## How to Run
1. Start the simulation stack (with `obstacle_maze.sdf`).
2. Run the navigation script:
   ```bash
   ./scripts/navigation/run_navigation.sh
   ```
3. Send a goal:
   ```bash
   python3 scripts/navigation/send_goal.py 5.0 2.0 1.5
   ```

## Components
- **Planner**: A* algorithm discretized at 0.2m.
- **Follower**: Sends setpoints to MAVROS.
- **SLAM**: RTAB-Map for visual odom and OctoMap.

## Communication Gate

`navigation_launch.py` starts `communication_preflight.py` by default. It
publishes `/navigation/preflight_ok=true` only after validating the expected
ROS message types, publisher/subscriber counts, QoS compatibility, live
rates, timestamps, TF (`odom` to the camera), and a bounded non-empty
OctoMap. `path_follower.py` refuses to configure or arm until that latch is
true. Set `require_preflight:=false` only for isolated debugging.

For the obstacle maze, use the safe takeoff point at the clear origin rather
than the facade point inside the maze wall:

```bash
ros2 launch /home/uas/scripts/navigation/navigation_launch.py \
  has_depth:=true enable_coverage_planner:=false \
  takeoff_x:=0.0 takeoff_y:=0.0 takeoff_z:=2.0
```

The depth sanitizer preserves Gazebo's sensor frame. The TF bridge publishes
the matching `x500_depth_0/rgbd_camera_link/rgbd_camera` transform; clouds
must not be relabelled without transforming their coordinates.

Le lancement complet mesure la translation entre la position Gazebo et la
position locale MAVROS avant de lancer la navigation. Cette translation est
appliquée à la carte d'obstacles, au sol, à la geofence et aux points de mission
dans `rosbags/<run>/navigation_config.yaml` ; le profil source reste intact.
`frame_alignment.log` conserve la mesure. L'alignement exige un drone posé,
désarmé, avec des axes ENU cohérents et une télémétrie reçue.

Les arguments numériques de décollage sont explicitement convertis en `float`
par ROS launch, même si le profil contient `0`. Le repère MAVROS `map` est
accepté comme alias de `odom`, conformément à la transformation identité du
TF bridge. Une récupération vise 25 cm à l'intérieur de la zone sûre pour
permettre la confirmation malgré l'erreur de suivi. Un décollage raté ne peut
pas produire `MISSION_COMPLETE`.

Tests avec les dépendances ROS du conteneur actif :

```bash
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; python3 -m unittest discover -s /home/uas/inspection/tests/navigation -v'
```

Le profil `custom_map.yaml` sélectionne `rendering.renderer=gpu` : le rendu
logiciel de sa géométrie photogrammétrique complète ralentit les heartbeats PX4
et bloque le prévol. Les profils des villes sélectionnent aussi `gpu`.
`UAS_GZ_RENDERER=gpu|software|auto` reste prioritaire sur le profil.

Pour les inspections configurées, le TF de la caméra utilise la pose Gazebo
et la translation `world_to_odom` fixe du run. La pose MAVROS reste utilisée
pour le pilotage ; sa dérive ne déplace plus le terrain dans OctoMap. Le pont
transmet `/world/<world>/pose/info` vers `/gazebo/dynamic_pose`.
Sur WSL, la caméra RGB-D utilise la RTX tandis que la fenêtre Gazebo utilise
llvmpipe : cela évite la perte du périphérique D3D12 observée avec deux
contextes Ogre GPU simultanés. YOLO reste sur CUDA.

### Saada : retours, sorties et reprise

Le lancement `bash scripts/run_full_inspection.sh`, choix **4**, sélectionne
`residence_saada.yaml` et une campagne `all_exterior` : 16 bâtiments, 64 façades,
56 niveaux, inventaire de 224 appartements. Le plan courant contient 1 628 vues.
Le total de campagne, la sélection de sortie et les points restants sont affichés
séparément. Une sortie est dimensionnée par les trajets avec collisions, à
1 m/s, 15 s par exposition et réserve de retour. Le budget SITL par défaut est
600 s (`navigation.sortie_flight_budget_s` peut le préciser dans le profil).
Ce budget de planification ne constitue pas une autonomie mesurée. Le suiveur
retourne au H à l'épuisement de son budget ou au seuil batterie existant.

Les limites de test exigent explicitement :

```bash
SAADA_TEST_MODE=1 SORTIE_MAX_POINTS=2 CAMPAIGN_MAX_SORTIES=1 bash scripts/run_full_inspection.sh
```

Sans `SAADA_TEST_MODE=1`, ces deux limites d'environnement sont ignorées.
`MISSION_PROFILE=short` reste un test distinct de deux hauteurs. Une campagne
complète refuse les filtres de bâtiments/façades/altitudes sélectionnés du YAML.

Chaque sortie réutilise le planificateur et le suiveur. Après retour confirmé à
moins de 0,5 m du H, la simulation précédente est arrêtée puis PX4/Gazebo sont
relancés : la batterie simulée repart de l'état initial du SITL. Il s'agit d'une
réinitialisation de simulation, pas d'une recharge physique.

Les observations photographiées sont conservées même si le retour échoue.
Avant de les compter, la campagne vérifie le GLB, le JSON source, la configuration,
le plan, la pose à l'exposition, la référence du point et le décodage JPEG.
Les nouveaux JPEG possèdent un SHA256 dans leur sidecar. Le checkpoint est écrit
par remplacement atomique et fsync. Un échec de retour arrête la campagne après
sauvegarde ; une nouvelle invocation reprend les points non photographiés.
Les photos des anciens runs compatibles sont réauditées et récupérées.

Le checkpoint et le bilan sont dans `rosbags/saada_campaign_*/coverage_checkpoint.json`
et `exterior_coverage.json`. Le bilan distingue bâtiments complets, partiels,
non visités et vues inaccessibles. Une photographie de façade/niveau ne prouve
pas la propriété d'une fenêtre : les appartements restent à confirmer tant
qu'une association extérieure explicite n'est pas disponible. YOLO vide ne
bloque pas la photographie ni sa conservation.


Le retour Saada conserve le guidage physique OFFBOARD jusqu'à une approche basse
au H. Le centrage exige <0,10 m d'erreur XY, <0,08 m/s horizontal et <0,10 m/s
vertical pendant 2 s continues, puis une descente limitée à 0,20 m/s. La descente
suspend sa consigne verticale dès que le centrage est perdu. Le couloir H vérifie
la carte fraîche, les limites XY/hautes et les collisions chargées ; seule sa
traversée du plancher virtuel est autorisée dans un rayon de 0,40 m du H.
Le contrôle conserve la pose Gazebo et la conversion ENU mesurée avec freinage
sur la vitesse physique ; AUTO.LAND ne reçoit que les 0,35 m finaux après une
nouvelle stabilisation. Le seuil de succès final reste strictement <0,50 m.
HOME_APPROACH, HOME_HANDOFF et HOME_STATE journalisent l'arrivée, le transfert
et la descente. Le délai d'approche est borné à 180 s.

Les rapports séparent `inspection_result` de `return_result` ; un travail fini
peut être suivi de `landing_outside_H` avec l'erreur mesurée. `buildings_visited`
compte les bâtiments observés ; `buildings_inspected` et
`buildings_completely_covered` utilisent tout l'inventaire de campagne,
indépendamment du nombre de points choisis dans la sortie.
