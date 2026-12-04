# Saada : caméra et rendu — 6 novembre 2026

## État de validation

Corrections appliquées dans le dépôt ; validation physique et visuelle **bloquée**.
Aucune capture avant/après, mesure de débit/latence en simulation ou vidéo nouvelle
n'a pu être produite. Les deux captures évoquées dans la demande ne sont pas
présentes dans la conversation. Ne pas interpréter les valeurs proposées comme
un résultat de benchmark.

L'hôte inspecté est Fedora Linux 44 WSL2, noyau 6.18.54.1, 24 CPU visibles,
environ 15 Gio RAM et 4 Gio swap. Cgroup hôte : `cpu.max=max 100000`,
`memory.max=max`. Aucun quota CPU/RAM n'est défini pour `sim_stack` dans Compose.
Les quotas Docker effectifs restent inconnus : accès à `/var/run/docker.sock`
refusé. `nvidia-smi` échoue : `GPU access blocked by the operating system`.
Ni Gazebo, ni glxinfo, ni ROS ne sont disponibles sur l'hôte d'exécution.
La présence de CUDA dans les anciens logs ne valide donc aucun rendu actuel.
Voir `resources_access.jsonl` pour les résultats bruts (y compris les erreurs).

`C:\Users\elkarmi\.wslconfig` n'est pas présent au chemin monté inspecté.
Aucune modification WSL/Windows ou de quota proposée sans mesure de pression
mémoire ; 13 Gio environ étaient disponibles. Réversion : sans objet, aucun
réglage système changé. Ne pas attribuer toute la RAM Windows ou toute la VRAM
à Gazebo ; mesurer aussi les pics pendant le chargement du GLB et YOLO.

## Chaîne réellement chargée

`run_full_inspection.sh` résout `config/environments/residence_saada.yaml`,
copie le GLB dans le dossier d'exécution et produit un profil effectif. Le visuel
chargé est le cache `custom_map_<sha256>_quality_v4_<taille_texture>.glb`, après
`prepare_glb.py --deduplicate-ground --deduplicate-identical --orient-roads-up`.
La collision est séparée (`static_boxes` pour cette configuration).
`prepare_world.py` produit `custom_inspection_runtime.sdf` depuis
`gazebo_simulation/worlds/custom_inspection.sdf`. Le système Sensors utilise
**Ogre2**. Le modèle `x500_depth/model.sdf` est copié dans le volume PX4 avant
Gazebo ; le nouveau script configure cette copie, sans modifier le modèle source.

Capteur : `rgbd_camera_link/sensor[@name='rgbd_camera']`, type `rgbd_camera`, topic
Gazebo racine `rgbd_camera` ; le bridge découvre les sous-topics réels, enregistrés
dans son log. RGB -> `/camera/color/image_raw`, calibration ->
`/camera/color/camera_info`, profondeur -> `/camera/depth/image_raw`.
Le pipeline capture ce RGB vers `/inspection/captured_frame` pour YOLO.
L'export MP4 lit explicitement `/camera/color/image_raw` dans le bag.

La GUI reste logicielle par défaut pour conserver la protection existante contre
la perte de contexte D3D12 sous WSL. La sélection GUI GPU fonctionne désormais
indépendamment du choix serveur (elle héritait auparavant du rendu logiciel du
serveur dans ce cas). Ce choix n'est pas une détection matérielle. Le diagnostic
`server_glxinfo.log`, si glxinfo est installé, décrit un contexte auxiliaire ;
confirmer le périphérique actif dans les logs Ogre/Gazebo, séparément pour la GUI
et le serveur. Les logs sont récupérés en fin d'exécution ; un log Ogre partagé
ne suffit pas à attribuer avec certitude un périphérique aux deux processus.

## Profils proposés, à mesurer

| Paramètre | Référence | Inspection fluide | Inspection qualité | Exploration |
|---|---:|---:|---:|---:|
| HFOV | 1,204 rad (~69°) | 75° | 75° | 100° |
| RGB-D | 640×480 | 1280×720 | 1920×1080 | selon fluide/qualité |
| Hz capteur simulés | 10 | 8 | 5 | 8 / 5 |
| Clipping RGB proche / loin | 0,1 / 19,1 m | 0,1 / 150 m | identique | identique |
| Clipping profondeur loin | 19,1 m | 19,1 m | 19,1 m | 19,1 m |
| Taille entrée YOLO | 640 | 640 | 1280 | selon fluide/qualité |
| Recul nominal Saada | 4 m | 4 m | 4 m | 9,7 m |
| Altitude d'observation Saada | 4,5 m | 4,5 m | 4,5 m | 6,5 m |

