# Exécution 113358 : arrêt prématuré et couverture de la mini-ville

## Constats établis dans le dossier signalé

Source : `rosbags/full_inspection_20261025_113358_9035`.
L'extraction reproductible est sauvegardée dans `early_stop_audit.json` de ce
dossier. Les archives ont été ouvertes après fermeture de l'enregistreur.

| Question | Résultat mesuré |
|---|---|
| Waypoints d'inspection générés | **4**, sur une seule façade |
| Demandes de cible au garde de navigation | **5** : quatre cibles distinctes et une replanification |
| Routes validées | **1**, interrompue pendant le transit |
| Positions finales d'inspection envoyées à PX4 | **0**, selon comparaison des setpoints avec les extrémités validées |
| Messages de setpoint PX4 | **936**, incluant décollage, transit et maintien |
| Waypoints d'inspection atteints | **0** |
| Images RGB enregistrées sur le flux caméra | **804** |
| Captures dédiées / images soumises à YOLO | **0 / 0** |
| Batterie début / minimum / fin | **100 % / 60 % / 98 %** |
| Seuil batterie déclenché | **Non** |
| Timeout déclenché dans les journaux de navigation | **Non** |

La présence de vidéo ne signifie pas que YOLO reçoit cette vidéo : le détecteur
écoute `/inspection/captured_frame`, publié seulement après arrivée et
stabilisation. Les compteurs nuls de ce dossier ne sont donc pas des prédictions
négatives du modèle. Aucune inférence n'a été exécutée.

## Pourquoi l'ancienne version a atterri

Les événements de `navigation.log` permettent de reconstruire la chaîne :

1. `1792928166.738` : décollage considéré atteint, début d'inspection.
2. `1792928167.631` : première route acceptée.
3. `1792928174.541` : une mise à jour d'obstacles invalide le segment suivant.
4. `1792928174.611` : replanification refusée par
   **`first grid connector obstructed`**.
5. Entre `.639` et `.842` : les trois autres cibles subissent le même refus.
6. `1792928174.843` : `_on_path_complete()` marque la couverture terminée,
   alors que les quatre cibles ont été retirées comme échecs.
7. `1792928179.941` : le délai de validation de cinq secondes est écoulé ;
   `_timer_cb()` lance `AUTO.LAND` parce que les listes sont vides.
8. `1792928188.126` : après désarmement, `_failed_captures` et `guard.skipped`
   non vides produisent `MISSION_INCOMPLETE`.
9. `run_full_inspection.sh` reconnaît la ligne `[MISSION] Incomplete` et affiche
   le message générique « Mission terminée partiellement… ».

L'inspection entre la fin du décollage et la décision d'atterrir n'a donc duré
qu'environ **13,2 secondes**. Le message générique ne démontrait pas un
déclenchement de secours : dans cette archive, aucun `Emergency fallback`
n'est journalisé. La carte a annulé une route, puis le programme a confondu
**liste épuisée par des échecs** et **travail accompli**.

Les cinq lignes de correction présentées sous l'étiquette `GEOFENCE` concernent
quatre cibles distinctes, dont la première deux fois. Leurs coordonnées étaient
dans la geofence ; la correction latérale de 0,5 m venait de la clearance.
Ce n'était pas un rejet de toutes les cibles hors des limites autorisées.

## Corrections

### Plan de couverture

Le profil v2 active désormais `mission.coverage_mode: buildings`.
`city_coverage.py` lit les volumes nommés `Building`, `Building.001`, etc. du GLB
réel, soit **16 bâtiments**. Chaque façade propose deux vues tangentielles avec :

```text
waypoint_id, x, y, z, yaw,
target_x, target_y, target_z,
building_id, building_name, facade_id, camera_distance
```

Les positions sont recherchées autour de 3 m, avec minimum 2 m, maximum 5 m,
offset du capteur et réserve de suivi. Chaque position et sa visibilité sont
vérifiées avant publication. Après prise en compte de l'incertitude du capteur,
le plan actuel contient **99 vues sur 50 façades**. Les 29 propositions restantes
sont explicitement listées comme non accessibles dans les limites et clearances
autorisées : 14 façades entières et une seconde vue d'une autre façade.

