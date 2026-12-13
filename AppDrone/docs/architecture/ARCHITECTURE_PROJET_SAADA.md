# Architecture de l’intégration AppDrone – Résidence Saada

État examiné en lecture seule le **13 novembre 2026**. Ce rapport décrit les fichiers présents dans les deux dépôts à cette date. Les chemins de code sont suivis de numéros de ligne observés pendant l’audit; ils pourront évoluer avec les prochaines modifications.

## 1. Vue d’ensemble

**AppDrone** est le portail métier : authentification, patrimoine immobilier, clients, inspections, anomalies, rapports, rendez-vous et interventions. **Autonomous-Drone-Inspection** prépare les points d’inspection, lance la simulation Gazebo/PX4, pilote le drone avec ROS, prend des photos, exécute YOLO et exporte les preuves. Un petit exécuteur Python sur l’hôte WSL relie les deux applications. L’API ne pilote pas Docker directement : elle transmet des demandes signées à cet exécuteur.

```mermaid
flowchart LR
  B[Navigateur] -->|HTTP /api| F[Frontend React]
  F --> A[API FastAPI]
  A <--> D[(PostgreSQL\nAppDrone)]
  A -->|HTTP local signé HMAC| E[Exécuteur WSL\nSQLite + file persistante]
  E -->|bash + Docker| S[Simulateur\nGazebo + PX4 SITL + ROS 2 + YOLO]
  S -->|runs, manifests, photos, rapports| R[(rosbags / résultats\ncheckpoint par mission)]
  R -->|volume RO| A
  E -->|état, sortie en cours| A
  A -->|état, galerie, rapport| F
```

Le navigateur transmet un périmètre et des références de cible, jamais une commande shell ni un chemin local. L’API valide les références contre son inventaire Saada, puis l’exécuteur refait le calcul réel du plan à partir des métadonnées et des géométries du simulateur. Sources : `AppDrone/backend/app/simulator.py:26-96`; `Autonomous-Drone-Inspection/scripts/appdrone_executor.py:52-130`.

## 2. Architecture d’AppDrone

### Frontend, pages et rôles

Le frontend est une application React/TypeScript avec React Router. `frontend/src/main.tsx:15-51` protège `/app`, expose le tableau de bord, le profil, les listes/détails génériques et la page dédiée `/app/saada`. `frontend/src/pages/Layout.tsx:91-145` adapte la navigation aux rôles :

- **Administrateur** : Résidence Saada, patrimoine, clients/techniciens, inspections, anomalies, signalements, interventions, rapports et journal d’activité.
- **Technicien** : inspections et interventions qui lui sont attribuées.
- **Client** : ses appartements, inspections publiées, rapports autorisés, signalements, interventions et demandes de reprise.

Les écrans métier génériques utilisent `RecordsPage`, `DetailPage` et `EntityForm`; Saada a son propre écran de préparation, suivi et galerie dans `frontend/src/pages/SaadaPage.tsx:14-77`. L’écran interroge l’état du simulateur toutes les deux secondes (`:27-40`), permet de filtrer les appartements par bâtiment/étage (`:21-22,61`), puis distingue préparation (`:55-65`), suivi (`:66-68`) et résultats (`:69-75`).

### Routes principales

Les routeurs sont montés sous `/api` dans `backend/app/main.py:95-99`.

| Route | Rôle |
|---|---|
| `GET /api/saada/tree`, `POST /api/saada/import` | Afficher/importer l’inventaire vérifié Saada. |
| `POST /api/saada/clients/{client_id}/apartments/{apartment_id}` et `DELETE ...` | Ajouter/retirer une association client-logement. |
| `GET /api/saada/executor`, `POST /api/saada/missions/plan` | Vérifier l’exécuteur et calculer le plan. |
| `POST /api/saada/missions/{id}/start`, `POST .../stop`, `GET .../{id}` | Lancer, demander le retour au H et suivre une mission. |
| `GET /api/saada/missions`, `GET /api/saada/missions/{id}/runs/{run}/frames/{name}` | Historique et lecture privée des photos de la mission. |
| `POST /api/saada/runs/{run}/import` | Import manuel idempotent d’un résultat archivé. |
| `GET/POST/PATCH /api/{kind}...` | CRUD métier générique, publication d’inspection, anomalies, interventions, etc. |
| `GET /api/reports/{id}/pdf` | Télécharger un rapport auquel l’utilisateur a accès. |

