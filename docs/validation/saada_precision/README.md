# Retour Saada : run 154659_17409

Le run termine ses deux points et conserve deux JPEG valides, avec zéro anomalie
YOLO. Le travail de la sortie est terminé ; son retour échoue. Le checkpoint
compatible garde **7 points distincts acquis, 1 621 restants**, sans effacer les
preuves ni l'historique. Le GLB, le YAML et le JSON de scène ne sont pas modifiés.

## Mesures confirmées

`landing_measurements.json` aligne les événements du journal et les CSV issus du
bag, sur leurs temps de réception. Les écarts de réception sont enregistrés par
échantillon. Le contrôleur utilise directement la pose physique Gazebo translatée
par world_to_odom = (-54.496194348, 43.707201034, -0.754157243) m. La pose MAVROS
locale sert uniquement à la conversion de commande ; elle n'est pas la pose de
navigation physique. La pose de navigation est celle de l'origine modèle, sans
l'offset base_link/caméra.

| Événement | Gazebo monde (m) | Erreur XY (m) | Vitesse XY (m/s) |
|---|---|---|---|
| Premier HOME_GATE | voir JSON | 0,161974 | 0,133915 |
| Dernier HOME_GATE | (53,9212 ; -44,1105 ; 4,5247) | 0,135710 | 0,163959 |
| Demande AUTO.LAND | (53,8570 ; -44,0938 ; 4,5370) | 0,171055 | 0,161275 |
| AUTO.LAND confirmé | (53,7670 ; -44,0652 ; 4,5303) | 0,241996 | 0,204936 |
| Après 3 s | (53,6213 ; -43,7380 ; 4,3520) | 0,460519 | 0,111245 |
| Après 6 s | (53,6470 ; -43,6171 ; 3,1447) | 0,520746 | 0,070801 |
| Au sol | (53,544847 ; -43,487526 ; 0,011996) | 0,685415 | 0,000058 |

La dernière cible odom est le centre H à l'altitude de retour :
(-0,496194 ; -0,292799 ; 3,745843), équivalent monde (54 ; -44 ; 4,5).
La dernière consigne PX4 journalisée avant la demande est
(-0,797 ; 0,110 ; 5,435) m ENU local. Les consignes sont journalisées avec
throttling ; le JSON donne leur date et ne les présente pas comme une mesure
exactement simultanée. À la demande, la position physique utilisée par le
contrôleur est environ (-0,6392 ; -0,3866 ; 3,7828) odom.

L'écart odom → estimateur vaut environ (-0,176 ; 0,489 ; 1,539) m à la demande,
(-0,030 ; 0,484 ; 1,317) à confirmation, puis (0,061 ; 0,109 ; -0,553) après 3 s.
Il continue de varier pendant la descente. Aucun saut de pose locale de plus de
0,3 m en moins de 0,1 s n'apparaît dans les CSV. Le log PX4 contient une alerte
`time jump ... Resetting time synchroniser`, sans date permettant de la rattacher
à cet événement. Ce message ne prouve pas une réinitialisation EKF ; aucune
réinitialisation EKF à la transition n'est confirmée.

Le seuil final n'est pas dépassé avant AUTO.LAND. Le franchissement apparaît
pendant sa descente, après l'arrêt des corrections physiques OFFBOARD. Le gate
précédent utilisait la vitesse 3D doublement lissée (<0,25 m/s), alors que la
vitesse XY réelle enregistrée à la demande est encore de 0,161 m/s. Il transférait
le contrôle à 4,54 m monde, laissant une longue descente dans le repère estimateur.

## Correction

Le planificateur et PathFollower existants sont conservés. Au H seulement :

- Centrage <0,10 m XY et vitesse XY <0,08 m/s, vitesse verticale <0,10 m/s,
  altitude à moins de 0,15 m de la référence, pendant 2 s continues. Une perte de
  condition ou un trou de callbacks >0,25 s réinitialise cette confirmation.
- Descente OFFBOARD de 0,20 m/s maximum pour la rampe de consigne, avec une avance
  verticale limitée à 0,15 m sur la pose physique. Une perte de centrage suspend
  la descente. La pose, la vitesse physique et la pose locale doivent rester
  fraîches ; aucun nouveau lissage du module de vitesse n'autorise l'approche.
- Conversion ENU courante à partir de la pose physique, avec freinage borné sur
  la vitesse physique. Cela supprime le retard de la translation slewed pendant
  cette approche, tout en conservant l'adaptateur existant ailleurs et son
  comportement au décollage.
