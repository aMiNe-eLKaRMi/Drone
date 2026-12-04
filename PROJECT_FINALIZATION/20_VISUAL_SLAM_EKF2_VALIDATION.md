# 20 — Odométrie visuelle et EKF2 (Phase 3)

Date : 1er déc. 2026. Statut : **profil 3 implémenté et testé unitairement ; pas encore volé**. Le profil stable reste celui par défaut. Aucun drone physique n'a été utilisé.

## 1. Architecture existante (vérifiée)

| Élément | Rôle actuel |
|---|---|
| PX4 1.15.2 SITL, EKF2 | Fusionne IMU, GNSS, baromètre et magnétomètre simulés. `EKF2_EV_CTRL` vaut **15 par défaut** (toute vision externe fusionnée, lacet compris) : il faut le fixer explicitement. |
| MAVROS 2 | `/uas1/local_position/pose` (EKF2). **Correction du 4 déc. 2026** : le plugin `odometry` n'est PAS installé (mavros_extras absent) ; `/uas1/odometry/out` n'avait aucun abonné. La VO passe désormais par `/uas1/mavlink_sink` (ISS-70, `FINAL_SLAM_EKF2_VALIDATION.md`) |
| OctoMap | Carte d'obstacles 0,2 m dans le repère `odom`, construite depuis la caméra de profondeur |
| RTAB-Map | Installé (`rtabmap_odom`, `rtabmap_slam`), mais **désactivé** dans les missions Saada. Sa pose ne servait jamais au pilotage. |
| Arbre TF | `map`→`odom` (identité en profil capteurs), `odom`→`base_link` (EKF2 en profil capteurs), `base_link`→repère optique de la caméra (statique) |

## 2. Profil 3 : `sensors_vo_experimental`

- `rtabmap_odom/rgbd_odometry` : odométrie RGB-D depuis `/camera/color/image_raw`, `/camera/depth/image_raw` et `camera_info`.
  - Repère propre `vo_odom` ; `publish_tf: false` ; F2M ; réinitialisation automatique après perte ; 15 inliers minimum.
- `vo_bridge.py` + `vo_alignment.py` (logique sans ROS, testée) :
  - **alignement unique au sol** (lacet + translation), à partir de l'EKF2 seulement, quand le drone est immobile ;
  - rejets : perte de suivi (covariance ≥ 9999 ou quaternion nul), échantillon de plus de 0,5 s, saut au-delà de 15 m/s, trou de plus de 1 s ;
  - après une perte, réalignement sur la pose EKF2 courante, une fois 10 échantillons stables reçus ;
  - covariance de position plancher : 0,1 m ;
  - statistiques (débit, latence, rejets, réalignements) dans `vo_bridge.jsonl` du run.
- PX4, paramètres propres au run, posés avant le démarrage d'EKF2 :

  | Paramètre | Valeur | Rôle |
  |---|---|---|
  | `EKF2_EV_CTRL` | **7** | Position horizontale et verticale, vitesse ; **pas de lacet**. Le lacet visuel est refusé par le code (test). |
  | `EKF2_EV_DELAY` | 60 ms | Délai de la vision, à mesurer |
  | `EKF2_EV_NOISE_MD` | 1 | Bruits pris dans les paramètres |
  | `EKF2_EVP_NOISE` | 0,15 m | Bruit de position |
  | `EKF2_EVV_NOISE` | 0,15 m/s | Bruit de vitesse |

- La **vérité terrain Gazebo n'est jamais une entrée** : ni de RTAB-Map, ni du pont, ni d'EKF2. Elle reste enregistrée comme arbitre indépendant (`scripts/evaluation/ekf_vs_truth.py`).
- Sélection : `APPDRONE_NAVIGATION_PROFILE=sensors_vo_experimental`, jamais par défaut (test).

Tests : `test_vo_alignment.py` (6), `test_sensor_profile.py` (+2), `test_saada_px4_profile.py` (+3).

Un défaut de ma propre garde a été trouvé par les tests et corrigé : un saut de 48 m était accepté après une longue interruption.

## 3. Mesures disponibles (profil 2, EKF2 seul ; vols du 30 nov. et du 1er déc.)

| Mesure | Valeur |
|---|---|
| Erreur horizontale EKF2 / vérité | médiane 0,15–0,18 m, maximum 0,33–0,41 m |
| Erreur verticale | médiane ≈ 0,11 m, maximum 1,18–1,36 m |
| Conséquence (ISS-57) | 5 photos sur 6 prises à 0,32–0,39 m de la position prévue (tolérance 0,3 m), d'où des sorties répétées |
| Retour au H | réussi en vol (0,033 m), retour planifié en 1,24 s |

## 4. À faire (dans l'ordre)

1. Vol au sol puis en vol stationnaire en profil 3 :
   - débit et latence de `rgbd_odometry` ;
   - délai réel, pour régler `EKF2_EV_DELAY` ;
   - pertes de suivi ;
   - acceptation des mesures par EKF2 (rejets à la porte d'innovation).
2. Inspection L13/L14 en profil 3, puis comparaison des trois profils sur les mêmes métriques, mesurées et non estimées :
   - ATE, RPE ;
   - erreurs horizontale, verticale et d'orientation ;
   - disponibilité de la localisation ;
   - couverture, réussite, ressources.
3. Garder le profil stable par défaut tant que le profil 3 n'a pas réussi une série de vols complets.
