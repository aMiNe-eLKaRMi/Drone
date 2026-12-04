# Navigation : usages de la vérité terrain Gazebo (P2, 4 déc. 2026)

Le profil par défaut reste **stable** (`ground_truth_navigation: true`). Inventaire par lecture du code (`/gazebo/dynamic_pose`, `ground_truth_navigation`).

| Usage | Fichier | Profil stable | Profil capteurs | Nature |
|---|---|---|---|---|
| Position de consigne et de suivi | `path_follower.py` (`_truth_navigation`, abonnement 239) | vérité Gazebo | pose MAVROS/EKF2 | **CONTRÔLE** |
| Vitesse pour le contrôle | `path_follower.py:291` | `/navigation/vehicle_velocity` (vérité) | `local_position/velocity_local` | **CONTRÔLE** |
| Approche et verdict du H | `path_follower.py:1260-1275`, `land_and_wait.py` | vérité | référence sol EKF2 + porte capteurs | **CONTRÔLE / SÉCURITÉ** |
| Contact physique au sol | `land_and_wait.py` | vitesse vérité | vitesse EKF2 | **SÉCURITÉ** |
| Repère caméra pour OctoMap | `tf_bridge_node.py:121` | vérité + décalage fixe | pose PX4 | **CARTOGRAPHIE** |
| Alignement odom/PX4 au démarrage | `align_navigation_frame.py` | paires Gazebo/PX4 | idem (au sol, avant armement) | **INITIALISATION** |
| Attente du pont de poses | `run_full_inspection.sh:941` | requis | requis | **DÉMARRAGE** |
| Rapport de conflit d'espace libre | `safety/ros_guard.py:353` | position monde | étiquetée « MAVROS » | **DIAGNOSTIC** |
| ATE/RPE, EKF2 contre vérité | `evaluation/ekf_vs_truth.py`, `trajectory_metrics.py` | hors vol | hors vol | **ÉVALUATION** |
| Carte du run : trajectoire « parcourue » | AppDrone `run_map.py` (`navigation_position.csv`) ; « estimée » = `local_position.csv` | position de navigation = vérité | position de navigation = EKF2 | **AFFICHAGE** (l'interface ne précise pas la source) |

## Conclusions
- Le profil capteurs ne lit pas la vérité pour le contrôle. Il l'utilise encore pour l'alignement initial au sol et l'attente du pont de poses : c'est une dépendance de **simulation** qui n'existera pas sur un vrai drone.
- Le vrai profil sans GNSS n'existe pas : la vision ne fournit que la vitesse (voir FINAL_SLAM_EKF2_VALIDATION.md).
- Le profil stable n'est pas un profil « capteurs » : ses métriques de vol décrivent un contrôle en position parfaite.
