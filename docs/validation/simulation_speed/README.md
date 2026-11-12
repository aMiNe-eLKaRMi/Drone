# Accélération Gazebo/PX4 — 7 novembre 2026

## Utilisation

```bash
bash scripts/run_full_inspection.sh
bash scripts/run_full_inspection.sh SPEED=2
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb SPEED=2
bash scripts/run_full_inspection.sh SPEED=1.5
```

Sans chemin, le menu est conservé. Le facteur par défaut est 1. Un seul chemin
et une seule option SPEED sont autorisés, dans les deux ordres. Les décimaux
strictement positifs et finis sont acceptés. Les valeurs vides, nulles,
négatives, non numériques, les options inconnues et les doublons sont rejetés
avant toute modification de Docker. `UAS_SIM_SPEED` est la variable interne
transmise aux enfants de campagne, à Compose, à tmux et au processus PX4.

## Mécanisme vérifié

Versions installées : Gazebo Harmonic **8.15.0**, PX4 **v1.15.2**, ROS **Humble**.
Le monde généré règle `physics/real_time_factor`. Le pas physique reste
**0,004 seconde simulée**. Les vitesses, accélérations, modèles, fréquences
capteurs et coordonnées des points ne sont pas multipliés par SPEED.

Le code installé `GZBridge.cpp::clockCallback/updateClock` règle l'horloge
monotone PX4 depuis l'horloge Gazebo (compilation SITL lockstep). Dans cette
version, `PX4_SIM_SPEED_FACTOR` règle les délais de communication dans `rcS`,
mais ne règle pas à lui seul la physique du serveur Gazebo lancé séparément.
Le facteur est donc transmis à PX4 **et** appliqué au SDF Gazebo.