Les routes Saada et leurs garde-fous sont dans `backend/app/simulator.py:78-172,175-258,260-331`; les routes CRUD sont dans `backend/app/api.py:198-356,503-656,933-970,1082-1185`.

### Modèle de données

Dans l’inventaire importé, la hiérarchie visible est **Résidence → Bâtiment → étage/appartement**, mais le modèle ne possède pas de table `Floor` distincte : les étages et façades sont représentés comme des **zones** (`Zone.floor`, `Zone.kind`, `Zone.reference`). Le numéro d’étage est aussi stocké sur `Apartment.floor`. L’import idempotent reprend les références stables du fichier JSON du simulateur (`simulator.py:175-220`). L’inventaire utilisé annonce 16 bâtiments, 56 étages, 64 façades et 224 appartements, avec statut `mapped_and_landmarks_verified`.

Les relations importantes :

- Un client est relié à plusieurs appartements via `ClientApartment`; l’historique de propriété est séparé dans `Purchase` (`models.py:132-159`).
- Une inspection est liée à un bâtiment et peut concerner plusieurs appartements (`models.py:199-234`).
- Une anomalie est reliée à une inspection, éventuellement à une zone, et peut avoir des appartements concernés et des destinataires (`models.py:237-265`).
- Une photo importée est un `Attachment` lié à une inspection ou à une anomalie. Les références de run, waypoint, façade, étage, appartement candidat, pose et empreinte sont conservées dans `source_metadata` (`models.py:355-390`; `simulator.py:312-318`). Il n’existe pas d’entité `Photo` séparée.
- Un rapport est une version figée d’une inspection, avec destinataires liés à des achats ou à une association client-appartement (`models.py:410-444`).
- Une intervention peut viser un appartement ou une zone commune, être issue d’une anomalie ou d’un signalement et être assignée à un technicien (`models.py:288-342`). Les rendez-vous sont ses champs de date, créneau, réponse et statut.
- `AuditLog`, `CaseEvent`, `StatusChange` et `ResolutionDecision` tracent les actions et changements métier (`models.py:344-353,458-520`). Une mission simulateur a sa table dédiée `SimulatorMission` (`models.py:536-551`).

```mermaid
erDiagram
  RESIDENCE ||--o{ BUILDING : contient
  BUILDING ||--o{ ZONE : decrit_etages_facades
  BUILDING ||--o{ APARTMENT : contient
  USER ||--o{ CLIENT_APARTMENT : associe
  APARTMENT ||--o{ CLIENT_APARTMENT : autorise
  USER ||--o{ PURCHASE : possede_historique
  APARTMENT ||--o{ PURCHASE : concerne
  BUILDING ||--o{ INSPECTION : inspecte
  INSPECTION }o--o{ APARTMENT : concerne
  INSPECTION ||--o{ ANOMALY : releve
  ANOMALY }o--o{ APARTMENT : attribution
  INSPECTION ||--o{ ATTACHMENT : photos
  ANOMALY ||--o{ ATTACHMENT : preuves
  INSPECTION ||--o{ REPORT : versions
  REPORT ||--o{ REPORT_RECIPIENT : destinataires
  APARTMENT ||--o{ INTERVENTION : cible
  ANOMALY ||--o{ INTERVENTION : origine
  USER ||--o{ INTERVENTION : technicien
  USER ||--o{ SIMULATOR_MISSION : demande
```

### Autorisations

Les contrôles ne reposent pas seulement sur le menu : `access.py:50-58,60-80,111-176,177-247` construit les requêtes filtrées côté serveur. Un client ne voit que les appartements associés ou achetés, les inspections publiées liées à ces logements, les anomalies ayant des destinataires autorisés, et les rapports destinés à ses achats actifs ou associations conservées dans le snapshot. Un technicien est filtré par ses inspections responsables et interventions attribuées. Les détails passent par `accessible()` (`access.py:250-255`). Les actions Saada de lancement et d’import demandent `administrator` (`simulator.py:78-125,175-176,260-261`).

## 3. Architecture du simulateur

### Composants

