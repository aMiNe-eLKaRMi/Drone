# Audit et corrections — 25 octobre 2026

Cet audit initial validait une façade, pas le tour de la mini-ville. L'analyse
de l'arrêt réel `113358` et la correction de couverture multi-bâtiments sont
documentées dans [le nouvel audit](full_city_113358_audit.md).

## Périmètre et état initial

Le dépôt comportait déjà de nombreuses modifications non commitées : profils
d'environnement, garde de navigation, registre d'anomalies et protocole de capture.
Elles ont été conservées. L'audit porte sur leur intégration aux nœuds ROS 2
existants, sans remplacer ROS 2, MAVROS/PX4, Gazebo, YOLO ni Docker.

Les images consultées sont les PNG déjà présents dans
`rosbags/inspection_frames/` et son sous-dossier `1/`. Aucune pièce jointe
supplémentaire n'était accessible dans cette conversation.

## Causes établies

1. **Revisite sans confirmation.** Le journal
   `rosbags/full_inspection_20261024_191408_17833/navigation.log` indique un
   waypoint de revisite atteint à `1792869382.878`, puis l'atterrissage à
   `1792869387.971`. Le journal YOLO contient une seule détection `crack`, à
   confiance `0.84`, avant cette revisite, et aucune photo de confirmation.
   Une fin de trajet ne démontrait donc pas une fin d'inspection.
2. **Vue mal cadrée avant YOLO.** La boîte historique couvre
   `[217.54, 0.96, 639.65, 112.42]` sur une image `640×480` : son centre est
   hors des 60 % centraux. La photo montre une arête/bordure supérieure et
   principalement une façade uniforme. La relecture CUDA reproduit cette
   boîte à `0.8373`. Ce résultat est un candidat, pas une fissure établie.
3. **Confusion possible entre voisins.** La confirmation utilisait une recherche
   du voisin le plus proche, qui pouvait incrémenter une autre anomalie au lieu
   de la cible réellement revisitée. `record_confirmation` rattache désormais
   l'exposition à l'identifiant actif et vérifie fraîcheur et distance.
4. **Négatif injustifié avec profondeur/TF incomplets.** Certaines boîtes non
   localisables pouvaient être ignorées lorsque d'autres boîtes avaient une
   position. L'absence de correspondance devenait alors un faux positif déclaré.
   Une localisation incomplète provoque une nouvelle tentative, sans verdict
   négatif. Les coordonnées et encodages incompatibles sont rejetés.
5. **Images antérieures à la demande.** Le cache RGB pouvait fournir une
   exposition prise avant la demande de photo dédiée. Le timestamp doit
   maintenant être strictement postérieur. La vitesse et la rotation sont
   également contrôlées au moment de la capture.
6. **Revisite rejetée mais toujours active.** Un rejet par le garde de navigation
   pouvait laisser le registre dans `SCHEDULED_FOR_REVISIT`. Un événement
   `/inspection/revisit_failed` libère cette tentative et permet une reprise.
7. **Geofence et erreur de suivi.** Le premier essai intégré a montré des
   récupérations répétées près du plancher intérieur. L'arrondi A* pouvait
   placer le premier point trop bas ; une reprise quelques millimètres à
   l'intérieur suffisait auparavant. `navigation.tracking_margin: 0.4` réserve
   maintenant l'erreur de suivi ; l'arrondi se fait vers l'intérieur et la
   reprise exige une rentrée plus profonde.
8. **Coût des recherches d'obstacles.** Chaque échantillon balayait tous les
   volumes statiques et jusqu'à des milliers de cellules voisines. Les essais
   en ligne ont rencontré des recherches sans route dans le budget disponible.
   Un index spatial statique et un KD-tree pour les voxels réduisent ce coût.
   Les intersections segment/boîte et distances exactes aux volumes des voxels
   restent les critères de sécurité ; des tests comparent les deux calculs.
9. **Classes des poids différentes du manifeste.** Les poids réels exposent
   `crack, leakage, abscission, corrosion, bulge`. Le manifeste
   `data/earthen_defects.yaml` décrit
   `structural_crack, surface_erosion, moisture_stain`. Le démarrage le signale ;
   aucune correspondance sémantique arbitraire n'est appliquée. Cela doit être
   pris en compte avant une évaluation métier ou un réentraînement.

