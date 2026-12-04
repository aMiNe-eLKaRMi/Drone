# Rendu GLB et caméra au sol — 21 octobre 2026

## Diagnostic vérifié

- Le GLB original contient 13 547 429 triangles. La préparation précédente
  utilisait `gltfpack -si 0.03 -se 0.01` pour le visuel ET les collisions :
  seulement 691 023 triangles restaient dans le fichier affiché. Les textures
  de façade de 4096×4096 étaient réduites à 1024×1024 puis recompressées.
- Les normales et UV du bâtiment inspecté sont présentes, finies et valides.
  Les 29 textures sont embarquées dans le GLB ; aucun chemin externe manquant
  n'a été trouvé. Les transforms et l'échelle du modèle sont conservés.
- Deux nœuds GLB (`Plane`, `Plane.001`) ont exactement la même géométrie et la
  même pose, au niveau du terrain. Un troisième plan était affiché par le SDF.
  Ces surfaces coplanaires étaient susceptibles de produire du z-fighting.
- Certains matériaux noirs sont intentionnels dans le fichier source, notamment
  la chaussée. Ils ne doivent pas être remplacés arbitrairement par du blanc.
  Les matériaux de la copie haute fidélité sont identiques à l'original.
- Le lien `rgbd_camera_link` n'avait PAS de pose. La pose était écrite seulement
  sur le joint. La résolution avec **libsdformat14**, utilisé par Gazebo, donne :

  ```text
  Ancien lien caméra / base_link : 0 0 -0.24 0 0 0
  Lien corrigé / base_link       : 0.12 0.03 0.242 0 0 0
  ```

  Le décalage Z réel était donc erroné de **48,2 cm** par rapport au TF annoncé.
  La position du capteur, offset interne compris, est maintenant
  `(0.13233, 0, 0.26078)` dans `base_link`, conformément au TF.
  Référence : [sémantique des liens et joints SDFormat](https://sdformat.org/tutorials/specification/spec_model_kinematics/).
- Une intersection verticale des triangles originaux au point de départ (0,0)
  trouve des surfaces à Z=0, Z≈0,0365, Z≈0,1323 et un dessus de chaussée à
  **Z≈0,26558 m**. Une caméra placée près de l'origine du modèle pouvait donc
  être sous les surfaces visibles alors que les patins du drone reposaient ailleurs.
- L'offset de spawn n'était pas propagé au travers de la commande tmux.
- L'affichage complet et le capteur à 30 Hz avec 13,5 millions de triangles
  surchargeaient cette machine WSL (16 Go, Radeon 610M). L'interface et le serveur
  utilisaient chacun environ 5 Go. Le ralentissement provoquait aussi des pertes
  de heartbeat et un cache de paramètres MAVROS incomplet (334 au lieu de 981).

## Corrections

1. Le visuel conserve tous les sommets, normales, UV, indices et matériaux
   originaux. Textures jusqu'à 4096 pixels par défaut ; celles déjà dans la limite
   sont copiées sans recompression. Une image 8192 peut être conservée avec
   `TEXTURE_SIZE=8192`, moyennant plus de mémoire.
2. La simplification est réservée à un fichier de collisions séparé.
   `COLLISION_MESH_RATIO=0.03` ; l'ancien `MESH_RATIO` reste accepté pour cet usage.
3. La copie préparée retire uniquement le nœud de terrain strictement dupliqué.
   Le plan de secours SDF est invisible et placé à Z=-0,05 m. Le GLB original
   n'est pas modifié.
4. Une pose explicite du lien caméra relative à `base_link` corrige la hauteur
   et aligne géométrie Gazebo et TF. Clip near=0,1 m, far=19,1 m, FOV=1,204 rad
   et résolution 640×480 sont conservés. La cadence passe à **10 Hz simulés**
   pour préserver les détails sans bloquer le temps de simulation avec le rendu.
5. Pose de départ transmise explicitement à PX4 via tmux :
   `0,0,0.55,0,0,1.5707963267948966`, configurable par `PX4_GZ_MODEL_POSE`.
   La hauteur dégage la chaussée et le train d'atterrissage.
6. Le serveur Gazebo démarre avant l'interface, ce qui évite de bloquer la création
   du monde sur un handshake GUI. `HEADLESS=1` supprime uniquement l'interface ;
   les capteurs rendent toujours les images avec Ogre2.
7. Les topics RGB et profondeur n'ont pas d'ordre de livraison commun dans DDS.
   Le détecteur conserve une petite file de captures et associe la profondeur par
   horodatage, avec une attente bornée de cinq secondes pour les gros messages
   initiaux. L'état de vol et la fraîcheur sont vérifiés à l'arrivée du RGB ; le
   délai d'association ne transforme pas artificiellement ce RGB valide en image
   périmée. Un timeout est rejeté et acquitté avec un résultat vide.
8. Capture ET inférence utilisent le même filtre de validité. Par défaut :
   véhicule connecté, armé et en vol, couverture active, hauteur d'inspection
   ≥1 m au-dessus d'une référence sol mesurée, télémétrie récente, image récente,
   RGB/profondeur synchronisées, suffisamment de profondeur valide. Images plates,
   presque entièrement noires/blanches, profondeur invalide ou clipping proche
   sont refusés. Une frame refusée n'est jamais envoyée au backend YOLO.
   Si une image publiée est refusée par le détecteur, un résultat vide acquitte
   son traitement pour éviter de bloquer la fin de mission.
9. Le prévol mesure les cadences en tenant compte du temps simulé pour tous les
   flux, avec fenêtre réelle bornée et exigence de messages récents ; les contrôles
   de connexion, types et graphe ROS sont conservés.

## Vérifications

- **26 tests passent**, dont conservation caméra/TF, rejet au sol malgré un état
  de couverture actif, rejet du noir/blanc/uniforme, profondeur invalide/proche/
  lointaine, pose NaN, non-exécution de YOLO pour une frame rejetée, et régression
  détection/revisite/atterrissage.
- `rosbags/render_audit/geometry_validation.json` confirme **309 bufferViews** de
  géométrie identiques octet pour octet à l'original ; matériaux et transforms
  identiques ; albedo 4K de la façade identique ; seul `Plane.001` désactivé.
- Test négatif explicite conservé dans
  `rosbags/full_inspection_20261021_172825_17332/ground_test.log` et `yolo.log` :

  ```text
  [FRAME REJECTED] waypoint=-99: vehicle disconnected or disarmed
  [INFERENCE SKIPPED] vehicle disconnected or disarmed
  ```

- Vue réelle au sol conservée dans `rosbags/render_audit/ground_after.jpg` :
  façade et chaussée visibles avec horizon normal, sans caméra sous le terrain.
- Le journal Ogre2 confirme le renderer `D3D12 (AMD Radeon(TM) 610M)`.
- Les premiers essais ont été arrêtés désarmés : handshake GUI, pression mémoire,
  puis lenteur excessive du capteur à 30 Hz. Ils ne sont pas présentés comme des
  vols réussis. Une relance a également été nécessaire après modification du
  script shell pendant sa lecture ; ce défaut de méthode ne subsiste pas dans
  le fichier validé.

## Résultat du vol et de la relecture finale

Vol : `rosbags/full_inspection_20261021_173433_18261`.

- Couverture terminée, atterrissage et désarmement confirmés dans le rosbag.
- Quatre captures RGB-D validées pendant le vol ; aucune erreur critique en vol.
- MP4 : **562 images, toutes décodables**, 640×480. La planche
  `analysis/camera_color_image_raw_review.jpg` montre la façade avec les détails
  originaux, sans les anciens trous/triangles dus à la simplification agressive.
- Une première version du filtre d'inférence a révélé l'ordre de livraison DDS :
  les captures valides avaient été acquittées sans inférence faute de profondeur
  déjà disponible. Cette version n'est pas présentée comme une validation YOLO.
- Après correction de l'association, relecture ROS isolée des mêmes vraies captures
  avec le vrai backend YOLO : **4 inférences, 0 rejet, 0 exception, sortie 0**.
  Preuve : `replay_validation.json` et `replay_detection.log` dans le dossier du vol.
  YOLO n'a signalé aucun défaut sur ces quatre vues. Aucun défaut synthétique n'a
  été injecté dans cette vérification d'inférence.
- La dernière correction d'association a été validée par tests et relecture des
  messages réels, sans refaire un vol supplémentaire après ce changement.

## Commandes

```bash
# Rebuild limité au package d'inspection
docker exec uas_sim bash /home/uas/scripts/build_workspace.sh

# Tests isolés des topics de la mission
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; ROS_DOMAIN_ID=98 python3 -m pytest -q -p no:cacheprovider /home/uas/ros2_ws/src/uas_earthen_inspection/test'

# Qualité 4K sans doubler la scène en mémoire avec l'interface
HEADLESS=1 bash scripts/run_full_inspection.sh

# Interface optionnelle ; nécessite davantage de mémoire/GPU
HEADLESS=0 bash scripts/run_full_inspection.sh
```

Le filtre ne peut pas reconnaître universellement tout défaut de rendu à partir
seulement des pixels. Il bloque les états physiques et données invalides mesurables ;
la précision de YOLO sur de vrais défauts exige des images annotées.

## Fichiers de cette correction

- `gazebo_simulation/models/x500_depth/model.sdf`
- `gazebo_simulation/worlds/custom_inspection.sdf`
- `scripts/simulation/prepare_glb.py`
- `scripts/simulation/run_obstacle_flight.sh`
- `docker/launch_obstacle_stack.sh`
- `scripts/run_full_inspection.sh`
- `scripts/navigation/communication_preflight.py`
- `src/uas_earthen_inspection/uas_earthen_inspection/frame_validation.py` (nouveau)
- `src/uas_earthen_inspection/uas_earthen_inspection/per_waypoint_capture_node.py`
- `src/uas_earthen_inspection/uas_earthen_inspection/detection_node.py`
- `src/uas_earthen_inspection/config/inspection_params.yaml`
- `src/uas_earthen_inspection/package.xml`
- `src/uas_earthen_inspection/test/test_frame_validation.py` (nouveau)
- `src/uas_earthen_inspection/test/test_camera_model.py` (nouveau)
- `scripts/analysis/test_ground_frames.py` (nouveau, test manuel explicite)
- `scripts/analysis/replay_capture_validation.py` (nouveau, relecture isolée)
- `README.md` et ce rapport.
