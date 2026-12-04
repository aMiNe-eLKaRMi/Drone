# Campagne Saada : diagnostic et validation locale

Le vol corrigé reste à valider : Docker refuse l'accès à `/var/run/docker.sock`.
Les tentatives courte et menu 4 n'ont armé aucun véhicule. Aucune nouvelle preuve
d'atterrissage au H n'est disponible.

## Premiers franchissements confirmés

Toutes les positions/consignes suivantes sont en ENU odom ; la pose de navigation
vient de Gazebo et de la translation fixe du run. La consigne publiée vers PX4
est en ENU map local, après conversion. Les premières récupérations réussissent ;
les arrêts définitifs surviennent à WP_0002 et WP_0006 respectivement.

| Run | Premier point | Pose mesurée odom (m) | Plancher odom (m) | Vitesse physique (m/s) | vz (m/s) |
|---|---|---|---|---|---|
| 151019_6019 | WP_0001 | (-4.903707, -5.481850, 2.351508) | 2.357741 | 0.280775 | -0.269113 |
| 151650_8810 | WP_0003 | (-5.167714, -2.211488, 1.901624) | 1.913051 | 1.024095 | -0.106336 |

Les vitesses proviennent des échantillons CSV les plus proches (écarts de réception
4,4 ms et 14,3 ms). Les anciens logs ne journalisent pas la consigne au même
callback : dernières commandes disponibles 1,89 s et 1,57 s avant le déclenchement :

- 151019 : cible odom (-5.006,-5.428,2.808), cible PX4 (-4.986,-5.533,1.153).
- 151650 : cible odom (-4.950,-1.505,2.363), cible PX4 (-5.001,-1.425,2.621).

`run_audit.json` contient tous les déclenchements, seuils, référentiels,
translations, poses PX4, vitesses, commandes et résultats d'atterrissage.
Dans les deux cas, le plancher physique vaut 2 m monde : il est franchi de
6,23 mm et 11,43 mm. Le contrôle exact est `NavigationGuard.monitor` →
`Recovery.update` ; le délai est monotone et reste de 20 s.

## Causes et corrections

Les trajets prévus ne franchissent pas les limites : tous les segments archivés
sont libres dans les 408 collisions réellement chargées depuis `world.sdf`.
Le H est autorisé en XY, sa verticale décollage/approche est libre avec
l'exemption de plancher réservée à ce couloir. Les ratios temps simulation/temps
mural sont 0,964 et 0,980 ; les horloges progressent. Ces vérifications ne prouvent
pas l'absence de toute latence, mais n'indiquent pas de blocage d'horloge causal.

Le contrôleur conservait une intégrale de trim d'une cible à la suivante.
Le premier run porte encore -0,485 m de trim au premier franchissement ; pendant
l'échec définitif les deux runs saturent à +0,5 m sans rattraper le décalage
physique/estimateur. Le transform figé ajouté auparavant ne suffit donc pas à
assurer la position physique. La nouvelle correction utilise l'écart de repères
mesuré, avec une variation limitée à 0,1 m/s par axe et sans intégrale de cible.
L'adaptation reste bloquée au sol pendant le décollage pour éviter la poursuite
rapide de l'estimateur observée dans le run du 6 novembre. Son efficacité en vol
n'est pas encore démontrée.

La récupération visait seulement 0,25 m à l'intérieur pour une erreur de suivi
réservée de 0,4 m : elle vise désormais au moins tracking_margin + 0,15 m à
l'intérieur, sans modifier la clôture, et garde le cap mesuré au lieu de commander
brusquement yaw=0. Collisions, télémétrie fraîche, réduction de vitesse et délai
restent contrôlés. Les diagnostics ajoutent vitesse, consigne, point et repère.

Le retour attend une pose H stable (vitesse <0,25 m/s et confirmation continue)
avant AUTO.LAND. Le maintien du dernier objectif continue pendant cette attente ;
une dérive hors de sa tolérance provoque une nouvelle planification. La précision
finale <0,5 m doit encore être démontrée en simulation.

## Campagne et conservation

Le menu normal affiche bien Saada en choix 4. MISSION_PROFILE vaut complete par
défaut ; le YAML sélectionne all_exterior et ground_truth_navigation. Aucun filtre
de bâtiments/façades/niveaux n'est présent. La source JSON décrit 16 bâtiments,
64 façades, 56 niveaux et 224 appartements. `plan_summary.json` compte 1 628 vues.
Les overrides géométriques explicites restent dans le lanceur et sont archivés
dans la configuration effective. Le profil caméra exploration conserve sa distance
d'observation ; il ne remplace plus les niveaux de la campagne par une hauteur unique.