- AUTO.LAND reçoit seulement les 0,35 m finaux au-dessus de la hauteur de contact,
  après une seconde stabilisation centrée de 2 s. Cela correspond ici à
  z monde=0,370 m, pas à une altitude odom positive ajoutée au mauvais repère.

La traversée du plancher virtuel est limitée au cylindre H de rayon 0,40 m,
avec les limites XY et hautes, la fraîcheur télémétrie/carte, les obstacles
statiques/dynamiques et le segment complet vers le H bas toujours contrôlés.
Le contrôle vérifie aussi les volumes bruts, sans exempter un mur ou un objet.
Le délai d'approche est borné à 180 s. `home_corridor_check.json` confirme le
couloir haut, sous le plancher et bas avec **408 collisions réellement chargées**.
Le seuil final demeure **strictement inférieur à 0,5 m**.

Les événements HOME_APPROACH, HOME_HANDOFF et HOME_STATE donnent la pose monde,
odom, estimateur local, les commandes, vitesses et modes lors du transfert et
pendant AUTO.LAND. La vitesse physique ci-dessus vient du pont Gazebo ; elle
n'est plus passée par le second lissage du module `_speed` pour autoriser le H.

Ces changements sont validés localement ; leur résultat en vol n'est pas attesté.

## Rapports et couverture

`corrected_run_status.json`, recalculé sans écraser les fichiers originaux, donne :

- inspection_result.status = completed, 2/2 points ;
- return_result.status = failed ; reason = landing_outside_H ; erreur = 0,6854152106 m ;
- initial_return_reason est conservé séparément ;
- buildings_visited = 1 ; buildings_inspected = buildings_completely_covered = 0.

La complétude d'un bâtiment est comparée à tous ses points dans l'inventaire de
campagne, y compris les observations validées des sorties précédentes. La fin
du travail courant n'attend pas la complétude des 16 bâtiments pour autoriser
son retour. Les façades complètes, partielles et non visitées sont aussi séparées.

L'audit conserve les sept points du checkpoint
`rosbags/saada_campaign_d72376fbab3ef62a/coverage_checkpoint.json`.
Le bilan global reste **0 bâtiment complet, B13 partiel, 15 non visités** ;
**0 façade complète, FAC4 de B13 partielle, 63 non visitées**. Les sept points
sont sur le même niveau de cette façade. Les 224 appartements restent à confirmer,
sans attribution inventée de leurs surfaces extérieures.

## Tests et tentative réelle

Voir `tests.log` : **93 tests réussis, 4 tests ROS sautés** (97 recensés). Elles couvrent la mesure du run,
les confirmations continues, le rejet de la vitesse observée au précédent
transfert, la suspension de descente, le transfert bas, la sécurité du couloir,
la conversion de repères, la séparation des rapports et la couverture partielle.
Les tests ROS sautés sont indiqués ; aucun vol n'est simulé par ces tests.

Commande de sortie courte réellement tentée :

```bash
SAADA_TEST_MODE=1 SORTIE_MAX_POINTS=2 CAMPAIGN_MAX_SORTIES=1 bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Résultat : accès refusé à `/var/run/docker.sock`, avant lancement du SITL.
`two_point_attempt.log` contient le journal réel de cette tentative. Aucun nouveau
vol, JPEG ou atterrissage corrigé n'a pu être vérifié. Les sept points sont
conservés. La campagne normale n'a pas été lancée, car le nouveau test court
n'est pas validé en vol et Docker bloque la simulation.

Depuis un terminal WSL ayant accès à Docker, rejouer d'abord la commande courte.
Après deux captures et un atterrissage confirmé avec erreur <0,5 m, lancer :

```bash
bash scripts/run_full_inspection.sh
# Choisir 4, Résidence Saada.
```

Cette commande reprendra les points restants et enchaînera les sorties, avec
checkpoint après chaque sortie et arrêt sur retour raté. Le test court n'est
pas une validation de l'inspection complète des 16 bâtiments et 64 façades.

Fichiers modifiés pour cette correction : scripts/navigation/flight_gates.py,
path_follower.py, navigation_frames.py, safety/ros_guard.py, exterior_coverage.py,
saada_sorties.py, scripts/analysis/write_run_status.py, scripts/navigation/README.md,
tests/navigation/test_campaign_progress.py. Nouveaux fichiers :
scripts/analysis/audit_saada_landing.py, tests/navigation/test_home_precision.py
et les preuves de ce dossier. Les modifications locales préexistantes et les
journaux originaux sont conservés.
