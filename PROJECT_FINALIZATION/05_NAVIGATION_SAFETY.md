# 05 — Navigation et sécurité du vol

Date : 30 nov. 2026. Aucune règle de sécurité n'a été assouplie.

## 1. Profils de navigation

| Profil | Fichier | Pose utilisée pour piloter | Statut |
|---|---|---|---|
| **Stable** | `config/environments/residence_saada.yaml` | Vérité terrain Gazebo (`/navigation/vehicle_pose`) | Profil par défaut, **non modifié** |
| **Capteurs, EXPÉRIMENTAL** (ISS-07/29) | `residence_saada_sensors_experimental.yaml`, généré par `scripts/navigation/make_sensor_profile.py` | EKF2 PX4 (IMU, GPS, baromètre et magnétomètre simulés) via MAVROS `/uas1/local_position/pose` | Volé 6 fois (30 nov.–1er déc.). La confirmation d'atterrissage est validée en vol ; **le profil n'est pas validé** (ISS-45). Détail : **14** |

Différences du profil capteurs (seules autorisées, contrôlées par un test) :
- `ground_truth_navigation` : `false` ;
- `tracking_margin` : 0,4 → 1,0 m ;
- `map_uncertainty_margin` : 0,2 → 0,5 m ;
- `obstacle_clearance` : 2,0 → 2,5 m.

Le géorepérage et la batterie sont identiques. RTAB-Map et OctoMap sont installés dans `uas_sim` : le lanceur les active avec `UAS_ENABLE_SLAM=true`. Les campagnes Saada utilisent `false` par défaut.

À mesurer en vol : la dérive EKF2 par rapport à la vérité terrain (enregistrée mais non utilisée pour piloter), la précision de l'atterrissage sur le H et le taux de captures acceptées.

## 1 bis. Vol d'essai avec le profil capteurs (30 nov., matin) — dépassé : voir 14

Run `full_inspection_20261130_041954_42593` : mode test explicite, rendu logiciel, décollage → retour → atterrissage, altitude vraie max 9,73 m.

| Écart EKF2 / vérité terrain Gazebo | Médian | Max |
|---|---:|---:|
| Horizontal | 0,10 m | 0,36 m |
| Vertical | 0,07 m | **1,36 m** |

- **Vérité terrain finale** : au sol, sur le H, à 0,020 m ; désarmé ; `landed_state` = 1.
- **Validateur d'atterrissage** : il juge sur la hauteur **estimée** (z = −0,37 m) et conclut `landing_unconfirmed`. C'est un refus prudent, **conservé**.
- **Avant tout usage du profil** : confirmer l'atterrissage par la détection au sol de PX4, le désarmement et l'écart horizontal, et non par la hauteur estimée. Puis voler sur des points d'inspection.

## 2. Mesures de sécurité en vigueur (vérifiées)

- **Rendu logiciel des capteurs** (ISS-02) : Gazebo stable (0 Mo/min sur 31 min au sol, 16 Mo/min en vol) ; une seule sortie là où le rendu GPU en demandait deux.
- **Garde mémoire en vol** : retour coopératif si `MemAvailable` < 3 500 Mo, ou si `MemAvailable` + swap < 2 500 Mo.
  - Le vol L13/L14 du 30 nov. l'a déclenchée après 5 photos, à 3 458 Mo.
  - Atterrissage sur le H à 0,022 m, puis reprise automatique.
- **Classification d'une sortie** : un repli sur défaut de sécurité, posé sur le H, désarmé, avec progression → `queued` (reprise). Si le checkpoint est complet → `finished`. Un atterrissage hors du H n'est jamais reclassé (B10, ISS-18).
- **Pré-contrôle des ressources avant chaque sortie** (ISS-28, nouveau). Il évite de lancer une sortie qui finirait sur la garde mémoire.
- **Géorepérage** : marge de 2 m au-dessus du sol, plus 0,4 m de suivi. Sans nacelle, l'objectif reste au-dessus de 2,45 m. C'est la limite physique du rez-de-chaussée (ISS-19).

## 3. Couverture du rez-de-chaussée (ISS-19)

- Avant : le repli prenait la distance sûre la plus proche, d'où une couverture verticale de 56–57 %.
- Après : il prend la distance sûre qui cadre le plus de hauteur. Médiane **0,568 → 0,867** sur 24 façades, avec les mêmes contrôles de validité des points.
- Contrepartie : résolution d'environ 7,5 mm/px à 6 m, contre 3,8 mm/px à 3 m.

## 4. Localisation des défauts (ISS-06)

Corrigée (deux causes). Rejeu de 120 cas réels : 100 % à moins de 0,5 m (03 §1).

Effet sur la sécurité :
- la position d'une revisite (`revisit_pose`) est calculée à partir de la normale de façade, désormais exacte (médiane 6,2°) ;
- avant, une normale fausse de 48° pouvait placer la revisite de travers : elle était alors refusée par `validate_waypoint`, ou bien manquait la cible.

## 5. Restant

- **ISS-03** (gels de PX4 sous pression mémoire ou E/S) : la cause principale de la pression mémoire est la fuite Gazebo (ISS-02). Le pré-contrôle et la garde évitent qu'un vol démarre ou continue sous pression. Avec le rendu logiciel, la pression mémoire due à Gazebo disparaît (ISS-02). Il n'y a pas eu de nouveau gel dans les vols du 30 nov. : `pose_age_s` est au plus de 0,019 s et de 0,020 s (`navigation.log`, 57 et 33 échantillons) ; les seuls avertissements MAVROS sont les requêtes `VER:` du démarrage.
- Vol avec le profil capteurs.
