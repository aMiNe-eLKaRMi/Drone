# Suivi du diagnostic de dérive des repères

Date : 2026-11-09  
Run principal : `rosbags/full_inspection_20261108_232432_6771/`  
Sonde prévol : `rosbags/full_inspection_20261108_235830_13037/`

## Code effectivement exécuté

Le run principal et le prévol ont chargé le code de l’espace de travail monté
dans `/home/uas/inspection`. Pour le run principal, les empreintes de
`navigation_frames.py`, `frame_sync.py`, `path_follower.py`,
`tf_bridge_node.py` et `ros_guard.py` concordent entre la copie hôte, le
montage conteneur et l’instantané source du run. Le conteneur a été recréé
depuis ce même workspace pour le prévol; son build ROS s’est terminé sans
erreur. Les tests ci-dessous ont tourné dans ce conteneur, sur ce montage.

## Mesures et interprétation

Le run principal a des paires de poses fraîches (skew maximal relevé
16 ms; âge maximal relevé 52 ms). À l’invalidation, le résidu de translation
atteint `0.750171 m`, contre le seuil existant `0.75 m`; le yaw diffère de
`0.019333 rad`. Un audit étendu du même ULog compare aussi l’estimateur avec
`vehicle_local_position_groundtruth`, horodaté à moins de 8 ms : le changement
de l’erreur verticale estimateur–truth entre 68 s et 156 s atteint
`+0.727 m NED`, alors que le changement horizontal est environ
`[-0.005,+0.020] m`. À 156 s, les vitesses verticales sont `+0.180 m/s` pour
PX4 et `−0.035 m/s` pour le truth. Les compteurs XY/Z restent `3/2`; seul le
compteur de cap passe de 1 à 2 vers 77 s. Le changement vertical explique
donc la quasi-totalité du résidu mesuré; le reset de cap n’en est pas la
cause. L’origine amont du biais reste à isoler.

Le prévol ne montre donc pas de retard résiduel suffisant pour expliquer le
mouvement du repère. Le code conserve les timestamps
d’acquisition Gazebo à travers `gazebo_pose_bridge.py` et `tf_bridge_node.py`,
rejette les mesures périmées/désordonnées et choisit les paires par temps
d’acquisition dans `frame_sync.py`.

Le prévol `235830_13037` est resté au sol. Gazebo truth reste à
`[N=-44, E=54] m` et `z≈-0.020 m NED` pendant les fenêtres de 10 s après
initialisation. Les poses PX4 bougent alors que le truth est fixe. À 68 s,
l’écart estimateur–truth PX4 vaut environ `[43.914, -54.018, -1.321] m NED`;
à 110 s, le changement depuis 68 s vaut `[+0.039, +0.015, +0.158] m`; les
compteurs XY, Z et cap restent respectivement `3, 2, 1` sur ces deux mesures.
Les compteurs de reset ne décrivent donc pas cette dérive continue.

Dans le run principal, la hauteur de référence est la valeur firmware
`EKF2_HGT_REF=GPS`; l’ULog montre `cs_gps_hgt=true`, `cs_baro_hgt=true`, aucun
rejet vertical et aucun reset XY/Z en vol. La variance barométrique vaut
environ `12.25 m²`, conforme au paramètre par défaut `EKF2_BARO_NOISE=3.5 m`.
Le GPS enregistre des changements importants, mais certaines fenêtres
coïncident avec le mouvement réel du drone; elles ne suffisent pas à elles
seules pour attribuer le biais vertical au GPS. L’audit ne démontre pas la
causalité exclusive d’une source capteur.

Dans le run expérimental de prévol, PX4 fusionne hauteur barométrique et GPS. Le GPS
déclare `eph=0.90 m`, `epv=1.78 m`, 10 satellites; ses coordonnées changent
jusqu’à environ `0.53 m` au nord sur une fenêtre de 10 s (110–120 s), avec une
altitude GPS qui varie de plusieurs décimètres à plus d’un mètre selon la
fenêtre. L’innovation barométrique atteint `0.618 m` au démarrage et décroît
ensuite. L’expérience a explicitement forcé `EKF2_HGT_REF=barométrique` et
`EKF2_BARO_NOISE=0.5`; elle n’est donc pas une validation de la configuration
nominale. La baisse de bruit barométrique a accru le poids donné à cette
source et ne constitue pas une correction démontrée. Le résultat au sol,
combiné à l’écart estimateur–truth du vol principal, rend le retard temporel
résiduel très improbable. Il indique une dérive de l’estimateur, sans
identifier quelle entrée capteur en est la cause.