Le parcours garde les vues d'un bâtiment ensemble et choisit le prochain
bâtiment selon la distance. Il visite les quatre quadrants de la mini-ville.
Il s'agit des façades accessibles à la hauteur d'inspection configurée,
pas d'une certification photogrammétrique de chaque surface, toit ou intérieur.

`coverage_plan.json` conserve les identifiants et exclusions.
`preflight_city_coverage.py` vérifie toutes les routes statiques successives
avant armement et écrit `coverage_preflight.json` ; un échec empêche le décollage.
Les obstacles en ligne restent contrôlés pendant le vol.

### Raccordement A* et suivi

L'ancienne recherche choisissait un seul arrondi du départ. Cet arrondi pouvait
être occupé alors que la position exacte était libre. La recherche essaie
maintenant plusieurs connexions balayées depuis la position exacte.

Les essais intégrés ont ensuite révélé deux variantes : une bande de façade
libre sans multiple de 50 cm, puis un départ légèrement hors de la marge de
commande après suivi d'un waypoint de bord. La grille conserve maintenant les
plans exacts du départ, de la destination et des limites de commande. Elle ne
téléporte jamais le départ à travers un obstacle.

Les routes planifiées réservent 0,3 m supplémentaires autour des obstacles et
des toits, ainsi que 0,2 m d'incertitude autour des volumes statiques pour
anticiper la quantification des voxels. Si un point devant une façade ne laisse
pas cette réserve, le générateur cherche aussi une vue oblique depuis un coin
de rue, avec la même cible et une distance caméra maximale de 5 m.
Le premier raccordement peut sortir de cette réserve supplémentaire
avec la clearance nominale, mais tous les segments restent vérifiés. Le seuil
réel de collision n'est pas diminué. La vitesse d'inspection est 1 m/s.

### Repères physiques et réception de télémétrie

L'essai `full_inspection_20261025_130928_19153` a isolé un autre défaut :
le contrôle de stabilisation utilisait la vitesse et la position EKF MAVROS,
alors que les obstacles, les façades et la caméra étaient dans le monde fixe
Gazebo. Sur 1 185 échantillons de stabilisation, la vitesse EKF n'était jamais
sous 0,25 m/s ; la vitesse physique moyenne était pourtant de 0,052 m/s,
avec un maximum de 0,108 m/s. L'altitude estimée divergeait d'environ 1,5 m.
Le résultat est conservé dans `stabilization_audit.json`.

Le profil v2 utilise maintenant explicitement la pose/vitesse physique Gazebo
pour la navigation, la sécurité, la stabilisation et la qualité des captures.
`navigation_frames.py` convertit chaque commande monde fixe en repère local
PX4 à partir de l'écart courant des deux poses ; PX4 reste responsable du vol.
Un correcteur borné compense le biais statique, sans accumulation en transit.
Les données EKF brutes, GPS, IMU et batterie sont toujours enregistrées.
La TF `map -> odom` reflète l'écart estimé, sans identité statique concurrente ;
RTAB-Map conserve sa cartographie sans publier cette même TF.
Cette utilisation de vérité terrain est spécifique à la simulation configurée,
et ne remplace pas une localisation physique en déploiement réel.

L'essai `full_inspection_20261025_134910_21715` a ensuite atteint 18 vues avant
une fausse alerte `Position telemetry stale`. Le bag finalisé montre que le
flux physique n'a jamais eu plus de 109 ms d'interruption : les callbacks de
réception étaient retardés dans le groupe exclusif du contrôleur. Ils ont été
séparés de la boucle de commande. La trace graphique est bornée à 2 000 points
et publiée à 2 Hz hors callback de télémétrie. Le seuil de péremption de 2 s
reste actif ; les prochains motifs indiquent l'âge et le seuil exacts.

