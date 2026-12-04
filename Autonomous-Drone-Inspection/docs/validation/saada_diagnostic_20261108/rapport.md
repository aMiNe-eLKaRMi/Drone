# Diagnostic Saada — perte de contrôle du 8 novembre 2026

Analyse effectuée en lecture seule des sources et des enregistrements. Aucun vol, changement de paramètres, correctif ou test de stabilité effectué. Les sept fichiers déjà modifiés et le rapport non suivi `saada_navigation_recovery_20261108.md` ont été conservés. Seuls ce nouveau dossier de rapport et des fichiers de travail dans `/tmp` ont été créés.

## Conclusion et niveau de preuve

**La descente initiale est commandée en OFFBOARD ; elle précède l'urgence et les alertes PX4.** La cible physique du premier waypoint est plus basse que le palier de décollage. La conversion en consigne PX4 ajoute ensuite un déplacement important et indésirable : la cible physique reste fixe, mais la cible PX4 descend de plusieurs mètres et s'éloigne horizontalement. Le code utilise les dernières poses physiques et estimées sans appariement temporel et sans limite sur cette compensation en vol. Ce mécanisme est établi dans les consignes enregistrées, et pas seulement déduit du code.

**La cause racine exacte du désaccord Gazebo/PX4 n'est pas encore confirmée.** Les horloges/chaînes de mesure présentent une incohérence de plusieurs secondes. On ne peut pas appeler tout le désaccord « dérive EKF » ni attribuer avec certitude ce retard au transport Gazebo : l'horodatage d'acquisition des poses Gazebo a été perdu. La cause dominante probable est la combinaison de cette incohérence temporelle et du recalage vivant des consignes. Une dérive réelle de l'estimateur peut aussi contribuer.

« Tourne » recouvre deux événements différents : d'abord un changement de cap demandé d'environ 20° vers le waypoint, avec un petit tangage de translation ; ensuite des rotations rapides et un basculement violent pendant la séquence d'urgence/contact au sol. Les preuves ne montrent pas une orbite stable ou une rotation continue initiale sur lui-même comme cause de la chute.

## Run choisi et inventaire

Run analysé : `rosbags/full_inspection_20261108_162903_30737/`, lancé le **2026-11-08 à 16:29:03 selon le nom du dossier**. Le lancement navigation est daté `2026-11-08-16-30-42` dans `navigation.log`. Ces heures sont celles des fichiers/processus ; elles ne sont pas converties arbitrairement en heure Casablanca. Les logs numériques muraux utilisent l'époque Unix. Le run précédent `162258_28392` et l'ancien `145355_2321` sont des candidats historiques, mais `162903` est le dernier dossier et contient le décollage, la descente, l'urgence et les retournements recherchés. Le précédent rapport de récupération traite principalement des essais plus anciens et ne constitue pas un diagnostic de ce dernier vol.

Preuves examinées :

- `navigation.log`, `px4_gz.log` (et son duplicata tmux), `mavros_tmux.log`, `landing.log`, `frame_alignment.log`, configuration et monde copiés dans le run ;
- SQLite `bag/bag_0.db3`, ouvert avec `mode=ro` : états MAVROS, extended_state, poses et vitesses locales, IMU, poses/vitesses de navigation, consignes publiées et poses Gazebo brutes ;
- CSV exportés : ils ne suffisent pas seuls, car leurs temps ont une origine relative et `imu.csv` ne contient que des normes ; `state.csv` était vide lors du premier inventaire, alors que le bag contient bien les états ;
- vidéo finale `analysis/camera_color_image_raw.mp4`, 2494 images lisibles selon `video_quality.json`, durée encodée 342,159 s, fréquence conteneur 7,289 Hz. Son nom était encore `.part.mp4` au début de l'analyse. Huit images ont été décodées directement du bag aux instants 85 à 100 s et comparées aux poses, voir `camera_t85_t100.jpg` ;
- journal PX4 retrouvé dans le conteneur `uas_sim` : `/home/uas/PX4-Autopilot/build/px4_sitl_default/rootfs/log/2026-11-08/16_30_14.ulg`. Copie de travail `/tmp/saada_16_30_14.ulg`, SHA-256 `0313cc60421e8a4d9ca0af891a9f4904435f3b6327e5d28b78eac7bb7e2434db`. Les formats embarqués ULog ont été décodés pour les consignes internes, états, attitudes, vitesses angulaires, accélérations, compteurs de reset et messages horodatés. Décodeur de travail : `/tmp/read_ulg.py`.

