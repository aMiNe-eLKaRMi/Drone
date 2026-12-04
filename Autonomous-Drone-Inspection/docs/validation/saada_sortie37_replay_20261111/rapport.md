# Rejeu de la sortie 37 Saada — 11 novembre 2026

## Résultat

Le lot exact de 19 vues de la sortie 37 a été rejoué depuis le dépôt principal, avec Saada, `HEADLESS=0` et `SPEED=1`. Le prévol a validé les 19 routes, les 19 points ont été photographiés et le drone a atterri sur le H à **0,04324 m** du centre. La campagne a ensuite été vérifiée sur une copie isolée du checkpoint : deux sorties de test successives ont chacune photographié deux points, sont revenues et ont atterri sur le H.

Le checkpoint de campagne principal n’a pas été utilisé en écriture. Son SHA-256 avant/après vaut `539fabcb85d424a55260f0433fbf31a7e73355ee6f27b8b1d62b7d97df181cbc`.

## Diagnostic du run en échec

Run : [`full_inspection_20261111_202740_20938`](../../../rosbags/full_inspection_20261111_202740_20938/).

Le plan de cette sortie contenait 19 vues. Le prévol en a validé 2 et refusé 17, toutes sur la façade `SAADA-PREVIEW-42-B09-FAC4` :

| Étage | Identifiants | Motif |
|---|---|---|
| E00 | WP_0098, WP_0099, WP_0100, WP_0101, WP_0102 | `search deadline`, 16 320–17 344 nœuds |
| E01 | WP_0103, WP_0104, WP_0105, WP_0106, WP_0107, WP_0108 | `search deadline`, 15 264–16 992 nœuds |
| E02 | WP_0109, WP_0110, WP_0111, WP_0112, WP_0113, WP_0114 | `search deadline`, 13 696–16 192 nœuds |

Les 17 erreurs ne prouvent donc pas une inaccessibilité physique : l’exploration A* expirait sous les limites initiales de temps/nœuds. Les points ont été conservés dans le plan archivé et rejoués. La prévalidation avec une nouvelle tentative bornée a résolu les 19 routes. Pour WP_0098, le premier essai a expiré après 15 968 nœuds ; le nouvel essai a trouvé un chemin après 28 819 nœuds.

Après que le prévol n’a validé que deux routes, la navigation s’est arrêtée avant toute capture :

```text
navigation.log:115 Depth timing: acquisition=116.000 sim_now=116.400 age=0.400s
  callback_gap=0.472s processing=375.5ms source_bytes=22118400 sampled=460800
navigation.log:200 acquisition=144.752 sim_now=145.824 age=1.072s
  callback_gap=0.460s processing=375.1ms
navigation.log:205 Rejected stale depth cloud: acquisition=146.752
  sim_now=148.008 age=1.256s limit=1.250s
navigation.log:211 [GEOFENCE] Emergency fallback: Depth cloud stale:
  received_age=2.524s limit=2.500s
navigation.log:212 [MISSION] Stopping because: Depth cloud stale
mission_summary.json: inspection_waypoints_completed=0, frames_captured=0
```

Le bridge caméra continuait à recevoir la source Gazebo `/rgbd_camera/points` et à la publier vers `/points` (voir `camera_bridge.log`). Le problème observé était le retard de traitement : le cloud organisé de 22,1 MB était aplati puis échantillonné comme une liste, entraînant environ 366–395 ms de traitement et des callbacks espacés de 0,387–0,485 s. Les clouds vieillissaient, puis étaient correctement rejetés au-delà du seuil de fraîcheur de 1,25 s. La navigation a ensuite déclenché son repli au seuil de 2,5 s. Le seuil de sécurité n’a pas été élargi.

Les deux runs cités comme comparateurs, `full_inspection_20261111_200520_6346` et `full_inspection_20261111_201320_10636`, ne sont pas présents dans l’arborescence locale au moment de cette vérification ; leurs journaux ne sont donc pas disponibles pour recalculer les mêmes mesures.

## Corrections dans le dépôt principal

- [`depth_cloud_sanitizer.py`](../../../scripts/navigation/depth_cloud_sanitizer.py) rétablit la grille 2D organisée et applique l’échantillonnage spatial par pas de 4. Les horodatages d’acquisition et le contrôle d’âge restent utilisés.
- [`camera_bridge_native.sh`](../../../scripts/simulation/camera_bridge_native.sh) lance le bridge `PointCloudPacked` dans un processus séparé des flux légers, afin que les gros clouds ne retardent pas les autres flux du bridge.
- [`preflight_city_coverage.py`](../../../scripts/navigation/preflight_city_coverage.py) retente seulement les erreurs `search deadline`, avec un budget plafonné à 15 s et 100 000 nœuds. Les autres causes de collision/route invalide restent des refus.
- [`path_follower.py`](../../../scripts/navigation/path_follower.py) réduit à 5 la profondeur de file QoS de la pose physique Gazebo pour éviter d’accumuler des poses anciennes. Le flux PX4 conserve sa file de 50, nécessaire aux échantillons d’interpolation.
- [`frame_sync.py`](../../../scripts/navigation/frame_sync.py) borne le support temporel d’interpolation par l’écart maximal entre l’instant synchronisé et l’un des échantillons utilisés. La borne de support est 200 ms ; les seuils de fraîcheur et de décalage restent inchangés.
- Tests ajoutés/ajustés : `test_depth_cloud_sanitizer.py`, `test_preflight_route_retry.py`, `test_latest_pose_queue.py`, `test_frame_sync.py`.