- **Gazebo Harmonic** charge le monde Saada et le modèle du drone avec caméra RGB-D. Le GLB est `gazebo_simulation/worlds/environments/residence_saada.glb`; les métadonnées sont dans `residence_saada.metadata.json`. `config/environments/residence_saada.yaml` porte le profil de géométrie, spawn, placement, clôture, vitesse, poses, caméra et réglages de navigation.
- **PX4 SITL** simule l’autopilote. **MAVROS** expose l’état, l’armement, les poses/vitesses locales, les services de mode et les consignes OFFBOARD.
- **ROS 2 Humble** relie les bridges Gazebo, le planificateur, `path_follower`, le contrôle de capture, la synchronisation des repères, la détection et le monitoring. `docker/docker-compose.yml:27-98` décrit le service `sim_stack` et ses ressources GPU/montages. `scripts/run_full_inspection.sh:449-567` prépare le monde, démarre les bridges, l’enregistrement, le pipeline de perception et le lancement de navigation.
- **YOLOv11** traite chaque exposition acceptée, avec les poids désignés par `yolo_weights_path` dans `src/uas_earthen_inspection/config/inspection_params.yaml` (depuis le 30 nov. 2026 : `models/yolo/yolo_saada_ft1.pt`, mAP50 mesuré 0,690 sur les bâtiments de test B11–B16 ; l’ancien `yolo_earthen_v11.pt` mesurait 0,0021), seuils provenant de la configuration de lancement (`src/uas_earthen_inspection/launch/inspection_pipeline.launch.py:75-87`). CUDA est configuré sur `cuda:0`; le lanceur vérifie GPU/poids avant de démarrer (`run_full_inspection.sh:98-108`).

### Planification et sorties

Le script normal `scripts/run_full_inspection.sh` choisit Saada par défaut et refuse les autres cartes (`scripts/simulation/select_environment.sh:3-27`). Il prend `SPEED=1` par défaut, conserve l’option d’interface visible (`HEADLESS=0`) et exige un affichage à moins d’être en mode headless (`run_full_inspection.sh:8-25,99-108`). Le lancement ciblé est piloté par `MISSION_PROFILE=targeted` et un UUID `APP_MISSION_ID` (`:130-145`).

Pour Saada, le planificateur lit les géométries exportées et les références de façades/étages/appartements (`scripts/navigation/city_coverage.py:61-99`). Les points sont filtrés sur les références d’appartements sélectionnés (`:99-103`), validés contre les obstacles et la clôture (`:109-145`), puis ordonnés. Les surfaces communes ou candidates à plusieurs appartements restent `to_confirm` (`:133-138`). Le prévol élimine les points dont route ou retour ne sont pas validés (`scripts/appdrone_executor.py:97-123`). Les segments nécessaires entre points et le retour constituent le transit, distinct du nombre de points à photographier.

La campagne Saada découpe l’ensemble en sorties respectant le budget de vol et la réserve de retour. `saada_sorties.py:34-72` retire les points déjà complétés/échoués du checkpoint et choisit la prochaine sortie; `:75-110` ajoute uniquement les observations vérifiées après atterrissage sûr. `run_full_inspection.sh` peut donc être utilisé en mode normal comme en CLI, tandis que les missions AppDrone reçoivent leur propre dossier/checkpoint `rosbags/app_missions/<UUID>` (`appdrone_executor.py:83-92,289-299`; `saada_sorties.py:21-31`).

### Capture, inférence et exports

Le contrôleur `path_follower.py` attend les gates de démarrage et publie un point en repère odom (`:451-490,607-623`). Il suit couverture et revisites, et distingue le point visité de la capture qui a été acceptée/traitée (`:721-750,1251-1289`). Le nœud `per_waypoint_capture_node.py` associe les images RGB et profondeur par horodatage, rejette les données non fraîches, attache la pose de caméra lorsqu’elle est disponible et écrit un JPEG avec sidecar JSON (`:160-240`). Le pipeline `inspection_pipeline.launch.py:59-87,91-130` démarre capture et `detection_node.py`, avec `use_sim_time` et le backend YOLO.

Les sorties se trouvent sous `rosbags/full_inspection_<date>_<pid>/` : `navigation.log`, `coverage_plan.json`, `coverage_preflight.json`, `app_mission.json` (missions ciblées), `inspection_frames/*.jpg` et leurs `.json`, `anomalies/inspection_report.json`, `anomalies/mission_summary.json`, `mission_summary.json`, `run_status.json`, `landing.log`, `yolo.log`, bag ROS, exports CSV/MP4 et journaux de ressources. La fin du script conserve d’abord le contrôleur et les enregistreurs pendant l’atterrissage, puis clôture le bag et exporte l’analyse/vidéo (`run_full_inspection.sh:250-335`).