**Limite de conservation :** le run et ses moniteurs étaient encore actifs pendant l'analyse ; `navigation.log` et `simulation_time.json` ont continué à évoluer sans intervention de ma part. Il s'agit d'une analyse de la fenêtre du crash, pas d'une image atomique du dossier final. Aucun processus n'a été arrêté. Le ULog copié est fermé et contient la séquence jusqu'au désarmement. Le préserver durablement avec le run sera nécessaire ; la copie de travail `/tmp` est temporaire.

## Horloges : ne pas mélanger les trois axes de temps

1. `navigation.log` : temps mural Unix, par exemple `1794155502.336`.
2. Bag enregistré avec `--use-sim-time` : réception sous `/clock` ROS et stamps des messages, par exemple 87,444 s.
3. ULog : temps monotone PX4 en microsecondes, par exemple 92–93 s au départ du premier segment.

Un décalage constant ne suffit pas. En recherchant les mêmes XYZ exacts, après ENU→NED `(y,x,-z)`, dans `vehicle_local_position` du ULog, on trouve :

| Réception bag (s) | Stamp MAVROS (s) | Timestamp PX4 du même XYZ (s) | Écart PX4 − réception (s) |
|---:|---:|---:|---:|
| 59,976 | 59,976 | 63,404 | 3,428 |
| 70,052 | 70,012 | 74,308 | 4,256 |
| 79,976 | 79,976 | 85,140 | 5,164 |
| 88,000 | 88,000 | 93,244 | 5,244 |
| 89,944 | 89,944 | 95,272 | 5,328 |
| 91,876 | 91,876 | 97,272 | 5,396 |
| 95,468 | 95,468 | 100,808 | 5,340 |

Les positions coïncident exactement à la précision float publiée ; il ne s'agit pas d'un appariement approximatif de trajectoire. Une consigne publiée à réception bag 89,944/stamp 89,924 correspond à une consigne interne PX4 à 95,288 s, erreur de position < 0,000001 m après conversion NED. Les temps de publication et de réception PX4 ne sont donc pas interchangeables.

Autre preuve : à réception bag 90,096, PX4/MAVROS donne `(-1,896,-1,146,1,672)` et cap −161,165°, alors que la pose Gazebo/odom publiée est encore près de `(-0,076,-0,190,2,970)`, cap 178,633°. Le changement de cap apparaît dans Gazebo/odom vers 93 s. Les images caméra aux stamps 88–92 montrent encore la façade de face ; celles de 94–98 montrent rotation et descente. Cela confirme une incohérence entre les flux, sans permettre de dater l'acquisition des poses brutes.

Les transforms Gazebo brutes examinées ont **toutes un stamp nul** aux points échantillonnés 85, 88, 90, 92, 94, 96, 98, 100. `tf_bridge_node.py:143–146` les réhorodate avec l'horloge ROS courante. Un stamp récent ne prouve donc pas une mesure récente. Le calcul de vitesse dérive ces positions avec ce temps reconstitué ; à réception 94,076 s, il produit momentanément `(-10,739,-5,812,-13,318) m/s`, alors que MAVROS publie `(0,038,-0,023,-0,074)`. Cette dérivée n'est pas une mesure fiable d'accélération physique.