L'essai `full_inspection_20261025_140250_23238`, arrêté volontairement après
13 vues sans échec de waypoint, a confirmé que les acquittements de captures
pouvaient aussi attendre dans ce groupe exclusif. Les événements de batterie,
état PX4, plan et acquittement sont maintenant reçus séparément, puis appliqués
par une file sérialisée dans le contrôleur. Cela garantit la réception sans
mutation concurrente des routes. Les heartbeats sont limités à 1 Hz et les
changements d'état restent publiés immédiatement. Un test ROS réel vérifie la
livraison d'acquittement pendant une publication de commande artificiellement
ralentie à 150 ms pour une période de 50 ms.


### Comptabilité et fin de mission

Le registre des waypoints accomplis est indépendant de la liste temporaire.
Un waypoint ne devient accompli qu'après une capture/inférence acquittée.
Un échec de route est différé derrière le travail restant, puis réessayé jusqu'à
trois fois. Il ne devient jamais une réussite parce qu'il a été retiré de la liste.

La clôture vérifie les waypoints, bâtiments, captures, revisites et confirmations.
Un blocage définitif après tentatives produit un retour de sécurité avec motif
explicite, et non `COMPLETE`. La fin normale lance une route de retour validée,
puis l'atterrissage et le désarmement.

Les transitions sont journalisées : décollage, navigation, stabilisation,
capture, détection, planification/revisite, confirmation, retour, atterrissage,
fin ou secours. Tout arrêt émet `[MISSION] Stopping because: ...` ; le lanceur
affiche cette raison au lieu du seul message générique.

### Qualité des images et YOLO

- Seuil de diagnostic **0,25**, IoU **0,45**, sans modification des poids.
- Inférence sur `cuda:0`, contrôle strict de la RTX 4060 conservé.
- Images BGR `uint8`, calibration, profondeur, horodatage et coordonnées d'origine
  restent vérifiés ; resize/normalisation sont réalisés par Ultralytics.
- Les journaux distinguent les boîtes après NMS à un plancher de diagnostic
  **0,05**, les boîtes au-dessus de **0,25**, puis les observations localisables.
  Les « détections brutes » du nouveau rapport utilisent ce plancher explicite.
- Chaque capture journalise résolution, profondeur moyenne, percentile 10 et
  validité ; une image rejetée est conservée dans `inspection_frames/rejected/`
  avec son JSON, sans être publiée comme une anomalie.
- Une vue sans détail ou trop proche déclenche une tentative de recul ou de vue
  oblique de la même façade, après validation du nouveau segment. Une façade
  haute sans détail à la hauteur initiale déclenche aussi un recadrage vertical
  de son bord supérieur, sans changer son identifiant de vue ; le point, sa
  visibilité et la montée sont validés avant déplacement.
- Une boîte rejetée par la localisation ne transforme plus une capture achevée
  en échec de navigation. Le rejet reste compté et archivé dans les topics.
  Une confirmation non localisable reste une tentative invalide, jamais une
  confirmation négative automatique.

Les classes réelles des poids `yolo_earthen_v11.pt` restent :
`crack`, `leakage`, `abscission`, `corrosion`, `bulge`.
Le manifeste de données décrit trois autres classes ; l'avertissement est
conservé, sans remappage arbitraire. Cette divergence n'explique pas l'absence
d'inférence dans l'archive signalée.

### Batterie et délais

Le profil v2 utilise avertissement 25 %, retour 15 %, critique 10 %.
Au-dessus de 15 %, la batterie ne clôture pas l'inspection. À la réserve, le
retour est planifié ; au niveau critique, l'atterrissage est prioritaire.
Début et fin de batterie figurent dans le résumé.

`MISSION_TIMEOUT` reste à **0** par défaut. Les délais locaux restent distincts :
recherche A* de 4 s par tentative, attente de planification 45 s, stabilisation
45 s maximum et acquittement capture/inférence 120 s. Ils ne constituent pas
une durée globale de visite de la ville et ne produisent pas une réussite.

## Architecture conservée et flux final