## 4. Intégration entre AppDrone et le simulateur

1. Dans `/app/saada`, l’administrateur choisit toute la résidence, des bâtiments ou des appartements. La page envoie seulement `scope` et `target_references` (`frontend/src/pages/SaadaPage.tsx:55-64`).
2. L’API valide format, unicité, périmètre et appartenance à l’inventaire Saada (`backend/app/simulator.py:51-65,83-96`). Elle génère l’UUID puis signe la requête vers l’exécuteur par HMAC, avec timestamp et nonce pour empêcher le rejeu (`:26-48`).
3. L’exécuteur relit les métadonnées, construit le plan avec les fonctions réelles du planificateur et valide le retour au H. Il garde la configuration et le plan sous `rosbags/app_missions/<UUID>` (`scripts/appdrone_executor.py:52-130`).
4. Au lancement, la file SQLite, la clé d’idempotence et le verrou empêchent les lancements doublons/concurrents (`appdrone_executor.py:228-238,282-301`). Le processus appelle le lanceur réel avec `HEADLESS=0`, `UAS_SIM_SPEED=1`, le profil ciblé et le checkpoint de mission (`:208-225`).
5. Le script crée un `app_mission.json` associant explicitement UUID et run (`run_full_inspection.sh:138-145`). Pendant le vol, `path_follower` met à jour le fichier `live.json` avec phase, armement, mode, points prévus/atteints/capturés/échoués et retour (`path_follower.py:1489-1511`). L’exécuteur ne rattache que les manifests ayant le même UUID (`appdrone_executor.py:133-174`).
6. L’API importe les sorties qui possèdent leur `mission_summary.json` et rend leurs JPEG disponibles depuis le stockage monté (`backend/app/simulator.py:124-149,160-172`). Les références de nom de fichier ne suffisent pas : la mission et le run sont validés par leurs manifests.

```mermaid
sequenceDiagram
  actor Admin as Administrateur
  participant UI as AppDrone navigateur
  participant API as API FastAPI
  participant DB as PostgreSQL
  participant EX as Exécuteur WSL
  participant SIM as Script + Gazebo/PX4/ROS/YOLO
  participant FS as rosbags et checkpoints
  Admin->>UI: Choisit périmètre et références Saada
  UI->>API: POST /saada/missions/plan
  API->>DB: Valide les références
  API->>EX: Plan signé (UUID + cibles)
  EX->>SIM: Plan réel et test des routes/retour
  EX-->>API: Points, transits, indisponibilités
  API->>DB: Enregistre SimulatorMission planned
  API-->>UI: Plan et résumé
  Admin->>UI: Lance l’inspection
  UI->>API: POST /missions/{id}/start
  API->>EX: Demande idempotente signée
  EX->>FS: File persistante + checkpoint UUID
  EX->>SIM: run_full_inspection.sh (profil ciblé)
  SIM->>FS: app_mission.json, live.json, logs, photos, rapports
  UI->>API: GET /missions/{id} (polling)
  API->>EX: /status
  EX-->>API: phase, sortie et runs portant le même UUID
  API->>FS: Lit manifest, summary, sidecars et JPEG
  API->>DB: Importe inspection, attachments et candidates sans doublon
  API-->>UI: Progression et galerie
```

**Point prévu** : figurant dans le plan validé. **Point atteint/visité** : le contrôleur est arrivé à la pose, ce qui n’atteste pas d’une photo. **Point photographié/validé** : la capture a passé les contrôles de fraîcheur RGB-D, a été enregistrée avec sidecar et hash, et la preuve a été importée. Les compteurs distincts se trouvent dans le statut live (`path_follower.py:1497-1504`) et les fichiers de capture (`per_waypoint_capture_node.py:214-240`).

## 5. Arrêt, retour au H et reprise

Le bouton « Arrêter et revenir au H » demande une confirmation, puis l’API écrit une demande d’arrêt dans l’exécuteur (`SaadaPage.tsx:38`; `simulator.py:113-121`). L’exécuteur crée `rosbags/app_missions/<UUID>/stop.request` sans tuer le processus Docker (`appdrone_executor.py:302-309`).