PX4 signale `time jump detected. Resetting time synchroniser.` à **81,112 s PX4**, avant le premier waypoint, puis à 132,412 et 183,512 s. Le premier est une anomalie temporelle explicite antérieure à la perte de contrôle. L'écart de temps est déjà observable avant ce message, comme le montre le tableau ; ce message n'est donc pas nécessairement l'origine du problème.

SPEED demandé et archivé : **1,0**, `navigation_config.yaml:223`, monde `real_time_factor=1.0`. Dans le snapshot initial du moniteur : 399,928 s simulées / 410,417 s murales, moyenne 0,97444, dernier intervalle 0,88378. Plus tard le moniteur encore actif indiquait moyenne 0,75110 et dernier intervalle 0 : ce dernier nombre ne caractérise pas le décollage. Aucun retour arrière de stamp n'était compté sur caméra/IMU/poses/consignes dans le snapshot initial ; cela n'exclut ni les décalages inter-horloges ni le réhorodatage des poses. Le log PX4 montre aussi `bc: not found` et l'échec des réglages des délais `COM_*_LOSS_T` au démarrage : anomalie de configuration à conserver, sans preuve qu'elle ait déclenché ce crash.

## Chronologie établie

Les lignes ci-dessous gardent leur horloge d'origine. Les valeurs Gazebo sont des observations publiées, pas des temps de contact garantis par un capteur.

| Événement | Temps mural navigation | Bag ROS (s) / PX4 (s) | Preuve |
|---|---|---|---|
| Armement | 1794155470,962 | état armé ROS 58,192 ; PX4 61,108 | `Armed: True`, commande externe 400 |
| OFFBOARD | 1794155471,972 | ROS 59,064 ; PX4 61,360 | états MAVROS et `nav_state=14` |
| Décollage | — | PX4 63,672 ; extended_state ROS 60,328 | `Takeoff detected` ; mouvement Gazebo publié ensuite |
| Alerte temporelle explicite | — | PX4 81,112 | reset timesync, avant le segment |
| Porte de décollage validée | 1794155502,335 | vers ROS 87,3 | Z odom 2,80 m ; départ inspection |
| Premier segment et bascule vers conversion vivante | 1794155502,440 à 5502,910 | première consigne segment stamp ROS **87,392**, réception **87,444** | cible odom basse et cap de route |
| Rotation initiale observée MAVROS | vers la fenêtre précédente | ROS 88 : cap −168,015°, gyro z 0,548 rad/s | changement d'environ 20°, demandé |
| Rotation Gazebo >5° du cap initial | — | réception ROS 93,036 ; stamp 93,000 | cap −176,466°, roulis −4,663°, tangage 7,418° |
| Descente Gazebo nette | 1794155508,669 | dès stamp ROS 93,080, Z<2,9 m | Z 2,676 dans le log, puis 0,756 à 5510,690 |
| Conflit de garde au sol | **1794155510,943** | pose stamp 95,824 | sol virtuel franchi de 1,96 cm ; pas de conflit statique/dynamique listé |
| Urgence puis LAND | 1794155510,945 / 5511,493 | ROS AUTO.LAND 96,196 ; commande PX4 100,876, mode 100,892 | commande externe explicite, pas de failsafe PX4 préalable |
| Premier voisinage/contact sol observable | au plus tard 1794155514,115 | Gazebo Z monde <0,05 au stamp 97,952, puis ~−0,016 m | arrêt de la translation initiale ; pas de capteur de contact enregistré |
| Basculement physique publié >20° | — | ROS 100,752 | tangage 20,871° à hauteur sol |
| Alerte attitude/failsafe PX4 | — | PX4 **104,608 / 104,620** | roll failure après AUTO.LAND ; rotations rapides déjà présentes |
| Resets EKF répétés | — | PX4 106,188 et après | resets XY/vitesse/cap pendant la dégradation |
| Désarmement | — | PX4 231,216 ; ROS 226,220 | `Disarmed by landing` après multiples rebonds/détections sol |