Le code existant contient aussi une correction importante de placement SDF :
la pose d'une articulation seule ne place pas son lien enfant. Le lien caméra
est explicitement relatif à `base_link`. Les tests SDF/TF vérifient ce contrat.
Le décalage modèle → capteur est `(0.13233, 0, 0.50078)` ;
base_link → capteur est `(0.13233, 0, 0.26078)`. Ces deux origines ne sont pas
interchangeables. L'alignement avant vol mesure la translation Gazebo → odom
et refuse un désaccord de cap incompatible avec une simple translation.

## Architecture finale

```mermaid
flowchart TD
  E[GLB sélectionné + profil YAML] --> N[Geofence + obstacles statiques + OctoMap]
  N --> P[Couverture et A* existants]
  P --> F[PathFollower + garde des segments]
  F --> S[Arrêt, yaw, stabilisation]
  S --> C[Demande de capture identifiée]
  C --> Q[RGB-D récent + qualité + vitesse]
  Q --> Y[YOLO cuda:0, BGR original, NMS]
  Y --> L[Profondeur et TF à l'exposition]
  L --> R[Registre spatial, classe et normale]
  R --> V[Queue de revisites priorisée]
  V --> P
  R --> A[Confirmation dédiée ou faux positif]
  A --> W[Vérification du travail restant]
  W --> H[Atterrissage puis rapport et exports]
```

La capture reste découplée du flux vidéo. Ultralytics reçoit une image BGR
`uint8` à sa taille originale, assure son letterboxing/normalisation, et renvoie
les coordonnées dans l'image originale. Le code vérifie `orig_shape`, les
boîtes et le placement CUDA des résultats. Seuils : confiance `0.5`, IoU `0.45`,
taille d'inférence `640`, configurables dans `inspection_params.yaml`.

La déduplication conserve le premier ancrage 3D afin d'éviter qu'une succession
d'erreurs de profondeur fusionne progressivement différentes fissures.
La normale de façade distingue aussi deux faces perpendiculaires proches.
Une cible confirmée n'est pas reprogrammée par une nouvelle observation.
Les nouvelles anomalies visibles pendant une confirmation sont conservées.

Les échecs bornés restent `UNRESOLVED`, distincts de `FALSE_POSITIVE`.
Une interruption de sécurité ou une couverture non obtenue produit un état
incomplet, jamais un succès. La réserve batterie provoque actuellement un
atterrissage local ; les autres récupérations conservent le mécanisme RTL/LAND
existant. Les seuils par défaut sont 15 % critique et 20 % réserve.

## Fichiers travaillés pendant cet audit

Modifiés :

- `config/environments/{custom_map,moroccan_mini_city,moroccan_mini_city_v2}.yaml`
- `scripts/navigation/{coverage_planner,path_follower}.py`
- `scripts/simulation/align_navigation_frame.py`
- `scripts/navigation/safety/{config,geofence,obstacles,recovery,ros_guard,trajectory,validation}.py`
- `scripts/run_full_inspection.sh`
- `scripts/analysis/{replay_capture_validation,validate_inspection_run}.py`
- `src/uas_earthen_inspection/launch/inspection_pipeline.launch.py`
- `src/uas_earthen_inspection/uas_earthen_inspection/{anomaly_tracking,detection_node,frame_validation,managed_inspection,per_waypoint_capture_node,revisit_waypoint_generator}.py`
- `tests/navigation/{test_launch_parameters,test_safety}.py`
- `src/uas_earthen_inspection/test/{test_frame_validation,test_revisit_pipeline}.py`

Nouveaux pendant cet audit :

- `src/uas_earthen_inspection/test/test_managed_inspection.py`
- `scripts/analysis/audit_capture_chain.py`
- `scripts/analysis/audit_frame_consistency.py`
- `scripts/analysis/test_managed_revisit_sitl.py`
- le présent document.

Certains fichiers de la première liste étaient déjà non suivis par Git au
début de l'audit ; cette liste décrit le travail de cette session, pas un
attribut de création de l'ensemble du diff Git.

## Reproduire les tests

Depuis la racine du dépôt :

```bash
docker run --rm --network none --entrypoint bash \
  -v "$PWD:/workspace:ro" uas/sim_stack:latest -lc \
  'source /opt/ros/humble/setup.bash; cd /workspace; python3 -m pytest -q tests/navigation src/uas_earthen_inspection/test -p no:cacheprovider'

bash -n scripts/run_full_inspection.sh
git diff --check
```

Lancement complet avec menu, ou carte explicite :

```bash
bash scripts/run_full_inspection.sh

HEADLESS=1 MISSION_TIMEOUT=600 STARTUP_TIMEOUT=600 \
  bash scripts/run_full_inspection.sh \
  gazebo_simulation/worlds/environments/moroccan_mini_city_v2.glb
```