Les cadences YOLO et enregistrement ne sont pas celles du capteur : YOLO reste
**déclenché aux points d'observation**, avec contrôle explicite et appariement
RGB-depth. Aucun abandon de requête d'inspection n'a été ajouté. Le bag garde
chaque image reçue, et l'export existant garde sa logique temporelle. Ne pas
réduire aveuglément le flux enregistré avant d'avoir mesuré ses pertes et son
coût disque. Une image 1080p à 5 Hz charge aussi profondeur et nuage ; cela peut
coûter davantage que 720p à 8 Hz. Ces réglages ne garantissent pas la fluidité.

Calibration attendue : `fx=fy=width/(2*tan(HFOV/2))`, centre à la moitié des
dimensions. Elle est dérivée par Gazebo du même capteur RGB-D ; aucune rotation,
translation, masse ou TF n'est modifiée. Au démarrage, `probe_rgb.py` vérifie la
CameraInfo publiée et les dimensions, sauvegarde un RGB réel puis bloque en cas
d'incohérence. La profondeur conserve une portée raisonnable pour l'inspection ;
les façades éloignées visibles en RGB ne deviennent pas des mesures depth valides.

## Cadrage, coupure, liserés et lumière

À 4 m, le champ initial couvre seulement ~5,5 m horizontalement. Le bâtiment B000
fait environ 16,68 m de large et 12,23 m de façade ; ses détails montent à 12,94 m.
Le cadrage partiel est donc attendu. Le clipping initial à 19,1 m peut également
couper des bâtiments arrière. Ce sont deux causes possibles distinctes ; leur
responsabilité dans la capture signalée reste à tester à pose fixe.

Le point exploration calculé est environ `(-35.976,-27.442,6.5)` dans le repère
initial, regard horizontal orienté par le planificateur vers la façade arrière
(yaw proche de -pi/2). Le recul et l'altitude changent la vraie observation du
drone, pas la caméra libre. La largeur théorique à 9,7 m est ~23,1 m et la hauteur
~13 m : marge latérale pour la rue. Le contrôle de route existant accepte cette
vue sans élargir le géorepérage ni désactiver les collisions. Voir
`exploration_preflight.json`. Le décollage garde sa pose, son altitude et ses
protections ; cela ne remplace pas un test PX4 de décollage.

En inspection 75°/4 m : champ ~6,14 m ; environ 208 pixels/m en 720p et
313 pixels/m en 1080p avant redimensionnement YOLO, contre ~116 auparavant.
La lisibilité des cinq classes doit encore être évaluée sur les pixels réels,
notamment après l'entrée YOLO 640 en mode fluide. Le mode exploration sert au
contexte ; ne pas en déduire une capacité de détection de fissures fines.

Le GLB contient 523 matériaux et 174 images, dont `Chaux_preview.*` texturés,
ainsi que des géométries `Facade_*` et `Doublage_*` dont certaines bornes sont
identiques. Cela justifie de vérifier matériaux et superpositions, mais ne prouve
pas la cause des liserés. La déduplication stricte existante conserve UV, normales,
matériaux et transformations et n'élimine que les copies identiques. Aucune
suppression supplémentaire ni retouche de texture n'a été faite sans preuve.
**Liserés : correction non confirmée. Coupure : correction non confirmée.**

Le profil nouveau applique un remplissage ambiant plus neutre
`0.55 0.52 0.48` au lieu de `0.45 0.40 0.32`, conserve soleil et ombres,
et demande explicitement AA=4 dans la caméra. AA=4 est aussi la valeur par défaut
SDFormat : son efficacité dans le RGB-D Ogre2 reste à tester, ce n'est pas une
amélioration mesurée. Aucun modèle, métadonnée Résidia, passage ou collision
n'est déplacé. L'absence du quadrillage apportée par les modifications locales
est conservée.

## Commandes de lancement

Depuis `/home/amine/Project/Autonomous-Drone-Inspection` :