## Mesures avant/après

| Mesure | Run initial 202740 | Rejeu exact 220604 |
|---|---:|---:|
| Routes validées au prévol | 2/19 | 19/19 |
| Routes indisponibles | 17 (budget A* épuisé) | 0 |
| Cloud traité / échantillons | 22 118 400 octets / 460 800 points | même capteur, grille 2D décimée par 4 |
| Durée traitement observée dans les lignes de timing | 366–395 ms | 36–254 ms |
| Âge des clouds dans les lignes de timing | 0,400–1,072 s avant rejet | 0,008–0,236 s |
| Rejets de cloud périmé dans le journal | rafale persistante, puis arrêt | 24 rejets ponctuels ; aucun arrêt de navigation |
| Points capturés | 0 | 19/19 |
| Retour / atterrissage H | retour de repli, 0,0894 m | retour guidé, 0,04324 m |

## Rejeu du lot concerné

Run : [`full_inspection_20261111_220604_34915`](../../../rosbags/full_inspection_20261111_220604_34915/).

- Configuration : Saada, `HEADLESS=0`, `SPEED=1`, plan exact de la sortie 37 (19 clés de couverture B09 FAC4 E00–E02 et B09 FAC1 E00).
- Prévol : 19 routes validées, aucune indisponible ; une nouvelle tentative A* a récupéré WP_0098.
- Mission : 19/19 points terminés, 19 résultats de capture, statut `MISSION_COMPLETE`, aucun motif d’échec de navigation.
- JPEG : 19 fichiers `initial_0000_1.jpg` à `initial_0018_1.jpg` sous [`inspection_frames`](../../../rosbags/full_inspection_20261111_220604_34915/inspection_frames/).
- Retour : `landed_on_H`, position `[53.98956, -44.04196]`, centre du H `[54, -44]`, erreur horizontale 0,04324 m.
- Horloge : facteur demandé 1, moyenne 0,9962 ; vérité terrain ~51,85 Hz, pose PX4 30,00 Hz, caméra 8 Hz. Le plus grand intervalle de pose PX4 est 52 ms. La vérification `simulation_time.json` n’indique aucun recul d’horodatage.

## Chaînage de campagne

Le test a été lancé avec `SAADA_CHECKPOINT` pointant vers `rosbags/saada_sortie37_replay_isolated/campaign_chain_20261111/coverage_checkpoint.json`. Il ne modifie pas le checkpoint de campagne par défaut. La copie a démarré avec 28 clés complétées ; les sorties 46 et 47 ont chacune traité deux points, puis retourné au H :

| Sortie | Run | Points / JPEG | Erreur H | Résultat |
|---|---|---:|---:|---|
| 46 | [`full_inspection_20261111_221701_45205`](../../../rosbags/full_inspection_20261111_221701_45205/) | 2/2 | 0,01972 m | mission réussie, sortie 47 lancée |
| 47 | [`full_inspection_20261111_222213_48256`](../../../rosbags/full_inspection_20261111_222213_48256/) | 2/2 | 0,04611 m | mission réussie ; limite de test de deux sorties atteinte |

Ce test vérifie le chaînage après un retour réussi ; ce n’est pas une campagne Saada complète. Le test de progression couvre aussi l’acquisition par preuves de capture même si YOLO ne signale aucune anomalie. L’inspection complète de Saada reste à exécuter.

## Tests et état final

Dans le conteneur `uas_sim` avec ROS Humble :

```text
pytest -q test_latest_pose_queue.py test_frame_sync.py \
  test_preflight_route_retry.py test_depth_cloud_sanitizer.py
28 passed, 2 warnings
```

`py_compile` et `git diff --check` ont également réussi. Les avertissements pytest concernent les répertoires de cache non inscriptibles.

Le run 37 d’origine, les captures, les plans et journaux ont été conservés. Le checkpoint principal conserve le même SHA-256 ci-dessus. Le conteneur `uas_sim` est encore présent mais aucune commande Gazebo/PX4/navigation de mission n’y tourne ; les essais sont terminés. La validation concerne exactement le lot de sortie 37 et deux sorties de chaînage de test, pas la couverture complète des façades.