- **Avant le premier décollage** : la file vérifie le marqueur avant de lancer une sortie (`appdrone_executor.py:208-213`). Dans le contrôleur, une demande au sol avant le démarrage met la mission en arrêt au sol (`path_follower.py:607-619`). Le comportement dépend donc du point précis où le marqueur arrive; un arrêt au sol n’est pas présenté comme un vol ni comme un retour effectué.
- **Pendant le vol** : le timer 20 Hz lit le marqueur et, si le drone est armé, appelle `_begin_return('operator_requested_return_to_H')` (`path_follower.py:607-619,1073-1087`). Le contrôleur suit ensuite sa logique de retour et d’atterrissage. Il peut néanmoins entrer en EMERGENCY/AUTO.LAND si le trajet de retour ou le point de maintien n’est plus sûr; ce résultat est alors un atterrissage de repli, pas nécessairement un trajet de retour normal.
- **Entre deux sorties** : `saada_sorties.py:338-343` vérifie le marqueur avant de lancer une nouvelle sortie; après atterrissage confirmé, `:380-384` arrête la campagne au lieu d’enchaîner.

Le simulateur enregistre séparément le résultat d’inspection et le résultat de retour/atterrissage dans `run_status.json` et les résumés (`path_follower.py:670-690,988-1005`). La preuve de « sur H » exige `landing_result.status == landed_on_H` et une erreur horizontale sous 0,5 m; l’interface affiche aussi la distance et distingue le repli (`SaadaPage.tsx:45-49,66-68`). Si le retour échoue, la cause du contrôleur et le résultat réel restent dans le résumé, les journaux et les captures éventuelles. Le script finalise ensuite le bag et l’export avant la fin (`run_full_inspection.sh:257-335`).

Pour la campagne complète, le checkpoint global est associé à l’empreinte de l’asset, de la configuration et des métadonnées; une sortie n’est validée qu’après vérification de la preuve de capture et du retour (`saada_sorties.py:75-110,126-133`). Une mission AppDrone a un checkpoint séparé sous `rosbags/app_missions/<UUID>/checkpoint.json`, distinct du checkpoint global (`appdrone_executor.py:289-299`). Si l’exécuteur redémarre et ne peut confirmer qu’un processus existe, il rapproche la mission des manifests et la marque `recovery_required` si le résultat n’est pas déterminable (`appdrone_executor.py:177-205`); il ne relance pas aveuglément le vol.

## 6. De la photo au client

À chaque demande de photo, le contrôleur ajoute l’UUID, le run, waypoint, empreinte du plan, pose de caméra, transformée et références de cible dans le contexte (`path_follower.py:1255-1282`). Les métadonnées côté planner donnent bâtiment, façade, étage, candidats d’appartements et éventuellement références sélectionnées (`city_coverage.py:127-138`). Une capture peut donc représenter une façade commune ou plusieurs logements. Le champ `apartment_candidates` n’est pas une preuve d’attribution du défaut : il est conservé avec `apartment_association='to_confirm'`.

L’import côté API groupe les photos par référence bâtiment contenue dans les sidecars; les photos sans rattachement sont comptées séparément. Il conserve les champs run, request, waypoint, bâtiment, façade, étage, appartement et candidats (`simulator.py:274-318`). Les runs couvrant plusieurs bâtiments sont scindés en inspections par bâtiment; leurs anomalies YOLO ne sont pas automatiquement assignées à un logement. Chaque anomalie importée est en état `to_review`, avec attribution ambiguë (`simulator.py:319-329`).

Trois notions sont donc distinctes :

1. **Détection brute** : résultat du détecteur, avec classe, score et boîte si fournis (`detection_node.py:488-528`).
2. **Anomalie candidate** : résultat importé qui demande une vérification humaine; un seuil de confiance ne suffit pas à confirmer le défaut (`simulator.py:319-329`).
3. **Anomalie confirmée** : décision de revue dans l’application, avec attribution et destinataires établis. Les anomalies ambiguës restent à confirmer avant d’être montrées aux clients.

La page Saada affiche les compteurs et les informations de détection, et précise que le score n’est pas une confirmation (`SaadaPage.tsx:69-75`). Une photo et sa détection sont conservées même si aucun défaut n’est finalement confirmé. Les fichiers image sont servis par une route admin qui vérifie que le `app_mission.json` correspond à la mission (`simulator.py:160-172`). Le contrôle client générique s’effectue par `scoped_query` et `accessible` (`access.py:177-247,250-255`).