SORTIE_MAX_POINTS et CAMPAIGN_MAX_SORTIES ne s'appliquent qu'avec SAADA_TEST_MODE=1.
MISSION_PROFILE=short est aussi un choix explicite de test. La campagne normale
sélectionne suivant les distances, le temps par capture et le budget SITL de
600 s par défaut, puis revérifie le budget avec les routes incluant collisions
et retour. Le test local normal sélectionne 25 points, estimation 510,1 s.
`normal_preflight.log`, `normal_preflight.json` et `normal_sortie_plan.json`
contiennent les résultats. Le budget est une hypothèse de planification, pas une
mesure d'autonomie ; le retour batterie existant reste actif. Le budget de temps
est également surveillé en vol avec une réserve de retour.

Après atterrissage confirmé, l'arrêt puis le redémarrage de PX4/Gazebo recréent
l'état initial de batterie SITL. Aucune sortie automatique ne suit un retour raté.

Les anciens checkpoints restent intacts. Le nouveau checkpoint compatible avec
les versions actuelles GLB/YAML/JSON/caméra est :

`rosbags/saada_campaign_d72376fbab3ef62a/coverage_checkpoint.json`

Les six fichiers se décodent et les six poses sont à moins de 0,3 m des poses
caméra prévues (0,118 à 0,297 m). Cela donne cinq points distincts : le premier est
dupliqué. Les hashes, références, poses et états d'acceptation sont conservés dans
observations ; last_return est séparé de completed. Les runs originaux ne sont
pas modifiés. Lors d'une reprise, les preuves sont vérifiées à nouveau. Une photo
corrompue ou mal rattachée n'élimine pas son point du travail restant.

Bilan acquis : **0 bâtiment complet, B13 partiel, 15 non visités**, une façade et
un niveau partiellement photographiés, 5/1 628 points, 1 623 restants. Les 224
appartements restent à confirmer : les marqueurs ne donnent pas l'attribution
des portions extérieures. Aucune association n'est inventée. Les deux anciens
rapports ont raw_detections=0 : leurs photos prouvent le fonctionnement sans
anomalie YOLO. Les zones inaccessibles sont rapportées séparément ; aucune
n'apparaît dans ce plan nominal, ce qui ne garantit pas l'accessibilité en vol.

## Exécutions réalisées

`tests.log` donne les suites locales : 81 tests réussis, 4 tests ROS sautés (85 recensés). Les modules
ROS/pytest ne sont pas installés sur l'hôte ; les tests ROS ne sont pas exécutés.
La vérification Python et bash, l'audit des six JPEG et le prévol des deux prochains
points avec retour sont exécutés localement. `short_preflight.json` contient
2 routes validées, 0 échec et la route de retour (408 collisions).

Les tentatives de vol sont consignées dans `two_point_attempt.log` et
`menu_4_attempt.log`. Le second journal prouve le chemin menu → choix 4 → campagne,
puis le blocage Docker. Aucun journal de retour réussi ne peut être fourni.

Depuis un terminal WSL ayant accès à Docker, valider d'abord :

```bash
cd /home/amine/Project/Autonomous-Drone-Inspection
SAADA_TEST_MODE=1 SORTIE_MAX_POINTS=2 CAMPAIGN_MAX_SORTIES=1 bash scripts/run_full_inspection.sh
# Choisir 4 ; contrôler deux nouveaux JPEG validés et landing_result.horizontal_error_m < 0.5.
```

Puis lancer sans variables de test :

```bash
bash scripts/run_full_inspection.sh
# Choisir 4.
```

Le journal réel du prochain retour sera dans `rosbags/full_inspection_<date>_<pid>/navigation.log`,
avec HOME_GATE, RETURN_TRIGGER et LANDING_RESULT. Le bilan global est
`rosbags/saada_campaign_d72376fbab3ef62a/exterior_coverage.json`.

Fichiers de code touchés pendant cette tâche : navigation_frames.py,
safety/recovery.py, safety/ros_guard.py, path_follower.py, saada_sorties.py,
preflight_city_coverage.py, exterior_coverage.py, capture_evidence.py,
per_waypoint_capture_node.py, run_full_inspection.sh, audit_saada_campaign.py,
scripts/navigation/README.md et les tests navigation correspondants. Les autres
modifications présentes au départ n'ont pas été annulées.
