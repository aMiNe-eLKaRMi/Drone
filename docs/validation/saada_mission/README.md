# Mission automatique Saada — diagnostic et correction

La commande de lancement reste :

```bash
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

La configuration par défaut demande maintenant toute la couverture extérieure,
avec les références Résidia et le retour au H. **Les changements de code et le
plan sont validés hors vol. La correction en vol n'est pas encore validée** : les
deux lancements demandés échouent avant Gazebo sur l'accès au socket Docker.

## Diagnostic sur les données réelles

Dernier run **Saada** : `rosbags/full_inspection_20261106_174219_12699/`.
Le run plus récent `174857_15517` est Mini City V2, pas Saada. Le fichier
`environment_source.txt`, le profil effectif et les plans de chaque run ont été
contrôlés. Le GLB du dernier Saada porte le SHA256
`c7aaf2cc245ae1badfede8e2df5a8a2178e384de613ee2cdaf2b360ac975ae4a`.
Le modèle et les modifications locales de rendu restent conservés.

Saada n'était **pas** en `legacy_facade` dans ce run. Elle utilisait déjà
`coverage_mode=buildings`, mais le profil importé était `saada_h_short_v1` :
B13 seulement, façade FAC4 seulement, altitude 4,5 m seulement. Le plan avait
1 point. Le suiveur reçoit explicitement « Coverage path received: 1 waypoints »
puis « Building SAADA-PREVIEW-42-B13 ... waypoint=1/1 ».

Après le décollage :

- index actif : WP_0001 ; zéro point d'inspection terminé ;
- cible en odom de ce run : `[-5.093956, 0.329444, 3.767308]`, yaw pi rad ;
- vol OFFBOARD, armé ; le suivi reste en NAVIGATING avant toute capture ;
- distances relevées à la cible : 5,08 m, 8,77 m, 12,40 m puis 2,31 m ;
- écart entre yaw estimé PX4 et yaw physique : notamment +76,1° et -82,8° ;
- arrêt explicite : **`Current position conflicts with updated obstacle clearance`** ;
- zéro capture, zéro inférence, zéro point terminé ; état final enregistré
  AUTO.RTL, encore armé. Le MP4 lisible de ce run ne prouve pas un atterrissage.

`before_telemetry.json` contient les échantillons décodés directement du bag
SQLite (PoseStamped CDR little endian), le plan et le changement de repère. Les
positions nommées `physical` sont dans l'odom fixe issu de Gazebo, pas dans le
repère monde brut : `world_to_odom=[-54.147746,43.957350,-0.732692]`.
Les trois topics comparés sont `/navigation/vehicle_pose`,
`/uas1/local_position/pose` et `/uas1/setpoint_position/local`.

L'incohérence de commande est démontrée dans l'adaptateur : il appliquait la
rotation odom -> PX4 au **yaw**, mais laissait l'erreur XY sans rotation.
Avec un écart de repère de 90°, une erreur physique vers X commandait donc un
mouvement physique vers Y. Le code applique maintenant la même transformation
rigide aux positions et au cap, comme le TF map/odom existant.
Ce défaut est compatible avec la dérive et la rotation enregistrées ; le vol
après correction reste à observer pour confirmer la disparition du symptôme.
Le bag montre également de fortes variations de l'estimation verticale : la
stabilité EKF réelle doit rester surveillée, elle n'est pas validée par les tests
mathématiques de l'adaptateur.

Il n'y a pas de balayage circulaire volontaire identifié dans cette phase.
Le verrou n'était pas une attente de détection YOLO ni un problème de plan vide :
la position cible n'était pas atteinte. Le seuil de position reste 0,2 m ; la
stabilisation de capture utilise 0,3 m, 8° et une vitesse <0,25 m/s. Les calculs
de yaw restent en radians, avec `math.remainder(...,2*pi)` pour traverser ±pi.
Les topics et consignes ROS MAVROS sont en ENU ; aucune seconde inversion NED
n'a été ajoutée. La conversion MAVROS ENU/NED reste celle de la pile existante.
Le cap de décollage est désormais celui de `spawn_pose`, au lieu du +Y hérité
par défaut de l'ancienne scène de mur.

## Chaîne de mission corrigée

1. Sélection du GLB et de `config/environments/residence_saada.yaml`.
2. Copie du GLB/JSON vérifié dans le run, profil effectif puis alignement odom.
3. Plan existant `city_coverage.building_inspection_plan` : bâtiments du GLB,
   façades Résidia, grille de vues par façade et étage du nouveau JSON.
4. Précontrôle des segments avec le A* et les volumes de collision existants.
   Si le budget A* est épuisé, réutilisation de corridors déjà validés et
   raccourcis dont chaque segment est revérifié ; aucune marge n'est réduite.
5. Sauvegarde d'un seul `coverage_plan.json`, avec empreinte de configuration et
   du plan, trajets validés et retour. Les vues non accessibles restent décrites
   avec leur motif. Absence de points utiles ou de retour sûr : refus d'armement.
6. CoveragePlanner lit ce fichier et publie métadonnées, Path et paires caméra/cible.
   Il ne régénère plus un second plan différent après le précontrôle.
7. PathFollower vérifie nombre, XYZ, yaw et empreintes avant l'armement. Il suit
   les trajets avec la vérification dynamique des obstacles, attend la position,
   le cap, la stabilité, puis la capture et son résultat.
8. Une capture `processed` fait avancer même avec zéro détection. Les rejets sont
   bornés, les points inatteignables sont différés puis marqués en échec après le
   budget existant. Une stabilisation impossible est consignée et le point suivant
   est essayé. Un service capture/inférence sans réponse est une panne critique :
   retour demandé après 120 s. Les attentes de fin de traitement sont aussi bornées.
9. Retour par le suivi existant au même XY que le départ H, puis AUTO.LAND.
   Le succès exige un drone posé et désarmé, une pose fraîche et une erreur
   horizontale au H <=0,5 m. Les retours de sécurité et réserves batterie restent
   actifs ; un retour anticipé laisse des vues non photographiées dans le bilan.

`[PLAN]` permet de comparer le digest publié et celui reçu. `[PROGRESS]` journalise
WP actif, nombre restant, position, distance, cap prévu/mesuré, écart de cap, mode,
armement, phase et verrou. `[COMMAND]` expose la consigne en odom et en ENU PX4.
`[PROGRESS] finished ...` annonce le résultat et le passage au point suivant.
La stabilisation et les échecs ne peuvent plus rester indéfiniment silencieux.

## Plan, géométrie et suivi extérieur

Inventaire vérifié : **16 bâtiments, 64 façades, 56 étages, 224 appartements**.
Le géorepérage Saada s'étend au nord jusqu'à Y=62 m pour inclure la résidence
complète. Sa limite basse Z passe à 0 m, avec marges de sécurité toujours actives,
pour permettre l'observation des étages bas. Les hauteurs et les bâtiments ne
proviennent pas de Mini City.

Les points sont regroupés par bâtiment, puis façade et hauteur. Le pas tient
compte du champ caméra et de la distance minimale permise. Un étage bas n'est
accepté que si sa hauteur cible reste dans le champ vertical de la caméra
horizontale. Les décalages latéraux et distances alternatives restent contrôlés
contre les bâtiments, le géorepérage et l'occultation.

Résultat **statique**, profil inspection 75° :

| Contrôle | Résultat |
|---|---:|
| Points proposés | 1 628 |
| Trajets entre points validés | 1 628 |
| Bâtiments / façades planifiés | 16 / 64 |
| Combinaisons façade / étage | 224 |
| Vues sans solution dans ce contrôle | 0 |
| Segments du retour simplifié au H | 3 |
| Captures nouvelles en vol | aucune — lancement bloqué |

Voir `generated_plan.json`, `validated_plan.json`, `preflight_complete.json`.
Le premier passage sans réutilisation de corridors avait 22 épuisements de
recherche et aucun retour dans le budget A*. Il est conservé dans
`preflight_first_pass.*` pour expliquer la correction, pas comme résultat final.
Le dernier contrôle revérifie les trajets sauvegardés et le retour simplifié.

Les repères d'appartements ne donnent pas de correspondance fiable avec des
fenêtres exportées. Le plan cherche donc des vues sur chaque façade et étage et
conserve les appartements candidats de cet étage. Il ne crée aucune attribution
fenêtre/logement. Les **224 couvertures de logement restent à confirmer**,
y compris quand leur façade/étage a été photographié.

Pendant la mission, `<run>/exterior_coverage.json` distingue les points prévus,
visités, photographiés, inaccessibles et en échec, par façade/étage, et conserve
un statut extérieur par appartement. `expected_coverage.json` est le bilan
**prévisionnel sans vol** ; ne pas le lire comme un résultat photographique.
Les captures conservent ces références de cible sans les présenter comme une
localisation certaine d'anomalie. Un recadrage vers un autre étage après rejet
d'image est désactivé pour Saada pour ne pas compter un toit sous l'identité
d'une photo d'étage.

Mini City V2 conserve son propre générateur géométrique et son profil :
**16 bâtiments, 50 façades, 99 points**, références `BUILDING_*` et non Résidia.
Voir `mini_city_plan.json`. Son vol après correction est non testé ici.

## H, mission courte et lancements réels

Le contrôle du lancement confronte spawn et retour à `drone_home.pad_center_m`
du JSON associé au GLB. Blender `[54,-44,0.025]` -> glTF `[54,0.025,44]` ->
Gazebo **`[54,-44,0.025]`**. Le spawn conservé est `[54,-44,0.310]`, au-dessus
des collisions du H ; montée et point de retour monde `[54,-44,4.5]`.
L'alignement ultérieur translate ces cibles ensemble vers odom.

```bash
# Test court : deux vues distinctes à 4,5 m et 6,5 m devant B13, puis retour H
MISSION_PROFILE=short bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb

# Couverture complète par défaut, commande conservée
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Le plan court est vérifié hors ROS : 2 points, 2 trajets et retour sûr.
Voir `short_plan.json`, `preflight_short.json` et `preflight_short.log`.
Les deux commandes de vol ont effectivement été tentées, avec code de sortie 1 :

```text
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
```

Journaux : **`flight_short.log`** et **`flight_complete.log`** dans ce dossier.
Le blocage intervient avant Gazebo/PX4 : aucun nouveau décollage, point atteint,
RGB en vol, YOLO, retour ou atterrissage n'est annoncé validé. Il n'y a donc pas
de « dernier point atteint » après correction ; dans le run précédent, WP_0001
était actif et aucun point n'était terminé. Le refus Docker est celui de cette
session d'exécution, pas une preuve d'échec sur le terminal WSL de l'utilisateur.

La commande complète peut demander une longue mission avec 1 628 vues. Durée,
consommation, stabilité en vol et autonomie ne sont pas mesurées ici. La réserve
batterie n'a pas été supprimée pour obtenir artificiellement une mission complète.

## Tests et fichiers

`tests_navigation.log` : 97 tests exécutés, **93 réussis, 4 ignorés**. Les tests
qui chargent pytest/ROS dans `test_navigation_frames` et
`test_telemetry_visualization` n'ont pas pu être chargés sur cet hôte. Les tests
ROS du pipeline restent également à exécuter dans le conteneur.
`tests_exterior.log` : 8 régressions hors ROS, dont convergence avec repère tourné
de 90°, passage à ±pi, identité plan/Path, progression avec zéro détection,
prudence sur l'association appartement et retour par corridor validé.
`tests_runtime.log` : 5 contrôles Saada/maillages/Résidia.
La syntaxe Bash/Python et les espaces des fichiers de code modifiés ont été
contrôlés. Les fins de lignes Windows déjà présentes dans les exports locaux
n'ont pas été normalisées.