Références : [physique SDF Harmonic](https://gazebosim.org/docs/harmonic/sdf_worlds/),
[synchronisation PX4/Gazebo](https://docs.px4.io/main/en/sim_gazebo_gz/).
Le mécanisme a été choisi après lecture du code v1.15.2 installé, sans supposer
que sa gestion du facteur était identique à celle de la documentation actuelle.

## Horloges et traitement

- Un seul pont publie `/clock`; le contrôle prévol existant vérifie les
  doublons. MAVROS utilise maintenant explicitement `use_sim_time=true`,
  comme les nœuds de navigation et de perception.
- La navigation conserve sa minuterie ROS d'origine à 20 Hz simulés.
  À SPEED > 1, un flux léger répète la dernière consigne validée à 20 × SPEED Hz,
  plafonné à 200 Hz réels. Il ne recalcule ni trajectoire ni transformation et
  ne déclenche pas de capture. Il s'arrête si le contrôleur n'a pas produit de
  consigne depuis 0,2 seconde réelle, si la télémétrie n'est plus fraîche,
  pendant la récupération, en failsafe ou à l'atterrissage. Il ne masque donc
  pas un contrôleur bloqué. Le moniteur et l'audit des bags mesurent la cadence
  réellement obtenue.
- Budget de sortie, délai d'arrivée, durée de stabilisation, récupération,
  descente H et vitesse d'adaptation du décalage des repères suivent le temps
  simulé réel reçu de `/clock`, pas SPEED multiplié par le temps réel.
- Fraîcheur de réception de télémétrie, calcul A*, démarrage, services,
  appariement des captures et attente YOLO gardent leurs watchdogs en temps
  réel. Le flux léger cesse de répéter une consigne si ses données deviennent
  périmées, y compris lorsque `/clock` ne progresse plus.
  `STARTUP_TIMEOUT` et `MISSION_TIMEOUT` restent des plafonds en secondes réelles.
- Les fréquences configurées des capteurs restent exprimées par seconde simulée.
  Les cadences effectivement reçues et les pertes éventuelles restent mesurées.
  La capture
  attend la stabilisation et l'image acceptée; YOLO travaille sur ces images,
  avec confirmation de fin avant de libérer le point. Les images et TF gardent
  leurs horodatages d'exposition.
- Le recorder utilise `--use-sim-time` et enregistre aussi `/clock`. L'export
  vidéo utilise les timestamps simulés des messages du bag et un rééchantillonnage
  sur cette timeline : une rafale ne rallonge pas la vidéo et une image manquante
  conserve la précédente. La durée suit le temps simulé à une image près.

Au démarrage, `[SIM]` affiche le facteur demandé. Toutes les dix secondes
réelles, il affiche le facteur mesuré et sa moyenne. Chaque exécution conserve
`simulation_time.json`, l'historique `.jsonl`, le journal `.log`, les versions
et la configuration effective. La mesure commence après l'arrivée des images;
elle inclut ensuite l'initialisation ROS/YOLO et le vol. Ce n'est pas une mesure
du temps total de compilation, de chargement et d'export.

## Fichiers modifiés pour SPEED

| Fichier | Modification |
|---|---|
| `scripts/run_full_inspection.sh` | CLI, configuration effective, versions, moniteur, bag en temps simulé, bilan |
| `scripts/simulation/simulation_speed.sh` | Nouveau parseur et validation |
| `docker/docker-compose.yml` | Variables du facteur dans le conteneur |
| `docker/launch_obstacle_stack.sh` | Transmission explicite par tmux |
| `scripts/simulation/run_obstacle_flight.sh` | Transmission à PX4 dans Docker |
| `scripts/simulation/prepare_world.py` | Facteur physique dans le SDF généré |
| `scripts/simulation/run_mavros.sh` | Horloge ROS simulée |
| `scripts/navigation/saada_sorties.py` | Héritage explicite du facteur à chaque sortie |
| `scripts/navigation/path_follower.py` | Durées de vol et stabilisation en temps simulé |
| `scripts/navigation/navigation_frames.py` | Vitesse d'adaptation des repères en temps simulé |
| `scripts/navigation/safety/ros_guard.py` | Délai d'arrivée et récupération en temps simulé |
| `scripts/analysis/monitor_simulation_time.py` | Nouveau moniteur de facteur et de cadence |
| `scripts/analysis/write_run_status.py` | Mesure dans le statut de sortie |
| `scripts/analysis/analyze_rosbags.py` | Durée MP4 fondée sur les timestamps simulés, y compris en cas de pertes/rafales |
| `scripts/simulation/cleanup_runtime.sh` | Arrêt du moniteur avec le runtime |
| `tests/navigation/test_simulation_speed.py` | CLI, menu, héritage, invariance du monde |
| `tests/navigation/test_campaign_progress.py` | Stabilisation indépendante du temps réel |
| `tests/navigation/test_takeoff_frame_lock.py` | Adaptation des repères et pause simulée |
| `tests/navigation/test_navigation_frames.py` | Fixture de capture en temps simulé |
| `tests/navigation/test_launch_parameters.py` | Initialisation des doubles de test |
| `tests/navigation/test_video_export_status.py` | Durée vidéo avec images manquantes et rafales |

Les modifications locales préexistantes ont été conservées; aucun reset,
checkout ou remplacement global des fichiers n'a été effectué.

## Vérifications de développement

Les tests ciblés couvrent le parseur, le menu avec et sans SPEED, une sélection
numérique effective, le chemin GLB explicite, les arguments invalides,
l'héritage du facteur par un enfant de campagne, l'invariance du monde hors
facteur réel, les repères, la stabilisation, la sécurité et le retour.

Commande dans le conteneur ROS, après `source /opt/ros/humble/setup.bash`, sur
un domaine DDS isolé de celui du vol :

```bash
ROS_DOMAIN_ID=142 python3 -m pytest -p no:cacheprovider -q \
  tests/navigation/test_simulation_speed.py \
  tests/navigation/test_campaign_progress.py \
  tests/navigation/test_takeoff_frame_lock.py \
  tests/navigation/test_navigation_frames.py \
  tests/navigation/test_launch_parameters.py \
  tests/navigation/test_saada_return.py \
  tests/navigation/test_home_precision.py \
  tests/navigation/test_safety.py \
  tests/navigation/test_telemetry_visualization.py \
  tests/navigation/test_video_export_status.py
```

`bash -n`, compilation Python des fichiers modifiés et `git diff --check`
limité au code/scripts/tests modifiés passent. La suite générale n'est pas
annoncée verte : les tests d'import Saada rencontrent un problème préexistant
de `hashlib.file_digest` sous Python 3.10 dans le conteneur. Python hôte ne
dispose pas des modules ROS ni de pytest; les vérifications ROS sont donc
exécutées dans Docker.

La propagation du facteur dans une campagne est vérifiée par le code et les
tests d'héritage. Aucune campagne complète de 1 628 points n'a été volée.

## Résultats réels

**La fonctionnalité accélère l'horloge, mais l'inspection autonome accélérée
n'est pas validée de bout en bout. Les protections de vol n'ont pas été relâchées.**

Dernière paire, sans tests ROS en parallèle, avec le même profil court et les
mêmes deux points :

```bash
HEADLESS=1 MISSION_PROFILE=short MISSION_TIMEOUT=900 STARTUP_TIMEOUT=180 \
  bash scripts/run_full_inspection.sh \
  gazebo_simulation/worlds/environments/residence_saada.glb SPEED=1

HEADLESS=1 MISSION_PROFILE=short MISSION_TIMEOUT=900 STARTUP_TIMEOUT=180 \
  bash scripts/run_full_inspection.sh \
  gazebo_simulation/worlds/environments/residence_saada.glb SPEED=2
```

| Mesure | SPEED=1 | SPEED=2 |
|---|---:|---:|
| Facteur moyen obtenu | 0,994 | 1,734 |
| Captures d'inspection acquises / prévues | 2 / 2 | 0 / 2 |
| Erreur finale au centre H | 0,397 m | 0,630 m |
| Consignes reçues, moyenne par seconde simulée | 16,48 Hz | 23,32 Hz |
| Plus grand intervalle entre consignes horodatées | 0,240 s simulée | 1,788 s simulée |
| Plus grand intervalle `/clock` | 0,064 s simulée | 1,768 s simulée |
| Images RGB enregistrées, fréquence simulée moyenne | 8,00 Hz | 5,19 Hz |
| Durée entre première et dernière exposition RGB | 166,000 s | 161,376 s |
| Durée MP4 vérifiée | 166,083 s | 161,396 s |
| État du vol | incomplet, protection de descente H | échec de stabilisation au décollage |

- ×1 : les deux captures sont acceptées et traitées par YOLO. Leurs timestamps
  RGB/depth sont identiques, et les poses caméra portent exactement le timestamp
  d'exposition. Le drone termine sur H, mais `home_descent_corridor_unsafe` provoque
  une descente de secours : le statut reste `navigation_failed`, code de sortie 1.
- ×2 : `takeoff_timeout: launch pose not settled within 60 seconds` survient avant
  l'inspection. L'atterrissage termine hors de la limite de 0,5 m autour du centre H.
  Le modèle YOLO et CUDA sont chargés, mais ce dernier vol ne valide aucune
  inférence sur une capture d'inspection. Des essais intermédiaires ont traité
  des images sous accélération; ils ne constituent pas un succès à deux captures.
- Les timestamps `/clock`, IMU, poses et caméra ne reculent pas dans ces bags.
  Ils utilisent le temps simulé. Cependant, les trous de livraison mesurés à ×2
  sont importants : la synchronisation/cadence n'est pas déclarée satisfaisante
  pour le vol sur cette configuration. Des avertissements PX4 `timesync` restent
  présents. Un facteur moyen de 1,734 ne signifie pas une progression régulière.
- Les deux plans visent exactement les mêmes points monde :
  `(49.053789623966594, -43.62790635973215, 4.5)` et
  `(49.053789623966594, -43.62790635973215, 6.5)`. La vitesse d'inspection configurée
  reste **1 m/s** dans les deux cas; le pas physique reste 0,004 s.
- Les deux MP4 sont décodables intégralement. Leur durée diffère de la durée
  d'exposition de moins d'une image à leur cadence d'encodage. Les bags bruts
  ont été conservés; les vidéos ont été réexportées hors vol avec le correctif
  de timeline simulée.

La référence initiale `full_inspection_20261107_170523_11048` avait réussi à ×1 :
deux captures, retour H à 1,6 cm, moyenne ×0,997. Les répétitions montrent donc
que le retour précis reste instable; ce succès initial ne remplace pas les
échecs observés sur la dernière paire.

Un essai intermédiaire (`full_inspection_20261107_174714_43225`) est **écarté** :
un test ROS lancé sur le domaine DDS du vol a publié une demande de capture et
a interféré avec les données. Les tests ont ensuite été relancés sur le domaine
142 (**95 réussis, 2 ignorés**), et aucun test ROS n'a tourné pendant la paire
finale. Les essais intermédiaires interrompus ou arrêtés par délai ne sont pas
présentés comme des réussites.

Preuves :

- `final_audit.json` : audit des deux derniers bags, horloges, cadences, captures,
  positions prévues et durées vidéo.
- `run_manifest.json` : liste des essais, résultats et rôle de chacun.
- `tests.txt` : sortie de la suite ciblée sur le domaine DDS isolé.
- `rosbags/full_inspection_20261107_180227_52536/` : dernier ×1.
- `rosbags/full_inspection_20261107_180708_56230/` : dernier ×2.

Les processus de vol, Gazebo, navigation et moniteur ont été arrêtés après les
essais; le conteneur Docker reste disponible. Les checkpoints de campagne n'ont
pas été utilisés par ces missions courtes.