```mermaid
flowchart TD
  L[run_full_inspection.sh : choix GLB et profil] --> P[16 bâtiments / 50 façades accessibles]
  P --> F[Prévalidation de toutes les routes]
  F --> N[PathFollower : registre des vues et phases]
  N --> G[NavigationGuard : geofence, volumes GLB, voxels, A*]
  G --> C[Conversion monde fixe vers ENU local PX4]
  C --> X[PX4 / Gazebo]
  X --> T[Pose physique et TF caméra cohérentes]
  T --> N
  N --> V[Stabilisation, nouvelle exposition RGB-D]
  V --> Q[Qualité, calibration, BGR et horodatages]
  Q --> Y[YOLO cuda:0 / classes et seuils explicites]
  Y --> A[Localisation 3D et registre spatial unique]
  A --> R[File de revisites après couverture initiale]
  R --> N
  A --> B[Confirmation ou rejet / rapport et photos]
  B --> E[Contrôle de toutes les files et vues accomplies]
  E --> H[Retour validé, atterrissage et désarmement]
```

Les rosbags, vidéos, GPS, IMU, batterie et données brutes MAVROS restent
collectés. Les nouveaux CSV physiques permettent de comparer le mouvement
réel et l'estimation au lieu de mélanger leurs repères.

## Fichiers de cette correction

Nouveaux :

- `scripts/navigation/city_coverage.py`
- `scripts/navigation/preflight_city_coverage.py`
- `scripts/analysis/audit_mission_stop.py`
- `scripts/analysis/audit_navigation_execution.py`
- `scripts/analysis/audit_stabilization.py`
- `scripts/navigation/navigation_frames.py`
- `tests/navigation/test_navigation_frames.py`
- `tests/navigation/test_telemetry_visualization.py`
- `tests/navigation/test_city_coverage.py`
- ce document.

Modifiés :

- `config/environments/moroccan_mini_city_v2.yaml`
- `scripts/navigation/{coverage_planner,path_follower,tf_bridge_node,planner_3d}.py`
- `scripts/navigation/safety/{config,obstacles,ros_guard,trajectory,validation,visualization}.py`
- `scripts/run_full_inspection.sh`
- `scripts/analysis/{validate_inspection_run,analyze_rosbags,audit_frame_consistency,audit_capture_chain}.py`
- `src/uas_earthen_inspection/launch/inspection_pipeline.launch.py`
- `src/uas_earthen_inspection/uas_earthen_inspection/{anomaly_tracking,managed_inspection,detection_node,per_waypoint_capture_node}.py`
- `src/uas_earthen_inspection/test/{test_inspection_lifecycle,test_managed_inspection}.py`

Les modifications non commitées déjà présentes dans le dépôt ont été conservées.

## Tests et commandes reproductibles

**130 tests unitaires réussis** avant le dernier essai intégré. Les régressions
ajoutées vérifient notamment les 16 bâtiments du vrai GLB, les quatre quadrants,
le yaw vers la façade, les passages étroits, l'erreur de suivi au départ, la
séparation échec/réussite et la poursuite avec 60–90 % de batterie.

```bash
docker run --rm --network none --entrypoint bash \
  -v "$PWD:/workspace:ro" uas/sim_stack:latest -lc \
  'source /opt/ros/humble/setup.bash; cd /workspace; python3 -m pytest -q tests/navigation src/uas_earthen_inspection/test -p no:cacheprovider'

bash scripts/run_full_inspection.sh
# Sélectionner 3) environments/moroccan_mini_city_v2.glb
```

Commande utilisée pour le même menu sans fenêtre Gazebo :

```bash
printf '3\n' | HEADLESS=1 bash scripts/run_full_inspection.sh
```

Suivi en direct, sans ouvrir la base SQLite en cours d'écriture :

```bash
tail -f rosbags/RUN/navigation.log rosbags/RUN/yolo.log
cat rosbags/RUN/anomalies/inspection_report.json
```

Après clôture du bag seulement :