## Premier événement et repli

Dans le run principal, le premier défaut de repère enregistré est
`frame_discontinuity_or_drift:translation=0.750171 yaw=0.019333`; les horloges
et les mesures archivées sont cohérentes dans la tolérance de paire. Le repli
existant est appelé avec `allow_return=False` par
`scripts/navigation/navigation_frames.py`; `ros_guard.py` déclenche alors
`AUTO.LAND` sur place. Il ne commande pas un retour au H. Le point final est
à environ `4.998 m` horizontalement du H. Cela conserve la cause initiale et
explique la distance d’atterrissage.

Dans le prévol, la cause d’arrêt est différente et antérieure à l’armement :
`ground_reference_not_stable`. La fenêtre de 8 s la plus proche de l’échéance
mesure un span de translation de `0.194 m`, au-dessus du seuil préarmement
`0.08 m`; le drone ne s’est pas armé, n’a pas décollé et n’a pris aucune
photo. L’atterrissage de prévol est confirmé sur H (erreur horizontale
`6.3e-11 m`). Ce refus est conservé comme preuve, pas requalifié en vol réussi.

## Code, tests et preuves

La politique temporelle et les contrôles sont dans
`scripts/navigation/frame_sync.py`; le pont des poses est dans
`scripts/simulation/gazebo_pose_bridge.py` et
`scripts/navigation/tf_bridge_node.py`; la conversion de consigne est dans
`scripts/navigation/navigation_frames.py`; le verrou de stabilité sol est
appelé dans `scripts/navigation/path_follower.py`. Les paramètres d’essai
barométrique sont injectés avant EKF2 par
`scripts/simulation/prepare_px4_startup.py` et
`scripts/run_full_inspection.sh`.

Résultats réellement obtenus :

- Tests ciblés en conteneur : `70 passed` (1.76 s).
- `py_compile` des outils d’analyse et générateur de démarrage : réussi.
- `bash -n scripts/run_full_inspection.sh` : réussi.
- Prévol simulé SPEED=1 : refusé avant armement pour instabilité du repère;
  `0/2` points, `0` captures, posé sur H.
- Aucun vol court avec deux captures ni retour en vol n’a réussi dans ce
  suivi. La sortie longue et la deuxième sortie de campagne n’ont donc pas
  été lancées.

Les journaux du prévol sont dans
`rosbags/full_inspection_20261108_235830_13037/`, en particulier
`navigation.log`, `px4/23_59_39.ulg`,
`analysis/frame_residuals.csv`, `analysis/frame_residuals_summary.json` et
`analysis/px4_height_audit.json`. La commande de lancement est archivée dans
`docs/validation/saada_frame_drift_20261108/flight_probe_baro05.log`.

Le checkpoint de campagne garde le SHA-256
`0ee816663642b585e31b5ae0412fd71b0b2baf54c27e6a7962bc97711effdbb7`;
le manifeste confirme les 16 images et 16 sidecars attendus, tous présents
et leurs empreintes inchangées. Aucun checkpoint ni fichier d’acquisition
n’a été édité.

## Conclusion et suite sûre

La cause immédiate confirmée de l’arrêt du run de référence est le dépassement
du seuil de validité par le résidu entre truth Gazebo et position PX4; ce
n’est pas un reset explicite ni un décalage temporel dans les paires utilisées.
Le biais vertical estimateur–truth change de `0.727 m` sur le segment final
mesuré et le prévol atteste que le repère PX4 bouge quand Gazebo reste
immobile. L’origine amont exacte du biais (GPS hauteur, baromètre ou leur
interaction avec le simulateur) reste indéterminée. Les éléments ne
justifient pas encore une compensation dynamique externe : celle-ci masquerait
le défaut des sources et n’a pas été validée sur trajectoire.

La correction restante doit s’attaquer à la source d’estimation dans PX4
(ou à son entrée simulée), puis repasser le préarmement sans abaisser son
seuil. Une origine locale fondée sur le télémètre n’est pas retenue ici : la
documentation du paramètre PX4 précise que cette origine suit le terrain,
inadapté à une mission Saada non plane. Avant toute nouvelle modification,
il faut comparer des configurations de capteurs/fusion instrumentées au sol
et démontrer que l’écart estimateur–truth reste borné; aucune campagne
complète ne doit démarrer avant réussite du vol court demandé.