Le premier événement anormal documenté est donc **l'incohérence temporelle, déjà présente avant le décollage**, avec première alerte textuelle à PX4 81,112 s. Le premier événement de contrôle causalement suspect est la transition de publication du segment à stamp ROS 87,392 s : passage du repère figé de décollage au recalage vivant. La première rotation demandée n'est pas, en elle-même, une défaillance.

## Consignes contre mesures

La cible physique du waypoint reste `(-5,011352,-3,594552,0,956831)` en odom. Elle correspond à Z monde **2,450 m** avec l'offset archivé, contre environ 4,3 m au palier d'inspection. Une descente de l'ordre de 1,8–2,0 m est donc prévue, mais pas une cible qui continue à descendre sous le sol.

| Réception ROS (s) | Position Gazebo/odom Z (m) | Position PX4 ENU Z (m) | Consigne PX4 ENU XYZ (m) |
|---:|---:|---:|---|
| 87,444 | 2,805 | 4,080 | (−5,064, −3,460, **2,232**) |
| 89,944 | 2,969 | 1,793 | (−6,745, −4,386, **−0,191**) |
| ~91,8 | ~3,04 | ~0,03 | (−8,344, −5,449, **−1,941**) |

En environ 4,4 s de temps ROS, la cible envoyée perd **4,17 m** et recule de plusieurs mètres, tandis que la cible odom ne change pas et que la mesure physique publiée ne montre pas encore la réponse correspondante. L'erreur verticale locale reste proche de −2 m : à 89,944 s, consigne −0,191 moins mesure 1,793 ≈ −1,984 m. La boucle fait donc persister la demande de descendre au lieu de converger sur la cible physique.

Mécanisme dans `navigation_frames.py:58–75,126–137` :

```python
# z envoyé = z estimé courant + (z désiré physique - z physique courant)
result.pose.position.z = estimated.pose.position.z + dz
live_transform = recovery_active or not node.taking_off
command = local_setpoint(desired, node.pose, node._local_pose,
                         angle_delta=frame_yaw)
```

XY subit le même recalage, avec rotation par le delta de cap verrouillé. La correction bornée `frame_drift` est encore calculée et affichée, mais **n'est pas appliquée dans cette branche** ; la lire seule ferait croire à tort que le mouvement du setpoint est limité à 0,1 m/s. La seule vérification de fraîcheur locale est fondée sur la réception, seuil 2 s (`:89–92`), pas sur l'acquisition ni sur un appariement des deux poses.

Le changement de cap vient aussi du contrôle normal : `safety/ros_guard.py:191–205` remplace l'orientation par `atan2(target_y-p_y,target_x-p_x)`. Le cap réellement publié passe d'environ +179,05° à −161,05°, soit **+19,90° par le chemin court**. Le log `[PROGRESS] yaw_requested=3.1416` décrit l'orientation du waypoint, pas cette orientation finale de route. Il ne faut pas le traiter comme la consigne MAVROS réelle. Le delta de repère au décollage est −0,95°, trop petit pour expliquer les divergences de plusieurs mètres.

Les consignes envoyées à MAVROS sont des **PoseStamped**, pas des demandes explicites de vitesse ou d'accélération. Dans le ULog OFFBOARD, `trajectory_setpoint.velocity`, `.acceleration` et `.yawspeed` sont NaN : absence de consigne externe sur ces composantes, pas absence de contrôle interne. PX4 mesure vers 95–97 s environ 0,84 m/s Est, 0,58 m/s Nord et 1,0 m/s de descente en valeur absolue. À 93 s PX4, accélération NED `(−0,819,−1,069,+1,200) m/s²` : une réponse de translation/descente. À 93,2 s PX4, roulis −1,89°, tangage −5,32°, vitesse angulaire z −0,561 rad/s ; vers 94 s l'attitude revient presque à plat et la vitesse de lacet est proche de zéro. Cela ne ressemble pas à un retournement initial spontané.