```bash
docker exec uas_sim bash -lc \
 'source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/analysis/audit_mission_stop.py /home/uas/rosbags/full_inspection_20261025_113358_9035 --output /home/uas/rosbags/full_inspection_20261025_113358_9035/early_stop_audit.json'

docker exec uas_sim bash -lc \
 'source /opt/ros/humble/setup.bash; python3 /home/uas/scripts/analysis/audit_navigation_execution.py /home/uas/rosbags/RUN --output /home/uas/rosbags/RUN/navigation_execution_audit.json'
```

Le résumé plat est `rosbags/RUN/mission_summary.json`, le registre détaillé
`anomalies/inspection_report.json`, et le rapport lisible
`anomalies/inspection_report.md`. Les photos dédiées sont dans
`inspection_frames/`, puis `anomalies/ANOM_xxx/{initial,revisit}.jpg` lorsqu'un
candidat localisé est revisité.

## Transparence des essais intermédiaires

Les essais incomplets sont conservés ; aucun n'est présenté comme une réussite.
Ils ont révélé la marge de suivi insuffisante, les corridors absents de la
grille et les vues uniformes reprises au même endroit. L'essai
`full_inspection_20261025_120706_12299` a été arrêté volontairement pour corriger
le planificateur avant d'aller dans deux passages problématiques.

L'essai `full_inspection_20261025_124405_16470` a réalisé 41 vues sans échec de
capture avant un conflit de clearance de maintien près d'une façade extérieure.
Il a permis d'identifier la réserve perdue par la quantification des voxels.
Les modifications de réserve et de vues obliques ont été validées par les tests
et par la vérification des 99 trajets du plan révisé, avant le nouvel essai.

Une lecture de diagnostic SQLite lancée pendant l'essai
`full_inspection_20261025_121512_13636` a aussi bloqué l'enregistreur. Son bag
a été réindexé et exporté hors ligne, sans suppression des données. Les outils
d'audit vérifient maintenant la présence du fichier de finalisation avant toute
lecture. Les autres diagnostics en direct utilisent les journaux et le JSON
écrit atomiquement par le registre.

Les résultats du dernier vol sont à rapprocher de son `mission_summary.json`,
de `validation.json` et de l'audit de trajectoire, pas seulement d'un message
de fin dans le terminal.


## Essai complet intermédiaire 141221

`full_inspection_20261025_141221_25046` a parcouru toutes les cibles initiales :
98 vues ont été acquittées, une (`WP_0045`, façade avant de `BUILDING_013`)
a échoué au contrôle de détail après trois images. Le vol a ensuite exécuté
la revisite de `ANOM_001`, avec une première confirmation non localisable
réessayée, puis une seconde observation associée à la même anomalie.
Le modèle a confirmé `crack` (initiale 0,411, confirmation 0,484).
Cette confirmation est un accord de deux prédictions, pas une annotation de
vérité terrain ou une certification de fissure physique.

Le retour n'a commencé qu'après vidage des files, avec le motif précis
`work_blocked_after_retries: failed_waypoints=1, unresolved=0`.
L'atterrissage et le désarmement ont été observés. Ce vol reste **INCOMPLETE**,
et n'est pas présenté comme la validation finale.
La photo de la vue échouée montre une paroi uniforme à plus de 3 m de distance,
avec peu de détail dans le champ ; le recul horizontal ne pouvait pas faire
apparaître le bord supérieur. Cela a motivé le recadrage vertical sécurisé.


Audit physique de l'essai 141221 (`navigation_execution_audit.json`) :
67 127 échantillons, zéro sortie des limites physiques, zéro conflit avec la
clearance nominale des volumes statiques, zéro conflit avec l'enveloppe de
collision de 0,5 m. La marge intérieure a été franchie sur 968 échantillons,
avec des récupérations de limite enregistrées ; ces franchissements de réserve
ne sont pas dissimulés comme une marge parfaite.
Le résumé final de cet essai compte 100 inférences, 48 boîtes au plancher de
0,05, une candidate, une observation fusionnée de confirmation, une revisite
terminée et une anomalie confirmée par le modèle.