Le parcours métier existant est : l’administrateur examine l’inspection et ses pièces, la soumet à validation puis la publie; `POST /api/inspections/{id}/publish` exige inspection terminée, approuvée, conclusion et destinataires et crée une version de rapport (`api.py:522-566`; `report_versions.py:26-167`). Le PDF est délivré après autorisation (`api.py:1067-1079`). Une intervention peut être créée à partir d’une anomalie, d’un ticket ou d’une zone commune, assignée à un technicien et planifiée avec date/créneau; les champs sont sur `Intervention` (`models.py:288-342`) et les routes de rendez-vous dans `business.py:108-135`. Les actions administrateur sont écrites au journal par les services d’audit, notamment import et lancement/arrêt Saada (`simulator.py:93-95,107-121,329-330`).

**Limite observée dans l’intégration actuelle** : l’import des détections de runs multi-bâtiments laisse les détections sans attribution (`raw_detections_unassigned`) au lieu de les rattacher arbitrairement (`simulator.py:319-331`). Les clients n’accèdent qu’aux rapports publiés et anomalies explicitement destinés à leurs appartements; les captures Saada brutes sont actuellement exposées par la route réservée à l’administrateur.

## 7. Exécution dans WSL et Docker

### Ce qui tourne où

- **Hôte WSL** : navigateur, frontend servi en conteneur, conteneurs AppDrone, exécuteur Python lancé à la demande, scripts d’orchestration, Docker CLI, fichiers du dépôt et répertoire `rosbags`.
- **API AppDrone** : FastAPI et SQLAlchemy; PostgreSQL est un service séparé. Le frontend est servi séparément et appelle l’API.
- **Exécuteur WSL** : serveur HTTP local port 8765, file persistante SQLite à `rosbags/app_missions/executor.sqlite3`, verrou de mission et sous-processus du script de lancement (`scripts/appdrone_executor.py:20-25,29-43,322-348`). HMAC est vérifié sur chaque requête (`:246-258`). L’accès à Docker reste du côté exécuteur/hôte.
- **Conteneur `uas_sim`** : image `uas/sim_stack`, réseau host pour DDS, environnement GPU, interface Gazebo selon les montages display. Montages importants : sources ROS (`src`), scripts, `docker`, mondes GLB en lecture seule, répertoire du dépôt en lecture seule, `rosbags` en écriture, volume persistant PX4 (`docker/docker-compose.yml:27-98`). L’interface graphique passe par X11/WSLg; le GPU sert à YOLO/CUDA et au rendu configuré.
- **PostgreSQL AppDrone** : volume nommé persistant pour les dossiers métier; le volume uploads conserve les photos et documents importés (`AppDrone/docker-compose.yml:3-17,42-52,75-77`). L’API reçoit les métadonnées et `rosbags` en lecture seule, un secret d’exécuteur en montage lecture seule et joint l’hôte via `host.docker.internal` (`:19-52`). Aucun secret n’est reproduit dans ce rapport.

### Commandes documentées (non exécutées dans cet audit)

```bash
cd /home/amine/Project/AppDrone
docker compose up -d --build
```

```bash
cd /home/amine/Project/Autonomous-Drone-Inspection
python3 scripts/appdrone_executor.py \
  --root /home/amine/Project/Autonomous-Drone-Inspection \
  --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret
```

