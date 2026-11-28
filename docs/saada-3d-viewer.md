# Modèle 3D Saada dans AppDrone

Le navigateur charge `/assets/residence_saada_colored_web.glb` depuis le frontend AppDrone. Le fichier est livré avec les assets statiques de Vite, puis servi par le bloc `/assets/` de `frontend/nginx.conf`. Il ne dépend pas du chemin Windows ou de Gazebo à l’exécution. Le chargement est différé jusqu’à l’ouverture d’une mission et un indicateur de progression reste visible pendant le téléchargement.

## Choix du modèle et optimisation

Le dossier source examiné est `C:\Users\elkarmi\ResidenceSaadaSynthetic\saada_20261106_172105_854608` (monté dans WSL sous `/mnt/c/Users/elkarmi/ResidenceSaadaSynthetic/saada_20261106_172105_854608`). Il contenait deux exports :

| Fichier | Taille | SHA-256 | Géométrie |
|---|---:|---|---|
| `residence_preview.glb` | 102 964 968 octets | `a924bfaa13b99cd4f9f32aab50977150676b0fbeb9bfeae6c41b80bdda1c75bb` | 510 nœuds, 286 maillages, 8 159 842 sommets, 779 162 triangles, matériaux sans textures |
| `residence_saada_colored.glb` | 303 351 920 octets | `c7aaf2cc245ae1badfede8e2df5a8a2178e384de613ee2cdaf2b360ac975ae4a` | Même hiérarchie de nœuds, mêmes noms et géométrie, avec les textures couleur |

Le second fichier a la même empreinte que `Autonomous-Drone-Inspection/gazebo_simulation/worlds/environments/residence_saada.glb`; c’est donc l’export actif du simulateur. La première copie web non texturée (`residence_saada_web.glb`, 10 057 536 octets) est conservée. Pour afficher les couleurs, une seconde copie a été produite depuis l’export actif par `gltf-transform optimize --compress meshopt --texture-compress webp --texture-size 512 --simplify-ratio 0`. Elle fait 25 754 984 octets, contient 136 images et 216 matériaux avec texture de couleur, et utilise `EXT_texture_webp`. Le GLB du simulateur et les deux exports sources n’ont pas été modifiés.

L’optimiseur a regroupé la scène en nœuds/maillages instanciés, conservé les textures couleur en WebP à 512 px maximum et utilisé `EXT_meshopt_compression` et `KHR_mesh_quantization`. Three.js charge ces extensions via `MeshoptDecoder` et `GLTFLoader`. L’asset web n’est pas destiné à la simulation ni à la mesure de collision.

## Repères et position

`config/environments/residence_saada.yaml` définit `map_pose=[0,0,0,π/2,0,0]`, une échelle métrique (1) et `world_to_odom=[0,0,0]`. Le simulateur applique la rotation de +90° autour de X au glTF Y-up pour obtenir le monde Gazebo Z-up. Le visualiseur applique la même rotation à la scène. La métadonnée du H est `[54,-44,0.025]` m dans le monde Blender Z-up; le transform glTF puis `map_pose` la replace au même point monde. Le marqueur H du navigateur utilise donc `[54,-44,0.025]` m.

Le contrôleur écrit dans `live.json` la position de sa pose de navigation, dans `position_odom`, la position monde `position_world` après retrait de `world_to_odom`, le repère, l’horodatage d’acquisition du message ROS simulé et l’heure murale de réception du callback. Sur Saada avec `ground_truth_navigation=true`, la source est `/gazebo/dynamic_pose` convertie en pose navigation. L’interface affiche le point rouge uniquement après réception d’une position réelle; si la réception date de plus de cinq secondes, elle la qualifie de « Dernière position connue ». Sans pose, elle affiche « Position indisponible ». Aucun déplacement de remplacement n’est interpolé.

L’alignement mathématique est vérifié par les métadonnées du simulateur (224 marqueurs d’appartements, erreur maximale déclarée 2,16 µm) et par les empreintes identiques de la géométrie source. Aucun nouveau vol n’a été fait pour mesurer à l’écran la position H et un point éloigné après cette modification; ce contrôle en vol simulé reste à effectuer.

## Dépendances et exploitation

Le visualiseur utilise Three.js, `GLTFLoader` et `OrbitControls`; il crée une caméra WebGL propre à la page. Glisser fait tourner la caméra, molette zoome, bouton droit déplace la vue et « Vue initiale » rétablit le cadrage. Les contrôles n’accèdent ni à l’image Gazebo ni au flux caméra du drone. Le conteneur frontend copie `dist/` dans Nginx; une reconstruction de l’image frontend inclut automatiquement l’asset statique et ses dépendances.

La mission actuellement ouverte est conservée dans `localStorage` sous `residia.saada.selectedMissionId`. Au rechargement, AppDrone recharge son état par identifiant depuis l’API et rouvre la vue 3D, y compris si la position est indisponible ou ancienne. Si aucun identifiant n’est conservé, la page sélectionne la mission active la plus récente. La position reste issue de la télémétrie; elle n’est pas sauvegardée ni reconstruite artificiellement par le navigateur.
