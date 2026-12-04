# 14 — Navigation par capteurs (ISS-07 / ISS-29) : validation

Date : 30 nov. 2026. Le profil **stable** (vérité terrain Gazebo) reste le profil par défaut ; il n'a pas été modifié. Dans le profil capteurs, la vérité terrain Gazebo est **enregistrée mais jamais utilisée pour piloter** : elle sert uniquement d'arbitre indépendant pour l'évaluation (`scripts/evaluation/ekf_vs_truth.py`).

## 1. Confirmation d'atterrissage sans vérité terrain

**Problème initial** : le validateur comparait la hauteur estimée (EKF2) à la hauteur monde du H, à 0,15 m près. Or ce sont deux repères d'origine différente, et l'EKF2 dérive verticalement (jusqu'à 1,36 m en vol). Un atterrissage réel n'était donc jamais confirmable.

**Nouvelle règle** (`flight_gates.sensor_home_landing`, utilisée uniquement si `ground_truth_navigation: false`). **Toutes** les conditions sont exigées :

| Condition | Seuil | Refus si… |
|---|---|---|
| Détecteur d'atterrissage PX4 (`landed_state`) | `ON_GROUND`, message reçu depuis moins de 2 s | absent, ancien, ou autre état |
| Désarmement PX4 | désarmé, état reçu depuis moins de 2 s | encore armé ou état ancien |
| Estimation EKF2 | reçue depuis moins de 2 s | ancienne ou absente |
| Mouvement | vitesse < 0,25 m/s, stable pendant 0,5 s | drone en mouvement |
| Cohérence verticale (par rapport à l'estimation sur le H **avant décollage**) | entre −1,5 m et **+0,5 m** | au-dessus de +0,5 m : PX4 dit « au sol » mais l'estimateur voit le drone en l'air (incohérence détectée) ; en dessous de −1,5 m : défaillance grossière de l'estimateur |
| Distance horizontale au point de décollage sur le H | < 0,5 m → `landed_on_H` | sinon `outside_H` |

- **Le désarmement seul n'est jamais un atterrissage** (test dédié).
- Le **désarmement commandé** par le suiveur exige aussi un signal « au sol » frais, une vitesse stabilisée et une hauteur cohérente (`sensor_disarm_ready`).
- Le script de fin de run (`land_and_wait.py`) exige désormais, en profil capteurs, des états PX4 frais et une estimation EKF2 stabilisée. Avant, il acceptait le signal « au sol » + désarmé **sans autre contrôle**.
- **Validation finale du run** (`write_run_status.py`) : `disarm_confirmed` et `succeeded` exigent **deux vérifications indépendantes**. Il faut à la fois la règle ci-dessus (suiveur) et le contact au sol avec désarmement vérifiés par le script de fin de run (source `sensor_gate_and_verified_exit_trap`).

Tests : `tests/navigation/test_sensor_landing_gate.py` (13). Ils couvrent les cas positifs mesurés et chaque cas négatif : désarmé sans « au sol », signal ancien, encore armé, état ancien, estimation ancienne ou absente, drone en mouvement, « au sol » contredit par l'estimateur (+1,4 m), défaillance sous le sol (−1,8 m), hors H, référence absente, et preuve de fin de run incomplète.

## 2. Vols réalisés via l'application (pile isolée 8081, logements L13/L14, 6 points)

Profil activé par un drop-in systemd **temporaire** (`30-navigation-profile.conf`, `APPDRONE_NAVIGATION_PROFILE=sensors_experimental`). Le plan est calculé et vérifié **avec les marges du profil capteurs** (dégagement 2,5 m) : 6 points, aucune vue perdue par rapport au profil stable.

| Vol | Run | Points | Verdict de la règle | Vérité terrain (arbitre) | Écart EKF2 / vérité |
|---|---|---|---|---|---|
| Essai court (matin) | `…041954_42593` | 0 (aucun point) | ancienne règle : `landing_unconfirmed` | sur le H à 0,020 m | horizontal médian 0,10 m (max 0,36) ; vertical max 1,36 m |
| 1 | `…201237_21168` | **6/6 photos** | `unconfirmed` : hauteur −0,56 à −0,71 m (règle symétrique ±0,5 m) | **sur le H à 0,071 m**, au sol | horizontal médian 0,15 m (max 0,41) ; vertical max 1,28 m ; −0,50 m en fin de vol |
| 2, sortie 1 | `…202733_25763` | **6/6** | **`landed_on_H` à 0,058 m** (hauteur +0,35 m) | — | — |

Le vol 1 était un **faux refus** :
- la vérité terrain place le drone au sol sur le H ;
- l'estimation EKF2 était **sous** la référence d'avant décollage, ce qui ne peut pas correspondre à un vol stationnaire ;
- la règle a donc été rendue asymétrique : limite haute de +0,5 m inchangée, limite basse de −1,5 m (au-delà de la plus grande erreur verticale mesurée en vol, 1,36 m).

La mission a été clôturée via l'interface (« Clore sans nouveau vol » : contact au sol et désarmement vérifiés en fin de run). Elle reste en **échec** ; aucun atterrissage au H n'a été revendiqué.

## 3. Deux défauts du profil capteurs découverts par ces vols (corrigés)

1. **Identifiant d'environnement renommé** (mon choix d'ISS-07). Plusieurs comportements dépendaient de `environment.id == 'residence_saada'` :
   - campagne : clés de couverture et checkpoint ;
   - simulation de batterie et référence de hauteur PX4 ;
   - budget de sortie ;
   - rafraîchissement de l'alignement des repères.

   Le profil capteurs, renommé, les **désactivait silencieusement**. Conséquence observée au vol 2 :
   - les 6 photos ont été rejetées comme preuves (« capture has no stable coverage key ») ;
   - le checkpoint n'a pas avancé et une **sortie 2 identique** a été lancée ;
   - j'ai arrêté la mission (retour coopératif, posée sur le H).

   **Correctif** : l'identifiant reste `residence_saada`, le profil est marqué par le bloc `experimental`. Test de non-régression `test_profile_keeps_the_saada_environment_id`.

   **Les vols 1 et 2 ne sont donc pas représentatifs** sur ces points (batterie, budget, checkpoint).
2. **`disarm_confirmed` jamais vrai en profil capteurs**. Le script de fin de run vérifie le contact et le désarmement sans verdict H, et le suiveur donne le verdict H sans enregistrer le désarmement. Correctif : combinaison exigeante des deux (§1). Recalcul en lecture seule sur le run 2 / sortie 1 : `succeeded`, `disarm_confirmed: true`. Le fichier `run_status.json` historique n'a **pas** été réécrit.

## 4. RTAB-Map et OctoMap (analyse du code et des journaux)

| Composant | État réel | Rôle dans le vol |
|---|---|---|
| **OctoMap** (`octomap_server`, résolution 0,2 m, repère `odom`) | Actif dans tous les vols avec caméra de profondeur, alimenté par le nuage nettoyé `/points_clean` | Obstacles en direct pour `planner_3d` (`/octomap_point_cloud_centers`). En profil capteurs, il est construit dans le repère EKF2 et hérite de sa dérive : les marges élargies (suivi 1,0 m, carte 0,5 m, dégagement 2,5 m) la couvrent. |
| **RTAB-Map** (`rtabmap_slam`) | Optionnel (`UAS_ENABLE_SLAM`) ; **désactivé** dans les campagnes Saada (`saada_sorties.py`) | Lancé avec `publish_tf: false` : il cartographie, mais **sa pose ne sert jamais au pilotage**. Il n'y a pas de fusion d'odométrie visuelle dans EKF2 (`vision_pose`). |

**Écart avec l'objectif initial** (SLAM visuel pour la localisation) : non implémenté. L'étape suivante serait d'envoyer la pose RTAB-Map vers `/uas1/vision_pose/pose`, d'activer la fusion vision dans EKF2 (`EKF2_EV_CTRL`), puis de mesurer la dérive contre la vérité terrain avec `ekf_vs_truth.py`. Cela n'a pas été fait dans cette reprise.

## 5. Vols 3 à 5 et défauts découverts

| Vol | Mission | Sorties | Résultat | Défaut révélé / corrigé |
|---|---|---|---|---|
| 3 | `49530c9d` | 1 (jamais décollé) | Le prévol de communication **refuse d'armer** : profondeur à 0 Hz (refus sûr) | **ISS-41** : run mal classé (« atterrissage non stabilisé ») → `startup_failed` / `communication_preflight_refused_arming`. Mission clôturée via l'interface sans nouveau vol. |
| 4 | `999c16ad` | 3 | **3 sorties posées sur le H**, désarmement confirmé (0,20 m ; source `sensor_gate_and_verified_exit_trap`) | **ISS-43** : les 6 photos sont rejetées comme preuves, car la TF venait de la vérité terrain (écart pose vraie / plan EKF2 de 0,52 à 1,37 m) ; d'où des sorties répétées. **ISS-44** : arrêt refusé entre deux sorties (`live.json` périmé), corrigé et vérifié en direct. |
| 5 | `7f102519` | 2 | Sortie 1 : **6/6 points, posée sur le H à 0,04 m**, `succeeded`, désarmement confirmé ; **5/6 photos acceptées** comme preuves (écart d'exposition 0,10–0,22 m ; 1 rejetée à 0,309 m > 0,3 m, tolérance inchangée). Sortie 2 (reprise de ce point) : retour **non planifié dans les 45 s** → atterrissage de sécurité sur place, **hors H à 90,2 m** (vérité terrain), verdict `outside_H` **exact**. | **ISS-45** (ouvert) |

Écart EKF2 / vérité terrain mesuré (`ekf_vs_truth.py`) : horizontal médian 0,15–0,18 m (max 0,33–0,41 m) ; vertical médian ≈ 0,11 m, max 1,18–1,36 m.

## 6. Conclusion

- **Confirmation d'atterrissage sans vérité terrain** : corrigée et **validée en vol**.
  - 7 sorties confirmées sur le H, plus 1 hors H correctement déclarée.
  - Aucune fausse confirmation n'a été observée.
  - Le seul faux refus (vol 1) a été corrigé à partir des données.
- **Le profil capteurs n'est pas validé dans son ensemble** :
  - la replanification du retour en vol peut dépasser son délai (ISS-45) ;
  - 1 photo sur 6 sort de la tolérance d'exposition de 0,3 m, ce qui impose une sortie de reprise.
- **Le profil stable reste celui par défaut** ; il n'est pas remplacé. Le drop-in temporaire a été retiré après les vols.

**Import dans l'application** : les missions de ces vols apparaissent dans la pile isolée avec leurs états réels (échec, hors H, arrêt opérateur). Aucune n'a été présentée comme réussie.

**À faire pour valider le profil** :
1. corriger ISS-45 (performance de la recherche de route avec les marges du profil capteurs, sans relâcher ni marge ni délai) ;
2. évaluer la fusion RTAB-Map → EKF2 ;
3. refaire une série de vols complets.
