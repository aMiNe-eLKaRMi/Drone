# 03 — Simulateur : corrections et diagnostics

Date : 30 nov. 2026. Toutes les mesures citées ont été exécutées ; les journaux sont dans `PROJECT_FINALIZATION/evidence/` et `AppDrone/docs/validation/`.

## 1. Localisation 3D des détections (ISS-06) — CORRIGÉ

### 1.1 Cause 1 : mauvais repère caméra
- Le repère TF des images (`x500_depth_0/rgbd_camera_link/rgbd_camera`) est **optique** (x droite, y bas, z avant), vérifié sur les poses réelles des vols.
- `camera_to_map_frame` convertissait le rayon en FLU (`[z,-x,-y]`) **puis** appliquait la rotation optique.
- Erreur médiane mesurée : **9,48 m** (max 33,7 m) sur 417 cas réels.
- Même défaut dans `surface_normal` et `_target_visible`.
- Correctif : `pixel_ray_optical` et `project_optical` (`inspection_geometry.py`), utilisés aux trois endroits.

### 1.2 Cause 2 : normale de façade rejetée
Le vol L13/L14 du 30 nov. (mission `3e36a326…`) a donné 5 détections brutes, mais **0 candidate**. Le journal indique « Facade normal not observable; candidate not scheduled ».

Diagnostic hors vol, par rejeu des captures enregistrées :
- La profondeur simulée est propre (≈ 0,1 mm entre pixels voisins).
- En revanche, le patch de ±12 px sous une boîte contient souvent **deux surfaces distantes de 10 à 20 cm** (mur et relief, menuiserie ou retrait). Exemple : `…151623_23712/initial_0019_1`, saut de 152 mm.
- La bande ±max(15 cm, 8 %) gardait les deux surfaces : 62 % de rejets « non plan », et les normales acceptées s'écartaient de 48° en médiane.

Correctif (`surface_normal`) :
1. garder la bande dominante de 5 cm autour de la médiane ;
2. faire deux ajustements successifs sur les points à moins de 2 cm du plan ;
3. exiger qu'au moins 40 % du patch appartienne à ce plan, sinon refuser.

Le contrôle de planéité et le refus d'une normale non horizontale sont conservés.

### 1.3 Preuve (rejeu sur données réelles, sans vol)

`scripts/evaluation/eval_localization_replay.py` et `eval_surface_normal_replay.py` :
- 120 défauts de la vérité terrain Blender, visibles d'après la profondeur enregistrée, sur 12 runs réels du 29 et du 30 nov. ;
- mêmes fonctions que les nœuds de vol.

| Mesure | Avant | Après |
|---|---:|---:|
| Erreur de position, médiane | 9,48 m (cause 1) | **0,105 m** |
| Erreur de position, p90 / max | — | 0,252 / 0,37 m |
| Part < 0,5 m (objectif > 90 %) | — | **100 %** |
| Normale acceptée | 38 % | **67 %** |
| Angle de la normale, médiane | 48,2° | **6,2°** |
| Normales à moins de 15° | 37 % | 76 % |

Tests :
- `test_optical_pixel_round_trip_lands_on_the_wall` ;
- `test_surface_normal_keeps_the_dominant_plane_of_a_two_surface_patch` (relief étroit, deux demi-plans parallèles, nuage sans plan dominant → refus).

Paquet ROS : **71/71** ; `tests/` : **391 réussis**.

**Reste à faire** : un vol de confirmation, dans lequel les candidates doivent apparaître avec une `world_position` sur la façade.

## 2. Fuite mémoire Gazebo (ISS-02) — CAUSE ISOLÉE

Script : `scripts/analysis/gz_memory_experiment.sh`. Essais au sol, sans PX4 ni ROS :
- monde Saada ;
- modèle `x500_depth` copié (original intact) ;
- RSS du serveur `gz sim` mesurée sur 180 s.

Environnement :
- Gazebo 8.15, gz-rendering 8.3.0, ogre-next 2.3.1 ;
- Mesa 23.2.1 (D3D12, WSLg), RTX 4060.