Le lancement normal en CLI reste `bash scripts/run_full_inspection.sh`; il sélectionne Saada par défaut (`scripts/run_full_inspection.sh:8-25,50-63`). L’interface visible est le comportement par défaut, sous réserve de WSLg/display (`:107`). Ces commandes viennent de la note [`PAUSE_SAADA.md`](https://github.com/aMiNe-eLKaRMi/Drone/blob/863ad36/AppDrone/docs/validation/PAUSE_SAADA.md) (archivée hors du dépôt le 13 déc. 2026, conservée dans l’historique Git); elles sont reproduites à titre documentaire et n’ont pas été lancées ici.

### Vérification des conteneurs au moment de cet audit

Les branches locales sont `AppDrone:test` et `Autonomous-Drone-Inspection:main` (alignée avec `origin/main` avant ses modifications locales). Le conteneur `uas_sim` était **exited** lors de l’inspection du 13 novembre, malgré l’état « Up » consigné dans la note du 12 novembre. Les conteneurs `residia-api-1` et `residia-e2e-api-1` étaient également **exited**. Docker a permis de lire les identifiants d’images et les montages : `uas_sim` monte les scripts, le dossier `inspection`, les mondes et `rosbags` du dépôt simulateur; les API montent les métadonnées et (pour le conteneur principal) le dossier `rosbags` en RO. Les modules internes n’ont pas pu être hachés, car les conteneurs étaient arrêtés; le code exécuté dans ces images ne peut donc pas être déclaré identique ou différent du checkout local à partir de ces éléments seuls. L’API e2e n’avait pas de bind mount du code AppDrone, ce qui signifie que son code venait de l’image, mais l’image n’a pas été ouverte ni comparée au fichier local.

## 8. État actuel et validation

### Résultats archivés

| Mission / run | Preuves | Ce que cela démontre |
|---|---|---|
| `b36b9deb-46b5-4eb2-a238-763f1d95d86a` — `rosbags/full_inspection_20261112_211335_17054/` | `run_status.json`, `mission_summary.json`, `navigation.log:860-862`; 3 JPEG dont 2 valides pour YOLO | Vol ciblé simulé, 2/2 points inspectés, retour confirmé et atterrissage `landed_on_H` à **0,0268 m**; exit 0 et export réussi. |
| `3c07406b-0ddf-45d9-b4fe-bd741fb5e300` — `rosbags/full_inspection_20261112_212345_23151/` | `run_status.json`, `mission_summary.json`, `navigation.log:760,792`; 2 JPEG | 2/2 captures et retour H confirmé à **0,0766 m**, mais la mission est `navigation_failed` après `frame_sync_invalid: physical:no_acquisition_interpolation_bracket`. C’est une preuve de captures et d’atterrissage, pas d’une mission sans défaut. |
| `c0eb3555-a623-4da7-9bd8-927265face14` — `rosbags/full_inspection_20261112_213227_28304/` | `navigation.log:200-228`, `run_status.json`, capture UI `05-arret-retour-h.png` | Le navigateur a demandé un arrêt pendant le décollage; le contrôleur a reçu l’ordre, la route de maintien a échoué et l’atterrissage de repli au H est confirmé à environ **0,0001 m**. Aucune capture; le retour en vol normal n’a pas été démontré. |
| `3d5f32af-6732-44d6-bbbf-6533a1178132` — `rosbags/full_inspection_20261112_210315_14416/` | `run_status.json` | Échec au prévol, 0 point prévu, aucun armement/capture. Ce n’est pas un vol. |

Les manifests de mission, logs, JPEG, bags, exports et checkpoints sont conservés dans les dossiers indiqués. Les captures navigateur `01-preparation.png` à `05-arret-retour-h.png` sont dans `AppDrone/docs/validation/saada_browser_20261112/`.

### Fonctionnalités et niveau de preuve

| Fonction | État | Preuve / ce qui reste à établir |
|---|---|---|
| Inventaire Saada et références stables | Implémenté; métadonnées archivées et relues | `residence_saada.metadata.json`; 16 bâtiments, 56 étages, 64 façades, 224 appartements. Répétabilité vérifiée dans le code d’import; une nouvelle migration n’a pas été exécutée dans cet audit. |
| Choix résidence/bâtiments/appartements et plan réel | Plan A02 validé dans le navigateur après correction; plan complet seulement prévolé | `saada-plan-only.spec.ts` : 2 points, 2 segments de transit, aucune cible indisponible, aucun `/start`. L’archive `Autonomous-Drone-Inspection/docs/validation/saada_mission/preflight_complete.json` établit 1 628 points, 1 628 routes validées, 0 vue indisponible et 3 points de retour. La somme des segments de ces routes est 111; le chiffre antérieur de 74 n’est pas établi par ce fichier. Aucun vol complet n’a été lancé. |
| Lancement navigateur, association UUID/run et file exclusive | Implémenté; quatre runs simulés exécutés au total | Manifests `app_mission.json`, SQLite de l’exécuteur et dossiers de runs. Aucun test n’a encore provoqué un redémarrage de l’exécuteur pendant un vol actif. |
| Capture photo et import idempotent | Trois vols ont produit 6 JPEG au total; le dernier import est vérifié dans l’interface | Runs `211335`, `212345` et `full_inspection_20261113_125557_7813`; la dernière capture est valide, importée et affiche le parcours « Préparer le rapport ». YOLO n’a rapporté aucune anomalie confirmée. |
| Suivi navigateur | Résultat importé du nouveau vol affiché | `saada-stop-result.spec.ts` : 1 passed; le run montre 1 capture valide sur 2, résultat d’inspection interrompue, atterrissage au H à 0,0127 m et 1 seule sortie. Le test e2e du vol a atteint ces mêmes états mais a échoué sur une assertion d’interface lancée avant la fin de l’import; l’attente a été corrigée, sans relancer un vol. |
| Demande d’arrêt coopératif pendant un vol | Vérifiée en vol simulé à SPEED=1 après une capture valide | Mission `7515bcec-a99b-4703-ac98-e1f17f720c8d`, `navigation.log:517,532-534,862,901-904`; le contrôleur a reçu `operator_requested_return_to_H`, est revenu au H, a atterri et s’est désarmé à 0,0127 m. Le JPEG et son sidecar sont conservés. Aucun run suivant n’a démarré. Le chaînage normal d’une deuxième sortie reste à valider. |
| Rapport client, droits et intervention | Fonctions métier présentes dans l’application; non validées de bout en bout avec les photos Saada de ces vols | Publication exige revue et destinataires (`api.py:522-566`). Le test navigateur a ouvert le parcours « Préparer le rapport », pas envoyé de rapport réel. Vérifier ensuite l’attribution ambiguë, le regroupement multi-appartements et l’isolation des clients. |
| Campagne complète et deuxième sortie automatique | Mécanisme de checkpoint présent; chaînage après retour réussi non démontré | `saada_sorties.py:338-389`. Le dernier vol ciblé a été arrêté pendant la deuxième vue : 1 run, aucune sortie suivante. Le plan complet est prévolé, mais aucune campagne n’a été lancée. |
| Dernier `saada-stop-flight.spec.ts` | Le premier 422 de préparation est corrigé; l’essai de vol a réussi, puis le test a révélé une course d’import | Le premier 422 venait de l’A* arrêté au plafond de 25 000 nœuds avec une frontière non vide; une relance bornée trouve maintenant une route. Un processus d’exécuteur déjà chargé a conservé l’ancien module jusqu’à son redémarrage. Le vol suivant a atteint l’arrêt et l’atterrissage; le test s’est arrêté sur l’affichage trop tôt de « Inspection interrompue ». `saada-stop-flight.spec.ts` attend maintenant l’export. `saada-stop-result.spec.ts` valide le résultat importé sans relancer de vol. |
| Code exact dans le conteneur simulé | Vérifié pour les fichiers de navigation utilisés par le dernier vol | L’empreinte de `/home/uas/scripts/navigation/preflight_city_coverage.py` correspond au fichier candidat hôte; `source_snapshot/sha256.json` du run correspond à `path_follower.py`. L’exécuteur WSL a été redémarré après correction avant le vol. |

### Ordre de reprise recommandé

1. Comparer le 422 Playwright et l’aperçu signé HTTP 200 pour `SAADA-PREVIEW-42-B01-E00-A02`, sans démarrer de vol; vérifier les données, références et routes retenues à chaque étape.
2. Redémarrer explicitement l’exécuteur et la stack AppDrone selon les commandes documentées, puis vérifier les montages réels et empreintes internes de code avant un nouvel essai.
3. Après explication du 422, répéter une mission courte ciblée, avec prévol actif; confirmer plan, armement, deux photos, import exact de la mission et atterrissage normal au H.
4. Répéter l’arrêt coopératif pendant une phase de vol sûre, puis entre deux sorties; vérifier qu’aucune nouvelle sortie ne démarre après la demande.
5. Valider la galerie, les métadonnées par photo, une détection brute/candidate et l’absence d’exposition d’une attribution ambiguë aux clients.
6. Terminer par une prévisualisation de campagne complète, puis une campagne contrôlée prouvant checkpoint et deuxième sortie automatique. Garder les rapports en prévisualisation ou destinataire de test.

**Pause conservée.** Aucun vol, test Playwright, rebuild ou migration n’a été exécuté pour produire ce rapport. Le seul fichier créé par cette étape est ce document.