En utilisation normale, `MISSION_TIMEOUT=0` évite une limite temporelle
arbitraire ; `600` ci-dessus borne seulement un essai de diagnostic.
Un profil inconnu ou incompatible avec le nom du GLB est refusé.
Les trois profils livrés définissent actuellement une façade rectangulaire
chacun. Plusieurs zones peuvent être déclarées avec `mission.regions` : leurs
waypoints sont concaténés dans une seule couverture, validés avant décollage,
et la fin de la première zone ne termine pas la mission. Les champs absents
d'une région héritent de `mission`. Exemple de subdivision du profil v2 :

```yaml
mission:
  # Conserver les champs de mission existants.
  regions:
    - name: partie_gauche
      facade_x_min: 5.0
      facade_x_max: 6.0
    - name: partie_droite
      facade_x_min: 6.0
      facade_x_max: 7.0
```

Le planificateur de bandes existant accepte les normales `[0,-1,0]` et
`[0,1,0]`. Les profils ne constituent pas une déclaration que toutes les
façades d'une ville sont automatiquement couvertes : une géométrie GLB ne
fournit pas à elle seule l'inventaire des zones métier à inspecter.

## Vérification RTX 4060

Le service `sim_stack` réserve un périphérique NVIDIA par UUID via Compose,
équivalent au passage GPU du conteneur ; le script sélectionne la RTX 4060.
L'identité est revérifiée par PyTorch dans le conteneur et dans le backend.

```bash
nvidia-smi --query-gpu=uuid,name,memory.used,utilization.gpu --format=csv
docker inspect uas_sim --format '{{json .HostConfig.DeviceRequests}}'

docker exec uas_sim bash -lc \
 'source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; python3 /home/uas/scripts/analysis/check_gpu_runtime.py'

docker exec uas_sim bash -lc \
 'source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; python3 /home/uas/scripts/analysis/verify_yolo_gpu.py --image /home/uas/rosbags/inspection_frames/waypoint_008_20261024_191620_302164.png --seconds 20'
```

Vérifié réellement : RTX 4060 Laptop GPU, 8 Gio, PyTorch `2.7.1+cu128`,
CUDA `12.8`, modèle **et résultats** sur `cuda:0`. Le diagnostic a exécuté
192 inférences supplémentaires pendant deux secondes. CUDA absent, mauvais
périphérique, poids absents ou sortie CPU provoquent une erreur explicite.

## Photos, rapports et mesures

Pour chaque exécution `RUN=full_inspection_YYYYMMDD_HHMMSS_PID` :

```text
rosbags/RUN/
  navigation_config.yaml          # profil effectivement aligné
  environment.glb
  gpu_check.log
  gpu_docker.json
  navigation.log
  yolo.log
  inspection_frames/             # captures acceptées identifiées
  anomalies/
    ANOM_001/initial.jpg
    ANOM_001/revisit.jpg          # uniquement après une revisite exploitable
    ANOM_001/initial_annotated.jpg
    ANOM_001/revisit_annotated.jpg
    ANOM_001/detection.json
    inspection_report.json
    inspection_report.md        # section anomalies réelles : confirmées uniquement
  bag/                          # RGB, IMU, GPS, batterie, poses et protocole
  analysis/camera_color_image_raw.mp4
  validation.json
```

Les détections brutes désignent les boîtes après NMS, avant suivi spatial.
Les observations fusionnées incluent les confirmations positives ; elles ne
représentent donc pas des anomalies supplémentaires. Une vue rejetée ou une
cible non observable n'est pas un faux positif établi.

Audit historique reproductible, sans vol ni publications ROS :

```bash
docker exec uas_sim bash -lc \
 'source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; python3 /home/uas/scripts/analysis/audit_capture_chain.py /home/uas/rosbags/full_inspection_20261024_191408_17833 --diagnose-rejected --output /home/uas/rosbags/full_inspection_20261024_191408_17833/capture_chain_audit.json'
```

Résultat historique : quatre captures RGB-D `640×480`, une boîte brute
reproduite. Les contrôles photométriques/profondeur laissent passer ces quatre
images : ils ne peuvent pas décider seuls si une arête représente une fissure.
Les archives ne permettent pas d'inventer une confirmation ou un décompte de
faux positifs. Le protocole de revisite est nécessaire pour conclure.

## Résultats exécutés