À 101 s PX4 le tangage atteint −36,93° ; à 102 s, −66,58°, avec vitesse angulaire corps `(12,44,7,15,19,74) rad/s`. Les attitudes désirées à ce moment restent de l'ordre de quelques degrés à une douzaine de degrés. Le tumbling tardif n'est donc pas une consigne d'acrobatie : il accompagne la perte de stabilité/contact et les mesures d'estimateur qui se dégradent.

Cadence : 957 PoseStamped dans le bag ; pendant la fenêtre OFFBOARD initiale, 551 stamps entre ~59,064 et 95,716 s, **15,01 Hz**, plus grand intervalle **0,384 s**. Le moniteur donnait 15,78 Hz sur toute la publication. La fin des consignes à 95,716 précède la confirmation LAND de 0,48 s ; l'application est déjà en urgence. `offboard_control_signal_lost` devient vrai à PX4 101,972, après le passage LAND à 100,892. Aucun trou de cadence enregistré ne démontre une perte OFFBOARD comme événement initial. Le bag ne prouve pas à lui seul l'identité de tous les publishers ; aucune preuve positive d'un second contrôleur concurrent n'a été trouvée.

## Failsafes, collisions, récupération et retour

Extraits décisifs de `navigation.log` :

```text
:258 [1794155502.910] odom_target=(-5.011,-3.595,0.957)
     px4_enu_target=(-5.111,-3.494,1.955)
:261 [1794155504.973] même cible odom ; px4_enu_target=(-6.620,-4.319,-0.065)
:266 [1794155507.018] même cible odom ; px4_enu_target=(-8.344,-5.449,-1.941)
:275 [1794155510.943] CLEARANCE_CONFLICT ... blocking_reason=configured_ground_clearance
:278 [1794155510.945] NAVIGATING -> EMERGENCY
:281 [1794155511.493] FCU mode: AUTO.LAND
```

Le conflit est **le plancher virtuel**, Z odom 0,447245 contre 0,466831, et non une collision détectée avec un bâtiment. `static_conflicts=[]`, `dynamic_conflicts=[]`. La carte a déjà 4,072 s d'écart de stamp avec la pose lors de ce diagnostic. Le plancher virtuel correspond à Z monde 1,960 m : son franchissement ne prouve pas un contact au sol.

L'application commande LAND via `safety/ros_guard.py:218–240` ; le retour contrôlé est conditionné à une position courante libre. Cette condition échoue ici sur le plancher. Pas de phase RETURN_HOME ni de récupération active observée avant l'urgence. Le suivi et la récupération partagent le même adaptateur vivant, mais **aucune interaction concurrente suivi/récupération/retour n'est démontrée pour ce run**. Le keepalive s'arrête en landing/fallback (`navigation_frames.py:39–49`) ; ses gardes ne corrigent pas le désaccord entre mesures.

Dans le ULog, OFFBOARD→AUTO.LAND est déclenché par `vehicle_command=176`, externe, à 100,876 s. `failure_detector_status` est encore nul au changement de mode ; première failure roll à 104,608. Les messages « Compass needs calibration — Land now » commencent à 106,688. Les resets XY/Z ne précèdent pas le premier segment : XY reste au compteur 3 et Z au compteur 2 jusqu'à la dégradation ; un reset de cap à 69,100 s vaut −0,018805 rad, soit −1,077°. Les resets multiples commencent à 106,188. Les alertes et resets tardifs ne suffisent donc pas à expliquer l'amorce de la descente.

La vidéo et les poses montrent une descente vers le sol avant les rotations violentes. Un contact est fortement étayé par Z monde voisin de zéro et l'arrêt, puis les rebonds. Aucune mesure de force/contact Gazebo n'est enregistrée : le point de contact exact et sa responsabilité dans chaque impulsion restent indéterminés. Rien ne prouve une collision avec une façade avant l'amorce de la descente.

## Hypothèses classées et correction minimale recommandée — non appliquée