```bash
# Inspection fluide (défaut)
CAMERA_PROFILE=inspection PERFORMANCE_PROFILE=fluide bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb

# Inspection qualité 1080p
CAMERA_PROFILE=inspection PERFORMANCE_PROFILE=qualite bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb

# Cadrage large réel et nouvelle position d'observation
CAMERA_PROFILE=exploration PERFORMANCE_PROFILE=fluide bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb

# Référence caméra et éclairage antérieurs pour comparaison (collision locale conservée)
CAMERA_PROFILE=reference PERFORMANCE_PROFILE=fluide bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb

# Mission courte, avec arrêt/atterrissage et export existants
MISSION_TIMEOUT=90 CAMERA_PROFILE=inspection PERFORMANCE_PROFILE=fluide bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Un timeout de mission reste un résultat partiel (code 124), même avec un MP4
exporté. Ne pas utiliser la capture au sol `startup_rgb/rgb.png` comme preuve de
cadrage d'inspection. Le profil de référence permet la comparaison visuelle mais
sa profondeur explicitement configurée n'est pas une reconstruction binaire de
l'ancien lancement.

## Mesures et captures restant à exécuter

Sur une instance de simulation accessible, sourcer ROS puis utiliser :

```bash
# Remplacer RUN par le nom réel du dossier full_inspection_...
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/analysis/probe_rgb.py /home/uas/rosbags/RUN/probe --settings /home/uas/rosbags/RUN/camera_profile.json --duration 30'
```

Le probe écrit RGB PNG, pose disponible à la capture, calibration, débit reçu en
temps réel, estimation des expositions manquantes à partir des stamps simulation,
et latence YOLO médiane/max si des inférences sont effectivement reçues.
Les écarts de stamps incluent les pauses capteur : ils ne constituent pas un
compteur exact de pertes DDS. Une pose absente est explicitement `null`.
`resources.jsonl` du lancement contient RTF Gazebo, CPU/RAM Docker et GPU/VRAM
NVIDIA si accessibles. Les timings détaillés YOLO sont déjà dans `yolo.log`.

Comparer des fenêtres de même durée, sur la même scène et pose stable : simulation
seule, puis YOLO avec les mêmes demandes de capture, puis YOLO+bag. Les mesures
avant/après de ces trois scénarios restent **non disponibles**. Contrôler la charge
au chargement et en régime établi, et la contention avec la GUI séparément.

Pour les images, figer une pose d'observation et ses extrinsèques, capturer
référence puis inspection à cette même pose et vérifier les JSON de pose ;
ensuite capturer exploration à son nouveau point. Comparer aussi le rendu GLB
avec le script Blender existant `compare_residence_blender.py`, en adaptant
explicitement résolution, HFOV et clipping au profil : ses valeurs par défaut
correspondent à l'ancienne caméra. Aucun de ces rendus n'a été effectué ici.

## Tests effectués et blocages

- Syntaxe Bash des trois scripts de lancement : OK ; syntaxe Python : OK.
- Tests caméra : 4 OK ; tests runtime Saada : 5 OK.
- Contrôle du point exploration et de sa route : 1 route valide, aucune vue indisponible.
- Suite navigation via unittest : voir `tests.txt`. Deux modules exclus faute de
  dépendances sur l'hôte : `test_navigation_frames` (pytest) et
  `test_telemetry_visualization` (geometry_msgs/ROS). La tentative complète initiale
  a bien signalé ces erreurs ; ce n'est pas une suite ROS intégralement validée.
- Mission réelle simulée, décollage, RGB-depth, YOLO CUDA actuel, export vidéo,
  benchmark et rendu avant/après : bloqués par Docker/GPU inaccessibles.

Les modifications locales initiales de `residence_saada.yaml`,
`residence_saada_multi.yaml`, `prepare_world.py`, `saada_grid/` et
`test_saada_grid.py` ont été conservées. Aucun commit/reset/nettoyage ni changement
de configuration Windows n'a été effectué.

## Fichiers modifiés par cette intervention

- `scripts/run_full_inspection.sh` : sélection, snapshot, contrôle calibration, pose exploration.
- `docker/launch_obstacle_stack.sh` : passage explicite des profils dans tmux.
- `scripts/simulation/run_obstacle_flight.sh` : modèle runtime configuré, GUI indépendante, diagnostic GL auxiliaire.
- `scripts/simulation/camera_profiles.py` (nouveau) : référence et profils de caméra/qualité.
- `scripts/simulation/prepare_world.py` : remplissage ambiant conditionnel, en conservant l'ajout local du quadrillage.
- `src/uas_earthen_inspection/launch/inspection_pipeline.launch.py` : taille YOLO depuis le profil effectif.
- `scripts/analysis/probe_rgb.py` (nouveau) : acquisition RGB, calibration, débit, échantillons de latence.
- `tests/navigation/test_camera_profiles.py` (nouveau) et ce dossier de validation.

Référence de syntaxe caméra : [SDFormat sensor/camera](https://sdformat.org/spec/1.11/sensor/)
(HFOV, clipping RGB/depth et anti_aliasing). La présence d'un élément valide ne
prouve pas son application effective par un moteur de rendu donné.