- Suite initiale : **83 réussites, 3 échecs**. Les trois tests concernés
  initialisaient incomplètement les nouveaux paramètres/états de mission ;
  leurs fixtures ont été corrigées sans supprimer les assertions de sécurité.
- Suite après corrections : **108 tests réussis** dans l'image ROS 2 Humble.
  Elle inclut les contrôles GPU simulés, géométrie SDF/TF, obstacles réels des
  GLB, trajectoires, erreurs de suivi, vitesse, captures fraîches, confirmations,
  faux positifs, doublons, anomalies inspectées, batterie et régions multiples.
- `bash -n scripts/run_full_inspection.sh` et compilation Python vérifiés.
- Les deux premiers vols d'audit ont terminé **incomplets**, avec atterrissage
  vérifié. Ils ont permis de reproduire la récupération répétée et les limites
  de recherche avant leur correction.
- Vol normal réussi : **`full_inspection_20261025_102856_5015`**.
  Quatre captures dédiées acceptées, quatre inférences YOLO CUDA, aucun waypoint
  échoué, aucune revisite en attente, atterrissage et désarmement vérifiés.
  Le validateur et l'export MP4 ont terminé avec un code de sortie nul.

| Mesure du vol normal réussi | Valeur |
|---|---:|
| Détections brutes après NMS | 0 |
| Observations fusionnées | 0 |
| Faux positifs établis | 0 |
| Anomalies uniques confirmées | 0 |

Ces zéros ne prouvent pas l'absence physique de défauts : ils décrivent la
sortie du modèle sur la façade configurée. Les photos de couverture sont dans
`rosbags/full_inspection_20261025_102856_5015/inspection_frames/` et le rapport
dans `anomalies/inspection_report.md`. Aucun `revisit.jpg` n'est créé dans ce
vol puisqu'aucun candidat n'a été détecté.

## Essai de revisites explicitement synthétique

Pour exercer les revisites même lorsque le modèle ne détecte aucun candidat :

```bash
HEADLESS=1 MISSION_TIMEOUT=600 STARTUP_TIMEOUT=600 SITL_TEST_REVISITS=1 \
  bash scripts/run_full_inspection.sh \
  gazebo_simulation/worlds/environments/moroccan_mini_city_v2.glb
```

Le script démarre alors un relais de test séparé **avant** la navigation. Le
vrai YOLO utilise toujours la RTX et les vraies images. Le relais ajoute deux
observations `TEST_CONFIRMED` du même point et un candidat
`TEST_FALSE_POSITIVE`. Lors de la revisite positive, la boîte de test est
projetée depuis son ancrage 3D avec le TF de l'exposition. Lors de la revisite
négative, aucune boîte de test n'est ajoutée. Ce protocole vérifie les vrais
déplacements et photos ; il ne mesure pas la précision du modèle.

Un fichier `synthetic_test.txt`, les classes `TEST_*` et
`synthetic_relay.log` identifient ces données. Ne jamais mélanger leurs
décomptes avec ceux d'un relevé réel. Sans ce drapeau, aucun relais ni aucune
hypothèse synthétique n'est lancé.

Essai synthétique réussi : **`full_inspection_20261025_105607_7370`**.
Les quatre captures de couverture et deux captures de revisite ont été
acceptées. Deux vols de revisite ont été réellement exécutés. Le validateur
vérifie les photos, observations, états et exports et produit
`synthetic_test_passed: true` et `landed_and_disarmed: true`.

| Mesure du test injecté, hors résultats métier | Valeur |
|---|---:|
| Boîtes injectées | 4 |
| Observations fusionnées | 2 |
| Faux positif de test | 1 |
| Anomalie de test confirmée | 1 |
| Cibles non résolues | 0 |

Les photos effectivement créées sont dans
`rosbags/full_inspection_20261025_105607_7370/anomalies/ANOM_001/{initial,revisit}.jpg`
et `ANOM_002/{initial,revisit}.jpg`. Le rapport détaillé est
`rosbags/full_inspection_20261025_105607_7370/anomalies/inspection_report.md`.
La boîte de confirmation synthétique a été vérifiée visuellement : elle est
dans la zone centrale de l'image. Cela valide le cadrage, sans transformer la
surface uniforme montrée en défaut physique réel.

Un essai intermédiaire avec sortie détecteur redirigée mais sans relais actif
(`full_inspection_20261025_104549_6121`) a aussi vérifié le comportement en
absence d'acquittement : abandon avec atterrissage, état incomplet et exports
conservés. Le démarrage automatique du relais évite désormais cette course
dans le mode `SITL_TEST_REVISITS=1`.