1. **Très probable : compensation vivante sur flux temporellement incohérents.** Le déplacement des consignes à cible physique fixe est confirmé ; les temps ne sont pas cohérents et les poses brutes sont réhorodatées. Le recalage annule pratiquement la convergence locale pendant que le retour physique publié ne suit pas. À résoudre avant tout réglage de gains ou relèvement/abaissement de seuils.
2. **Contribution possible : dérive réelle de l'EKF/hauteur.** Un biais existe déjà au décollage ; les sources de hauteur ne sont pas toutes comparées ici. La différence de plusieurs mètres pendant le segment ne peut pas être attribuée entièrement à l'EKF sans acquisition commune. Pas de reset de position initial démontré.
3. **Facteur aggravant confirmé : premier segment descendant, puis LAND près du sol.** Il fournit la demande de descente initiale ; l'urgence coupe le segment après franchissement du plancher et expose ensuite une dynamique fortement dégradée. Une collision peut expliquer une partie des basculements tardifs.
4. **Peu soutenu comme cause initiale : perte de cadence/OFFBOARD, reset EKF majeur, double publisher, récupération concurrente, collision bâtiment, SPEED élevé.** Les preuves disponibles privilégient les mécanismes précédents.

Correction minimale recommandée après votre accord : **remplacer l'association « dernières poses reçues » par une transformation établie sur des acquisitions synchronisées dans une horloge commune**, conserver le stamp source Gazebo et rendre explicite la conversion de temps PX4↔Gazebo. Ne pas utiliser une pose sans temps d'acquisition pour adapter une consigne. Conserver un repère cohérent pendant le segment ; toute adaptation à un reset doit utiliser un événement de reset identifié et une paire valide, sans recréer une erreur constante qui poursuit le véhicule. Appliquer la même transformation au suivi, à la récupération et au retour. Le détail de la compensation doit être choisi après mesure du retard réel ; remplacer aveuglément cette branche par un autre recalage ne serait pas justifié. **Aucun seuil de sécurité n'a été changé et aucun patch n'a été appliqué.**

## Informations manquantes et prochain essai court

Manquent : horodatage d'acquisition du Pose_V complet, courbe `/clock` contre temps Gazebo natif et HRT PX4 avec temps monotone de réception, buffers/latences du bridge, paramètres PX4 effectifs archivés et provenance exacte des exécutables du run (le code local modifié n'est pas un snapshot certifié), innovations détaillées par source de hauteur et contacts/forces Gazebo. Les identifiants EVENT MAVROS sont tronqués ; le ULog est plus utile que ces lignes pour la chronologie.

Instrumentation minimale avant un prochain essai, sans l'effectuer ici :

- journaliser chaque conversion avec identifiant de commande, cible odom, cible PX4 réellement envoyée, deux poses et orientations, temps d'acquisition natifs, temps de réception monotone, conversion d'horloge, mode de transformation et génération de reset ;
- exporter la pose Gazebo avec son stamp d'acquisition valide, `/clock` natif et bridgé, ULog complet, paramètres effectifs, `vehicle_local_position` et compteurs de reset ; mesurer d'abord à l'arrêt le décalage et son évolution ;
- enregistrer consignes MAVROS et internes PX4, modes/armement, attitude et vitesses angulaires, innovations hauteur/position, contact Gazebo et vidéo avec index image↔stamp ;
- après validation de ces temps, essai isolé court : montée et maintien, petit déplacement horizontal à altitude constante, puis atterrissage. Examiner la convergence physique et locale et les transitoires de consigne avant d'autoriser le segment descendant ou la mission complète. Définir les critères et la procédure d'arrêt avant l'essai, sans modifier les limites existantes dans cette étape.

Une compilation ou des tests unitaires ne valideraient ni cette synchronisation en conditions de simulation ni la stabilité en vol. Les preuves actuelles permettent d'identifier le mécanisme de consignes divergent et l'ordre des réactions de l'application/PX4 ; elles ne permettent pas d'affirmer une cause unique et exacte de toute la dynamique du crash.