Fichiers de cette correction :

- `config/environments/residence_saada.yaml` : portée complète et géorepérage.
  Le profil précédent est sauvegardé ici dans `config_before.json`.
- `scripts/run_full_inspection.sh` : sélection optionnelle du test court et
  publication du plan précontrôlé.
- `scripts/navigation/navigation_frames.py` : rotation cohérente XY/yaw et trace.
- `scripts/navigation/city_coverage.py`, `exterior_coverage.py` : vues par façade,
  étage, inventaire et bilan extérieur sans attribution de fenêtre inventée.
- `scripts/navigation/mission_plan.py`, `preflight_city_coverage.py`,
  `coverage_planner.py` : plan unique, empreintes et précontrôle/retour.
- `scripts/navigation/path_follower.py`, `safety/ros_guard.py`,
  `safety/trajectory.py` : suivi, réutilisation vérifiée des trajets, diagnostics,
  attentes bornées et confirmation du H.
- `scripts/navigation/environment_config.py` : cohérence du H avec le JSON.
- Tests de navigation concernés et ce dossier de validation. Les tests qui
  supposaient encore l'ancien départ (-36,-31), des routes non corrigées dans
  l'ancien export ou un balayage legacy Saada ont été adaptés au modèle actuel.

Le GLB couleur, le JSON de génération, les réglages caméra/rendu, l'absence du
quadrillage et les autres modifications locales n'ont pas été remplacés.