| Variante (essai de 180 s, 4 Hz, 1280×720 sauf mention) | Croissance RSS | Images RGB/10 s | CPU du serveur |
|---|---:|---:|---:|
| Référence GPU, RGB + profondeur abonnés | **339 Mo/min** | 39–40 | 0,46 cœur |
| 0,4 Hz | **35 Mo/min** | 4 | — |
| Aucun abonné (le capteur ne rend pas) | **0** | — | — |
| RGB seul | 338 Mo/min | 40 | 0,42 |
| Profondeur seule | 166 Mo/min | 39 | 0,39 |
| **640×360** (4 fois moins de pixels) | **340 Mo/min** | 40 | 0,38 |
| `MESA_SHADER_CACHE_DISABLE=true` | 341 Mo/min | 40 | — |
| `mesa_glthread=false` | 340 Mo/min | 40 | — |
| **Rendu logiciel** (llvmpipe) | **0 Mo/min** | 39 | 1,92 cœur |

Journaux : `PROJECT_FINALIZATION/evidence/gz_memory_experiment_{1,2}.log`. Scripts : `gz_memory_experiment.sh` et `gz_memory_experiment2.sh` (abonnement RGB/profondeur séparés et CPU).

**Conclusion.**
- La croissance est un **coût fixe d'environ 1,4 Mo par image rendue**. Elle est proportionnelle à la fréquence, mais **indépendante de la résolution** (identique en 640×360).
- Elle ne vient donc pas d'un tampon d'image : c'est une allocation par trame du pilote GPU **Mesa 23.2.1 / D3D12** de WSL (objets de commande ou de synchronisation non libérés).
- Le cache de shaders et le multithreading GL de Mesa n'y sont pour rien.
- En rendu logiciel, il n'y a aucune croissance, à fréquence identique, pour environ 1,5 cœur de plus (24 cœurs disponibles).
- Ce n'est **pas** un défaut du code du projet. Aucune issue publique ne décrit ce cas ; sources consultées : gz-rendering #662, fil Open Robotics « WSLg with GPU support », MR Mesa d3d12 !8150.

**Mitigation retenue : rendu logiciel des capteurs** (`APPDRONE_GZ_RENDERER=software`, déjà prévu par l'exécuteur et `run_obstacle_flight.sh`, avec `LP_NUM_THREADS=4`). YOLO reste sur CUDA.
- Activation par un drop-in systemd réversible : `~/.config/systemd/user/appdrone-executor.service.d/20-software-renderer.conf`.
- **Validé en vol** : `full_inspection_20261130_024349_31023` (L13/L14). Gazebo croît de 16 Mo/min en régime établi, contre 310 et 325 Mo/min en GPU sur le même trajet.
  - Une seule sortie (contre 2 en GPU), posée sur le H à 0,023 m.
- **Essai long au sol de 31 min** : 3 283 → 3 278 Mo, **0 Mo/min**, 4 Hz maintenus, 1,38 cœur (`evidence/gz_memory_soft_31min.log`). Critère atteint (≥ 30 min, < 50 Mo/min).
- Le premier essai (mission `dc47932d…`) a refusé de démarrer : le contrôle du rendu exigeait la RTX même en mode logiciel (ISS-30, corrigé).
- Pistes non retenues :
  - baisser la fréquence : 35 Mo/min à 0,4 Hz, mais cela prive la vidéo et le nuage d'obstacles d'images ;
  - mettre à niveau Mesa : cela modifie l'image `uas_sim`, à faire sur décision.

### 1.4 Cause 3 : fenêtre trop petite pour la normale (ISS-31)

En vol, la fenêtre de ±12 px sous la détection (environ 11 cm) contenait une dalle à 1 m devant le mur et un relief étagé : le mur n'y formait qu'une bande mince, donc rejet.

Correctif : cascade de fenêtres de 64, 40, 24 puis 12 px.

| Rejeu | 12 px seul | Cascade |
|---|---:|---:|
| Acceptation (120 cas réels) | 67 % | **70 %** |
| Angle médian | 6,2° | **2,8°** |
| Les 2 détections réelles rejetées en vol | 0/2 | **2/2**, normale (0,006, −1, 0), position à 0,22–0,23 m du plan de façade |
