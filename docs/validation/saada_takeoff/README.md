# Arrêt au décollage Saada

Analyse du run `full_inspection_20261106_192316_27763`.

La première ligne du CSV navigation_position au-dessus du plafond vaut
(0.0351754943, 0.0111896567, 15.8184952913) m odom à t=63.634226891 s.
La précédente vaut z=15.7787603695 m. Le contrôle exact est dans
`scripts/navigation/safety/ros_guard.py`, `NavigationGuard.monitor`, branche
`taking_off` après vérification de la fraîcheur de la carte. Le journal ancien
ne contient pas la pose exacte du callback ayant déclenché l'arrêt : la valeur
CSV est le premier dépassement enregistré, pas une reconstruction de ce callback.

Translation monde vers odom : (-54.1368073449, 44.1367292926, -0.2114189619).
Centre H odom : (-0.1368073449, 0.1367292926, -0.1864189619).
Départ modèle monde z=0.0199998597, odom z=-0.1914191023.
Cible z=4.2885810381 odom =4.5 monde ; plafond sûr z=15.7885810381
odom =16 monde (max_z=18 moins marge=2). Les limites XY ne sont pas franchies.
L'altitude n'est pas une hauteur relative à ajouter à la pose initiale.

La conversion de commande réévaluait en continu `estimated + desired - physical`.
À 19:25:30 la position physique reste au sol alors que le décalage vertical
atteint 4.891 m ; la consigne PX4 atteint 9.991 puis 15.921 m pour une cible
physique constante à 4.289 m. Cette adaptation poursuit l'estimateur et annule
son retour de position. La transformation est maintenant acquise désarmé puis
figée armé. La petite correction bornée existante reste disponible près du but.
Les dérives/réinitialisations de l'estimateur en vol ne sont plus absorbées
silencieusement : la stabilisation physique et les sécurités restent nécessaires.
Aucun seuil n'a été élargi. Validation dynamique encore requise.

Le premier déclenchement écrit désormais `[TAKEOFF_LIMIT]` avec dépassements
horizontal/vertical séparés, pose, cible, départ, seuils, repères, pose locale,
translation, H, vitesse et état armé/mode.

La porte existante exige une distance <0.3 m, vitesse <0.25 m/s, télémétrie
vitesse fraîche, OFFBOARD armé, continus pendant 1.5 s avant le premier point.
La capture explicite de per_waypoint_capture_node écrit le JPEG avant le retour
de détection : une liste YOLO vide ne supprime pas la photographie.

Validation locale : 1 test de régression de commande, 9 tests de retour/campagne,
5 tests d'alignement réussis ; compilation Python réussie. ROS/pytest absents
sur l'hôte. Le vol n'a pas démarré : permission denied sur /var/run/docker.sock.
Journal de tentative : `docs/validation/saada_takeoff/two_point_attempt.log`.
Aucune nouvelle capture ni précision d'atterrissage ne peut être attestée.

Depuis le terminal WSL ayant accès à Docker :

```bash
cd /home/amine/Project/Autonomous-Drone-Inspection
SORTIE_MAX_POINTS=2 CAMPAIGN_MAX_SORTIES=1 bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Cette commande utilise la campagne existante et son checkpoint, conserve les
captures antérieures et s'arrête après une sortie confirmée. Le nouveau journal
sera dans `rosbags/full_inspection_<date>_<pid>/navigation.log`. Vérifier dans ce
run les deux JPEG de `inspection_frames`, leurs acquittements, et
`landing_result.horizontal_error_m < 0.5` ; ne pas considérer le lancement comme
une preuve de vol réussi.
