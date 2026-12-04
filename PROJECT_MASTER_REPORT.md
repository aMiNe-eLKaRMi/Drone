# PROJECT MASTER REPORT — AppDrone / Résidia × Autonomous-Drone-Inspection (Résidence Saada)

> **Mise à jour du 1er déc. 2026** : l'état à jour (correction du modèle 3D, déploiement local, profil capteurs, scénarios d'échec, problèmes ISS-34 à ISS-51 et décisions en attente) est dans `PROJECT_FINALIZATION/17_FINAL_ACCEPTANCE_REPORT.md` et `PROJECT_FINALIZATION/CURRENT_PROGRESS.md`. Le texte ci-dessous est conservé tel quel, comme historique.


> **Date de l'audit** : 29 novembre 2026, 22:00–23:00 UTC.
> **Auteur** : audit réalisé par l'assistant (Claude) en lecture seule, sur le système de fichiers local de l'utilisateur.
> **Périmètre** : `/home/amine/Project/AppDrone`, `/home/amine/Project/Autonomous-Drone-Inspection`, `/home/amine/Project/DataSum`, l'historique des sessions de travail (12 → 29 nov. 2026), les documents de validation et les bases de données en service.
>
> **Règle de lecture.** Chaque affirmation est marquée :
> - **[VÉRIFIÉ]** : constatée pendant cet audit (fichier lu, commande exécutée, test relancé) ;
> - **[DOC]** : reprise d'un document du projet, non revérifiée ;
> - **[HYP]** : hypothèse ;
> - **[REC]** : recommandation.
>
> Aucun fichier, algorithme ni configuration du projet n'a été modifié pendant cet audit. Les seules exécutions sont des lectures, des requêtes SQL `SELECT` et des suites de tests.

---

## Sommaire

1. Présentation générale du projet
2. Architecture globale
3. Technologies utilisées
4. Fonctionnalités
5. Historique et phases de développement
6. Ce qui a été réalisé (avec preuves)
7. État actuel du projet
8. Audit technique et qualité du code
9. Algorithmes, IA et traitement des données
10. Tests et validation
11. Ce qui reste à réaliser
12. Feuille de route
13. Installation, configuration et exécution
14. Transmission du contexte (voir aussi `PROJECT_HANDOVER.md`)
15. Conclusion et recommandations
16. Annexes : ressources non consultées, contradictions relevées

---

## 1. Présentation générale du projet

### 1.1 Nom

Le projet porte plusieurs noms selon les documents.

| Nom | Où | Désigne |
|---|---|---|
| **Résidia** (« Résidia V2 — Gestion immobilière et maintenance ») | `AppDrone/README.md` | l'application web |
| **AppDrone** | dépôt `github.com/ayaabbay/AppDrone` | l'application web étendue au pilotage drone |
| **Autonomous UAV Inspection of Earthen Heritage Architecture** | dépôt `Autonomous-Drone-Inspection` (`github.com/aMiNe-eLKaRMi/Autonomous-Drone-Inspection-`) | la simulation et l'IA |
| « Surveillance d'Infrastructure Bâtie par Drone Autonome et Vision par Ordinateur » | `AppDrone/projet_description.pdf` (10 p.) | la description d'origine |
| **Résidence Saada** (`SAADA-PREVIEW-42`) | partout | la résidence simulée de 16 bâtiments qui sert de terrain d'essai |

### 1.2 Contexte et origine [DOC — `projet_description.pdf`]

Le document d'origine est daté de 2025, pour une « Compétition d'Innovation Technologique », avec une équipe de 4 ingénieurs et une période avril–mai 2025. Il part de la vulnérabilité du patrimoine bâti marocain (pisé, terre crue, médinas, ksours), du séisme d'Al Haouz (sept. 2023) et des limites des inspections manuelles : lentes, coûteuses, dangereuses et subjectives.

### 1.3 Problématique

Peut-on concevoir un système autonome qui inspecte une façade, la cartographie en 3D et en détecte les défauts de manière objective, sans intervention humaine directe ?

Le projet actuel a élargi cette question à un **service après-vente immobilier**. Une société gère des résidences, des clients propriétaires, des inspections, des anomalies et des interventions. Le drone simulé inspecte les façades d'une résidence, et les résultats sont rattachés aux bâtiments, aux appartements et aux clients.

### 1.4 Objectif principal

Fournir une chaîne complète, utilisable depuis un navigateur :
1. sélection d'une cible (résidence, bâtiment ou appartement) ;
2. plan de vol sûr ;
3. vol autonome simulé (PX4 SITL + Gazebo) ;
4. photos géoréférencées ;
5. détection de défauts (YOLO) ;
6. import dans l'application de gestion ;
7. revue humaine, rapports et interventions.

### 1.5 Objectifs secondaires

- **[DOC, PDF]** Le PDF prévoyait :
  - un monde Gazebo réaliste ;
  - une navigation autonome RTAB-Map + EKF2 + OctoMap et un balayage « lawnmower » ;
  - un jeu de données SDNET2018 + MBDD2025 augmenté ;
  - un modèle YOLOv11n-seg (segmentation) ;
  - une inférence hors ligne sur rosbag et une visualisation RViz2.
- Côté gestion immobilière (Résidia V1/V2) :
  - comptes et rôles, patrimoine, achats et transferts ;
  - inspections manuelles, anomalies, signalements, interventions, rendez-vous ;
  - rapports PDF versionnés, notifications, sauvegarde et restauration.
- Côté intégration (oct.–nov. 2026) :
  - exécuteur sécurisé, campagnes multi-sorties avec checkpoint et reprise ;
  - vue 3D, nomenclature courte (Bâtiment A, appartements A1…) ;
  - inspection ciblée d'un appartement, vidéo de vol.

### 1.6 Public cible

| Rôle | Ce qu'il fait |
|---|---|
| Administrateur (gestionnaire) | gère tout ; seul à piloter les missions drone |
| Client propriétaire | voit ses biens, ses inspections publiées, ses rapports ; fait des signalements |
| Technicien | inspections terrain, interventions |

La documentation d'origine cite aussi, de manière secondaire, le patrimoine public et l'expertise post-sismique.

### 1.7 Proposition de valeur

- Inspection de façade rapide, traçable (photo + pose + plan scellé) et sans exposition humaine.
- Résultats directement exploitables dans un outil métier existant, avec contrôle d'accès par client.

### 1.8 Périmètre fonctionnel

1. Gestion immobilière complète (Résidia V2) — en service.
2. Pilotage de missions drone simulées depuis le navigateur — en service, en simulation uniquement.
3. Analyse YOLO intégrée en vol — qualité non évaluée.

**Hors périmètre actuel** : drone physique, temps réel embarqué (Jetson/TensorRT), U-Net, HBIM, carte géographique, maintenance préventive.

### 1.9 Résultat final attendu

Une plateforme où un gestionnaire lance une inspection drone d'une résidence, d'un bâtiment ou d'un logement. Il obtient la couverture prouvée de chaque façade, des photos et une vidéo, des anomalies candidates revues par un humain, puis un rapport publié au bon client.

---

## 2. Architecture globale

### 2.1 Vue d'ensemble [VÉRIFIÉ]

```mermaid
flowchart LR
  subgraph Navigateur
    U[Admin / client / technicien]
  end
  subgraph "Docker Desktop — projet compose 'residia' (127.0.0.1)"
    WEB[web : Nginx 1.28 + React 19 build<br/>:8080]
    API[api : FastAPI 0.162 / Uvicorn<br/>:8000]
    DB[(db : PostgreSQL 17)]
    FILES[simulator-files : alpine<br/>montages RO du simulateur]
  end
  subgraph "WSL (FedoraLinux-44) — hôte"
    EX[appdrone_executor.py<br/>systemd --user, 0.0.0.0:8765<br/>SQLite executor.sqlite3]
    RUN[run_full_inspection.sh<br/>saada_sorties / preflight]
  end
  subgraph "Docker — conteneur uas_sim (Ubuntu 22.04)"
    GZ[Gazebo Harmonic 8.15<br/>monde Saada GLB]
    PX4[PX4 SITL v1.15.2]
    MAV[MAVROS 2.16]
    NAV[path_follower + safety<br/>frame_sync, flight_gates]
    CAP[per_waypoint_capture<br/>detection_node YOLO11s CUDA<br/>managed_inspection revisites]
    REC[rosbag2 + flight_video_recorder]
  end
  RB[(rosbags/ : runs,<br/>app_missions/, checkpoints)]
  DS[(DataSum : 1 628 photos)]

  U -->|HTTPS local / sessionStorage token| WEB -->|/api| API
  API <--> DB
  API -->|HMAC + nonce + horodatage| EX
  EX --> RUN -->|docker exec| GZ & PX4 & MAV & NAV & CAP & REC
  GZ <--> PX4 <--> MAV <--> NAV
  CAP --> RB
  REC --> RB
  NAV --> RB
  API -->|lecture RO /simulator/rosbags| RB
  RB -.build_datasum.py.-> DS
```

### 2.2 Composants et modules

**AppDrone** (`/home/amine/Project/AppDrone`, branche `test`, 2 commits : `ba671b9` du 5 nov. « Premier commit », `17a7cbe` du 28 nov. « test_v1 ») :

| Dossier / fichier | Rôle | Taille |
|---|---|---|
| `backend/app/api.py` | API métier, listes, tableau de bord | 1 246 l. |
| `backend/app/simulator.py` | routes `/saada/*` : arbre, plans, missions, import des runs, frames, vidéo, détections | 932 l. |
| `backend/app/business.py`, `workflows.py`, `services.py` | règles métier V2 | — |
| `backend/app/models.py` | modèle SQLAlchemy | 557 l. |
| `backend/app/access.py`, `auth.py`, `security.py` | autorisations, sessions, Argon2id | — |
| `backend/app/reports.py`, `report_versions.py` | PDF ReportLab, versions figées | — |
| `backend/app/nomenclature.py` | codes courts Bâtiment A / A1 | — |
| `backend/app/saada_surfaces.py` | empreinte photo et localisation d'un point (port du module simulateur) | — |
| `backend/alembic/versions/` | 6 migrations, tête `dd0105` | — |
| `frontend/src/pages/*` | React | 7 572 l. TS/TSX |
| `frontend/src/pages/InspectionsPage.tsx` | pilotage Saada | — |
| `frontend/src/pages/SaadaModelViewer.tsx` | vue 3D three.js | — |
| `frontend/e2e/` | specs Playwright et sondes Python | 53 fichiers |
| `scripts/` | sauvegarde, restauration, `ensure_docker_mounts.sh` | — |
| `docs/` | règles V2, exploitation, validations | — |

**Autonomous-Drone-Inspection** (`/home/amine/Project/Autonomous-Drone-Inspection`, `main`, **1 seul commit** « Initial project import » du 12 nov.) :

| Dossier / fichier | Rôle |
|---|---|
| `scripts/appdrone_executor.py` | **non suivi par git** ; service HTTP, file de missions, réconciliation, reprise, récupération hors H |
| `scripts/run_full_inspection.sh` | orchestration d'un run (monde, PX4, MAVROS, pont caméra, navigation, YOLO, bag, export) |
| `scripts/navigation/` | `city_coverage.py` (plan), `exterior_coverage.py`, `apartment_surfaces.py` (non suivi), `preflight_city_coverage.py`, `saada_sorties.py`, `path_follower.py`, `safety/*` |
| `scripts/simulation/` | préparation du monde, profils caméra et PX4, ponts |
| `scripts/analysis/` | audits, export, monitoring, vidéo, DataSum |
| `src/uas_earthen_inspection/` | paquet ROS 2 : capture, détection, revisites, suivi des anomalies |
| `gazebo_simulation/worlds/environments/` | GLB Saada, métadonnées Résidia, source |
| `config/environments/residence_saada.yaml` | profil de mission |
| `tests/` | navigation, analysis, simulation |
| `models/yolo/yolo_earthen_v11.pt` | poids YOLO (19 Mo) |
| `rosbags/` | runs, `app_missions/`, sauvegardes ; 19 Go, non versionné |

Code Python : 23 302 lignes dans `scripts` et `src`.

**DataSum** (`/home/amine/Project/DataSum`) : 1 628 photos JPEG, une par point de la campagne, plus `index.csv`, `metadata/` et `README.md` ; 179 Mo.

### 2.3 Organisation des données

- **PostgreSQL (`residia-db-1`, volume `residia_postgres_data`)**, comptages exacts [VÉRIFIÉ] :

  | Table | Lignes |
  |---|---:|
  | users | 7 (4 clients) |
  | residences / buildings / apartments | 3 / 20 / 240 |
  | zones | 126 |
  | purchases | 12 |
  | inspections | 167 (159 issues du simulateur) |
  | anomalies | 40 (35 YOLO, **0 attribuée à un appartement**) |
  | attachments | 2 801 |
  | reports / tickets / interventions | 2 / 3 / 6 |
  | simulator_missions | 72 |
  | **audit_logs** | **1 007 373** |

  Version Alembic : `dd0105`.
- **Fichiers téléversés** : volume `residia_uploads_data`, monté sur `/app/data/uploads` ; 2 801 fichiers, cohérents avec les pièces jointes.
- **Exécuteur** : `rosbags/app_missions/executor.sqlite3`. Il contient 99 missions du 12 au 29 nov. (`planned` 42, `finished` 33, `failed` 21, `plan_failed` 3). Chaque mission a un dossier `app_missions/<uuid>/` avec `plan.json`, `navigation_config.json`, `target_manifest.json`, `checkpoint.json`, `lifecycle.jsonl` et `live.json`.
- **Runs** : `rosbags/full_inspection_YYYYMMDD_HHMMSS_PID/`, contenant :
  - `coverage_plan.json` (plan scellé SHA-256) et `navigation_config.yaml` ;
  - `inspection_frames/*.jpg + *.json` (sidecar avec pose d'exposition) ;
  - `bag/`, `analysis/*.csv`, `analysis/flight_video.mp4` + `video_status.json` ;
  - `run_status.json`, `mission_summary.json`, `resources.jsonl`, `navigation.log`, `anomalies/inspection_report.json`.
- **Métadonnées du monde** : `residence_saada.metadata.json`, avec 16 bâtiments, 64 façades, 56 étages, 224 appartements et un repère par appartement, statut `mapped_and_landmarks_verified`.

### 2.4 Communication

| Liaison | Protocole |
|---|---|
| Navigateur → API | REST JSON ; jeton opaque de session dans `sessionStorage` ; Nginx relaie `/api` |
| API → exécuteur | HTTP local signé : HMAC-SHA256 sur `timestamp\nnonce\nméthode\nchemin\nsha256(corps)`, horodatage ±60 s, nonces mémorisés 300 s contre le rejeu (`appdrone_executor.py:1644-1655`). Le secret est dans `AppDrone/data/simulator_executor.secret`, monté en lecture seule. |
| Exécuteur → simulateur | `run_full_inspection.sh` → `docker exec uas_sim …` |
| Simulateur interne | ROS 2 DDS (FastDDS UDP), MAVLink PX4 ↔ MAVROS, `gz-transport` ↔ `ros_gz_bridge` |
| Retour vers AppDrone | lecture en lecture seule du volume `rosbags`. L'import d'un run est idempotent (référence externe unique) et déclenché par le suivi de statut. |

### 2.5 Flux de bout en bout

1. L'administrateur choisit une portée (résidence, bâtiments ou appartements).
2. `POST /api/saada/missions/plan` → exécuteur `POST /plan` → `make_plan` :
   - `building_inspection_plan` ;
   - vérification prévol des routes (A* 3D, géorepérage, obstacles) ;
   - route de retour ;
   - scellement (`plan_sha256`).
3. `POST /start` met la mission en file. L'exécuteur lance `run_full_inspection.sh` avec `SAADA_CHECKPOINT`.
4. Dans le run :
   - le monde, PX4 et MAVROS démarrent ;
   - le repère est aligné (`align_navigation_frame.py`) ;
   - le plan est translaté dans le repère du run, puis la sortie est sélectionnée (`saada_sorties.choose`) ;
   - le drone vole (`path_follower`) ;
   - chaque point déclenche une capture (`per_waypoint_capture`), le checkpoint est écrit et YOLO s'exécute ;
   - la fin de sortie a lieu au retour au H : batterie, budget, réserve mémoire ou points terminés.
5. L'exécuteur réconcilie : sortie terminée → `queued` (sortie suivante) ou `finished` (checkpoint complet).
6. AppDrone importe le run :
   - une inspection par bâtiment ;
   - des pièces jointes photo, avec un rattachement au secteur présumé recalculé sur la pose réelle ;
   - des anomalies YOLO « à vérifier ».
7. Revue humaine, publication et rapport PDF (parcours Résidia V2).

---

## 3. Technologies utilisées

| Technologie | Version (vérifiée) | Rôle | Raison / avantage | Limites |
|---|---|---|---|---|
| Python | 3.12 (`backend/Dockerfile`) ; 3.10 (uas_sim) ; 3.14 (hôte WSL) | API, simulateur, outils | écosystème ROS/IA | trois interpréteurs différents |
| FastAPI | 0.162.0 | API REST + OpenAPI | validation Pydantic, rapidité | — |
| Uvicorn | 0.54.0 | serveur ASGI | — | — |
| SQLAlchemy | 2.1.6 | ORM | contraintes, verrous | — |
| Alembic | 1.20.1 | migrations | — | mode batch requis pour SQLite |
| psycopg | 3.3.6 | pilote PostgreSQL | — | — |
| PostgreSQL | 17-alpine | base métier | transactions, index partiels | port non exposé (bien) |
| pwdlib[argon2] | 0.3.1 | hachage Argon2id | état de l'art | — |
| ReportLab | 5.1.0 | PDF | — | rapports non signés |
| Pillow | 13.0.0 | validation et réencodage des images | retire les métadonnées | — |
| pypdf | 6.21.4 | contrôle des PDF téléversés | — | — |
| cryptography | 50.0.2 | chiffrement de la file email | — | — |
| pytest / httpx | 9.2.0 / 0.28.1 | tests backend | — | — |
| React / React-DOM | ^19.2.0 | interface | — | — |
| React Router | ^7.9.5 | navigation | — | — |
| three | ^0.187.0 | vue 3D du GLB Saada | — | modèle lourd (~3 Mo) |
| lucide-react | ^0.468.0 | icônes | — | — |
| Vite / TypeScript | ^7.2.0 / ~5.9.3 | build | — | aucun test unitaire frontend |
| Tailwind CSS | ^4.1.0 | style | — | mêlé à `styles.css` minifié manuellement |
| Playwright | ^1.64.1 | tests navigateur | — | Chromium headless très consommateur pendant les vols |
| Nginx | 1.28-alpine | service web statique + proxy | — | — |
| Docker Desktop (WSL2) / Compose | 29.7.2 | conteneurs | — | montages vides après redémarrage (`scripts/ensure_docker_mounts.sh`) |
| ROS 2 Humble | `ros:humble-ros-base`, Ubuntu 22.04.5 | bus robotique | standard | — |
| PX4 Autopilot SITL | v1.15.2 | pilote automatique simulé | — | télémétrie MAVLink sensible à la charge (gels) |
| Gazebo Sim (Harmonic) | 8.15.0 | physique, rendu caméra RGB-D | — | **fuite mémoire ~330 Mo/min (rendu GPU D3D12)** |
| MAVROS | 2.16.0 | pont MAVLink ↔ ROS | — | — |
| ros_gz_bridge | branche humble (compilé) | ponts Gazebo ↔ ROS | — | — |
| OctoMap server | paquet ROS | carte d'occupation | — | **lancé mais vide** en mission Saada |
| RTAB-Map | paquet installé | odométrie visuelle (selon le PDF) | — | **non utilisé** : navigation par vérité terrain Gazebo (`ground_truth_navigation: true`) |
| PyTorch | 2.7.1+cu128 | inférence | GPU RTX 4060 Laptop | — |
| Ultralytics | 8.4.183 (poids produits avec 8.4.126) | YOLO11 | — | — |
| YOLO11s (détection) | `models/yolo/yolo_earthen_v11.pt`, 19 Mo, 29 août 2026 | détection de défauts | — | qualité non évaluée (§ 9) |
| Qwen2.5-VL / CLIP (RAG) | code présent (`detection_node.py:57`) | VLM « zero-shot » | — | **non opérationnel** : pas d'embeddings (`models/embeddings/` ne contient qu'un README), datasets vides |
| ffmpeg / libx264 | conteneur uas_sim | vidéo de vol | — | absent de libx264 sur l'hôte |
| SQLite | standard | état de l'exécuteur ; tests backend | — | — |
| systemd --user | `appdrone-executor.service` (+ `10-keep-flight.conf`, `KillMode=process`) | service de l'exécuteur | — | — |
| Mailpit | v1.21.8 (pile isolée) | capture des e-mails de test | — | aucun SMTP réel testé |

Aucun service externe payant ni API cloud n'est utilisé. Le SMTP de production n'est pas configuré [VÉRIFIÉ `.env` : `ENVIRONMENT=development`, `DEMO_SEED=true`].

---

## 4. Fonctionnalités

Légende :
- **OP** : opérationnelle et prouvée récemment ;
- **DEV** : développée mais non prouvée récemment ;
- **SIM** : n'existe qu'en simulation ;
- **PLAN** : planifiée ;
- **ABAND.** : abandonnée ou non suivie.

### 4.1 Gestion immobilière (Résidia V2)

| Fonction | Fonctionnement / fichiers | État | Tests | Problèmes connus |
|---|---|---|---|---|
| Authentification, sessions, verrouillage | `auth.py`, `security.py` ; Argon2id ; session 12 h ; limitation de connexions | OP | `session-security` 11/11 (29 nov.) ; `test_workflows` | limite 10 connexions/15 min : les suites doivent être espacées |
| Invitations, activation, réinitialisation | jetons hachés à usage unique (48 h / 1 h) | OP | `application.spec`, tests backend | SMTP réel non testé |
| Rôles et autorisations | `access.py` ; contrôle par requête | OP | `access_matrix.py` (72 lignes, 6 faux positifs vérifiés) ; `role-inspections-probe` | — |
| Utilisateurs (techniciens, clients) | création, modification, désactivation et réactivation | OP | `accounts-apartments` 3/3 (après correction de pagination du test) | — |
| Patrimoine (résidences, bâtiments, appartements, zones communes) | CRUD, références stables, codes courts | OP | `application`, `api_nomenclature_probe` 17/17, `test_nomenclature` 8/8 | — |
| Achats et transferts | propriétaire courant unique (index partiel) | DEV | `test_workflows` | non rejoué en navigateur le 29 nov. |
| Client multi-appartements | `client_apartments` et `purchases` | OP | `accounts-apartments` | 0 association en production (données de démo) |
| Inspections manuelles (technicien → validation → publication) | `workflows.py` | OP | `test_business_v2` 19, `application.spec` | — |
| Anomalies manuelles, parties communes | séparation lieu / appartements / destinataires | OP | `business-v2` | — |
| Signalements (assistant 4 étapes) | `TicketWizard.tsx` | OP | `application.spec` | — |
| Interventions, rendez-vous, attente, reprise | `workflows.py`, `business.py` | OP | `business-v2.spec` | — |
| Rapports PDF versionnés | `report_versions.py`, `reports.py` | OP | `application.spec` (téléchargement PDF client) | non signés ; pas d'envoi de rapport par e-mail |
| Notifications, journal d'activité | `services.py` | OP | `forms-notifications` | **1 007 373 lignes d'audit** (§ 8) |
| File e-mail chiffrée et reprise | `mail_queue.py` | DEV | test backend (SMTP simulé) | aucun fournisseur réel testé |
| Sauvegarde et restauration | `scripts/backup_restore.py` | DEV [DOC `verification_v2.md`] | non rejoué depuis début novembre | — |
| Tableau de bord (vue d'ensemble 7 indicateurs) | `Dashboard.tsx`, `/api/dashboard` | OP | `ux-tour`, `test_dashboard_portfolio` | — |

### 4.2 Drone / simulation Saada

| Fonction | Fonctionnement / fichiers | État | Preuves | Problèmes connus |
|---|---|---|---|---|
| Import de l'inventaire Saada | `simulator.py:/saada/import` | OP | 224 appartements, 16 bâtiments importés | — |
| Arbre Saada et vue 3D | `SaadaModelViewer.tsx`, étiquettes, zoom/rotation | OP | `ux-tour` (test 3D) | marqueur drone petit au zoom initial |
| Plan résidence (1 628 vues) | `city_coverage.building_inspection_plan`, `exterior_coverage.floor_grid` | OP / SIM | test navigateur : 1 628 vues = clés de la campagne `c880868e` | — |
| Plan bâtiment | même chaîne | OP / SIM | B03 : 84 vues, empreinte stable `09dede42…` | — |
| Plan appartement (secteur présumé) | `apartment_surfaces.py`, `city_coverage.apartment_views` | OP / SIM, **attribution non prouvable** | C5 4 pts, C6 4 pts, C5+C6 8 pts, C1 3 pts | la source n'a ni cloisons ni lien fenêtre → logement |
| Prévol (routes A*, retour, géorepérage) | `preflight_city_coverage.py`, `safety/*` | OP / SIM | 6 vols du 29 nov. | — |
| Vol autonome PX4 OFFBOARD | `path_follower.py` | OP / SIM | 6 vols du 29 nov. ; atterrissages au H de 0,005 à 0,066 m | navigation par **vérité terrain Gazebo**, pas par vision |
| Capture photo + sidecar + checkpoint | `per_waypoint_capture_node`, `campaign_checkpoint.py`, `capture_evidence.py` | OP / SIM | campagne 1 628/1 628 ; vols du 29 nov. | — |
| Campagne multi-sorties, recharge, reprise | `saada_sorties.py`, `appdrone_executor.reconcile` | OP / SIM | B12 : 54 + 58 = 112/112, 2 sorties automatiques | — |
| Arrêt coopératif (retour au H) | `/stop`, `stop.request` | OP / SIM [DOC 28 nov.] | vol D5 : 0,027 m | non rejoué le 29 nov. |
| Récupération après atterrissage hors H | `/recovery/outside-h/*`, confirmation explicite | OP / SIM | B10 repris depuis le navigateur le 29 nov. | — |
| Garde mémoire (réserve RAM) | `safety/battery_reserve.py`, `path_follower.py` | OP / SIM | B12 : retour à 3 386 Mo < 3 500 | mesure de protection ; la fuite reste |
| Réserve batterie 15 % + réserve de retour | `return_trigger_percent` | OP / SIM [DOC campagne 27–28 nov.] | retours à 22–27 % | batterie simulée (PX4 `SIM_BAT_DRAIN=1200 s`) |
| YOLO en vol | `detection_node.py` (YOLO11s, CUDA) | DEV / SIM | détections importées (35) | **qualité non mesurée** ; positions souvent hors façade |
| Revisites de candidats | `managed_inspection.py`, `revisit_waypoint_generator.py` | OP / SIM | filtre façade et secteur ajouté le 29 nov. | — |
| Import des runs dans AppDrone | `simulator.import_run` | OP | 159 inspections, 2 801 pièces jointes | — |
| Rattachement photo → secteur présumé (pose réelle) | `saada_surfaces.py`, `_photo_attribution` | OP / SIM | vols C5, C6, C1 | limité par le point « attribution non prouvable » ci-dessus |
| Attribution anomalie → client | volontairement **désactivée** sur les secteurs présumés | « bloqué par les données » | test backend | — |
| Complétude d'une inspection d'appartement | conclusion, statut `in_progress` si incomplet | OP | C1 → `in_progress`, 56 % de hauteur | — |
| Vidéo de vol | `flight_video_recorder.py`, `video_status_check.py`, route `/video`, `RunVideo` | OP / SIM | `saada-video` 3/3 ; C5 362,75 s lisible | — |
| Exécuteur indisponible | état affiché, actions désactivées | OP | `executor-offline` (service réellement arrêté) | — |
| Navigation visuelle RTAB-Map / OctoMap (selon le PDF) | paquets présents | **non utilisée** (ABAND. de fait) | `ground_truth_navigation: true` ; OctoMap vide | contradiction avec la description |
| Inférence hors ligne sur rosbag + RViz2 (selon le PDF) | — | remplacée par l'inférence en ligne | — | — |
| VLM Qwen2.5-VL / RAG CLIP | code dans `detection_node.py` | **non opérationnel** | pas d'embeddings ni de jeux de données | — |
| Tableau « Table 4 / Figure 6 » (6 conditions) | `run_6condition_sweep.py` | **non valide** | métriques **codées en dur** (lignes 54-64) | ne doit pas être présenté comme un résultat |
| Drone physique, Jetson, TensorRT, U-Net, HBIM | — | PLAN (phases 2–3 du PDF) | — | — |
| Carte géographique, maintenance préventive, incidents regroupés | `docs/evolutions_futures.md` | PLAN | — | — |

---

## 5. Historique et phases de développement

Les dates proviennent des documents datés, des horodatages de fichiers, des journaux et des sessions de travail.

| Phase | Période | Objectif | Travaux et décisions | Problèmes et solutions | Validé | Non résolu |
|---|---|---|---|---|---|---|
| P0 — Concept | avr.–mai 2025 [DOC PDF] | Prototype de compétition, 4 ingénieurs | Architecture ROS 2 / PX4 / RTAB-Map / YOLOv11n-seg | — | — | Phases 2–3 jamais lancées |
| P1 — Expériences IA | août 2026 | Comparer VLM et YOLO | `results/session_20260824` (vidéos, PLY, trajectoire) ; poids YOLO11s entraînés le 29 août (50 époques, `unified_defects.yaml`) | **métriques Table 4 non mesurées** (constantes codées) | vidéos et PLY existent | évaluation réelle absente |
| P2 — Prototype simulateur `droneit` → dépôt unifié | 19–25 oct. 2026 | Vol, caméra, rosbag, revisite | Migration `droneit` (`docs/migration.md`) ; RTX 4060 ; 21 oct. : correction du crash `ObjectHypothesisWithPose.score` [DOC] | Hypothèses `TEST_*` synthétiques, non YOLO | vol + atterrissage + vidéo (21 oct.) | vraie détection non validée |
| P3 — Résidia V1 | ≤ 1er nov. 2026 | Gestion immobilière, inspections manuelles | API, React, PDF, 17 scénarios API, 4 parcours Chrome [DOC] | — | `verification.md` | — |
| P4 — Résidia V2 | 2–5 nov. 2026 | Règles métier corrigées | Diagnostic 2 nov. ; validation séparée de la publication ; reprises ; rendez-vous ; rapports versionnés ; file email ; sauvegarde. Premier commit AppDrone le 5 nov. | suppression de la résolution automatique | 19 scénarios V2 [DOC `verification_v2.md`] | SMTP réel |
| P5 — Monde Saada | 5–11 nov. 2026 | Résidence de 16 bâtiments, mission courte | GLB Blender, métadonnées Résidia, collisions statiques, alignement de repère ; 5 nov. : premier run court réussi ; 7–8 nov. : récupération de checkpoint, dérive de repère ; 9 nov. : copie de réparation `adi_nav_repair_worktree` (perte de poses du relais) | trous de pose → pont direct `/gazebo/dynamic_pose` | mission courte | — |
| P6 — Intégration AppDrone ↔ simulateur | 12–18 nov. 2026 | Piloter depuis le navigateur | Dépôt simulateur importé le 12 nov. ; exécuteur HMAC ; migrations `aa9012`, `bb0103`, `cc0104` ; vue 3D (13–14 nov.) ; tests navigateur (16 nov.) ; barrières de vol et GPS (17 nov.) ; récupération SITL B13 (18 nov.) | frame sync, QoS, horloge | vols courts pilotés depuis l'interface | — |
| P7 — Campagne résidence complète | 19–28 nov. 2026 | 1 628 vues avec preuves | Sorties successives (368 pts le 22 nov., 516 le 26, 812 le 27, 1 628 le 28) ; corrections : budget de retour A*, élagage des voxels, plancher de géorepérage, horloge `gz_bridge` (120 s), réserve mémoire, vivacité de l'exécuteur, `KillMode=process` | 5 atterrissages hors H pendant la campagne (25 à 96 m) ; 44 preuves faussement rejetées (double rotation optique) | **1 628/1 628** (checkpoint `a8eb8d6d…`) ; DataSum | — |
| P8 — Audit UX et nomenclature | 28 nov. 2026 | Qualité de l'application, codes courts | Migration `dd0105` (Bâtiment A… / A1…) ; tableau de bord ; vue 3D ; correction du gonflement de l'audit (≈330 000 lignes/jour) ; concurrence des codes (verrou `FOR UPDATE`) ; enquête mémoire Gazebo (GPU 346 Mo/min contre 0 en llvmpipe) | rendu logiciel refusé par une barrière de sécurité | 63 tests backend, suites navigateur | **fuite Gazebo non corrigée** |
| P9 — Inspection ciblée d'appartement | 29 nov. 2026 (matin) | Ne plus inspecter tout l'étage | `apartment_surfaces.py` ; vues par cellule ; translation des surfaces vers le repère du run (bug trouvé en vol et corrigé) | — | vols C2+C6 (H 0,085 et 0,005 m) | cellules non prouvées |
| P10 — Audit des dernières simulations | 29 nov. 2026 (après-midi) | Photos hors cible, bâtiment non terminé, vidéo | Filtre des revisites ; « secteur présumé » ; garde RAM 3,5 Go ; reclassement « repli posé sur le H » ; enregistreur vidéo ; correction de `battery_end` ; monitoring E/S | bug vidéo `write_status(path=)` corrigé ; 3 tests e2e dépendants de la pagination corrigés | 6 vols (§ 10) ; B12 112/112 en 2 sorties | fuite Gazebo ; limites des logements |
| Incident | 29 nov. 13:55 | — | Suppression récursive (compte `amine`) de la plupart des `rosbags/full_inspection_*` | non restaurable | — | 95/97 runs de la campagne perdus (photos conservées dans DataSum et AppDrone) |
| Incident | 29 nov. ~18:00 | — | Arrêt de la machine ; conteneurs tués (137) ; redémarrage à 21:56 | relance manuelle | données intactes | — |

**Changements de stratégie :**
1. **Façade isolée → résidence entière.** Le monde « mudbrick » est remplacé par la ville miniature marocaine, puis par la Résidence Saada.
2. **Localisation.** La navigation par RTAB-Map est abandonnée de fait au profit de la vérité terrain Gazebo (`ground_truth_navigation`). PX4 vole avec un GPS simulé.
3. **Inférence.** L'inférence hors ligne sur rosbag est remplacée par l'inférence en ligne à chaque capture, avec revisites.
4. **Raw camera.** Le flux brut est retiré du bag pour réduire la charge ; c'est ce qui a supprimé la vidéo jusqu'au 29 nov.
5. **Attribution.** Elle est passée de « candidats de l'étage » à « cellules de façade », puis à « secteur présumé » non attributif.

---

## 6. Ce qui a été réalisé (preuves)

| Élément | Preuve |
|---|---|
| Application Résidia V2 complète | code `backend/app/*`, `frontend/src/*` ; tests § 10 |
| 6 migrations Alembic, tête `dd0105` | `backend/alembic/versions/` ; `alembic_version = dd0105` |
| Nomenclature courte | `nomenclature.py`, `docs/validation/audit_ux_20261128/correspondance_nomenclature.csv` |
| Exécuteur sécurisé + reprise + récupération | `scripts/appdrone_executor.py` ; `tests/analysis/test_executor_*` (27 OK) |
| Campagne Saada 1 628/1 628 | `rosbags/app_missions/c880868e-…/checkpoint.json` (sha `a8eb8d6d80248558`) ; `docs/validation/AUDIT_GLOBAL_20261128.md` |
| DataSum | `/home/amine/Project/DataSum` (1 628 JPEG, `index.csv`) |
| Inspection ciblée (secteurs, couverture 100 % × 100 % aux étages) | `docs/validation/INSPECTION_CIBLEE_APPARTEMENT.md`, `dernieres_simulations_20261129/` |
| Vidéo de vol dans AppDrone | `video-bfd6a46c.png` ; `saada-video.spec.ts` |
| Garde mémoire + sorties automatiques | `reprise_0b11b898.jsonl` (0 → 54 → 112) |
| Bugs corrigés (sélection) | `docs/validation/AUDIT_DERNIERES_SIMULATIONS.md`, `AUDIT_UX_FONCTIONNEL_SIMULATION.md`, `RAPPORT_GLOBAL_PROJET.md` |

Bugs corrigés, avec leur source :
- écran blanc client (React #130) ;
- galerie `ERR_INSUFFICIENT_RESOURCES` ;
- double rotation optique (44 preuves) ;
- horloge `gz_bridge` ;
- dérive du plancher de géorepérage ;
- audit gonflé ;
- 409 sur créations concurrentes ;
- surfaces non translatées ;
- revisites hors façade ;
- `write_status` ;
- `battery_end`.

---

## 7. État actuel du projet

| Module / fonctionnalité | Objectif | État actuel | Validation | Problèmes | Travail restant | Priorité |
|---|---|---|---|---|---|---|
| Versionnement du code simulateur | conserver le travail | **Partiellement réalisé** | `git status` : 62 fichiers modifiés (+3 800 l.), 41 non suivis dont `appdrone_executor.py`, `apartment_surfaces.py` | **risque de perte** | commit et push | **Critique** |
| Versionnement AppDrone | idem | Partiellement réalisé | 32 fichiers modifiés et des non suivis depuis `test_v1` | — | commit | Élevée |
| Gestion immobilière V2 | métier | Terminé et validé | tests § 10 | SMTP réel, sauvegarde non rejouée | essais production | Moyenne |
| Authentification et droits | sécurité | Terminé et validé | matrice d'accès, sessions | — | revue de sécurité externe | Moyenne |
| Plan résidence / bâtiment | couverture | Terminé et validé (simulation) | 1 628 vues ; B03 84 vues | — | — | — |
| Plan appartement | portée logement | Implémenté ; attribution **bloquée** | vols C5, C6, C1 | données de partition absentes | obtenir un plan d'étage | Moyenne |
| Vol autonome / atterrissage H | sécurité | Terminé et validé (simulation) | 6 vols au H | dépend de la vérité terrain | navigation réelle (phase drone) | Faible maintenant |
| Campagne multi-sorties | complétude | Terminé et validé | B12 2 sorties ; campagne de 97 runs | — | — | — |
| Fuite mémoire Gazebo | stabilité | **Bloqué** (décision) | mesure 330 Mo/min | gels télémétrie | rendu logiciel ou pilote | **Élevée** |
| Gels PX4 sous pression E/S | stabilité | Partiellement réalisé | instrumentation ajoutée | origine non identifiée (run 151623) | observer la prochaine occurrence | Élevée |
| YOLO (qualité) | détection | **Non vérifiable** | aucune métrique mesurée | métriques codées en dur, jeux de données vides | jeu d'évaluation annoté | Élevée (si l'IA est un livrable) |
| Localisation des détections | attribution | Partiellement réalisé | positions souvent hors façade | — | corriger la projection profondeur | Moyenne |
| VLM / RAG | alternative IA | Abandonné (de fait) | — | absence d'actifs | décider abandon ou reprise | Faible |
| Vidéo | preuve visuelle | Terminé et validé | 4 vols + navigateur | — | — | — |
| Rapports clients issus des vols | livrable client | Implémenté mais non validé de bout en bout | 2 rapports en production, aucun issu d'un vol publié | attribution client bloquée | parcours vol → rapport → client | Moyenne |
| Mise en production | exploitation | **Non commencé** | `.env` en développement | SMTP, TLS, seed | voir § 11 | Moyenne |
| Documentation | transmission | Partiellement réalisé | nombreux documents | `fonctionnalites_application.md` obsolète | mise à jour | Faible |
| Drone physique (phase 2 du PDF) | réel | Non commencé | — | — | — | — |

**Avancement global.** Un pourcentage unique serait trompeur ; voici la méthode retenue.
- **Gestion immobilière** : environ 15 fonctions, toutes OP ou DEV, aucune bloquée → quasi terminée en développement.
- **Chaîne drone simulée** : 20 fonctions listées en § 4.2, dont :
  - 14 OP en simulation (dont la garde mémoire, qui ne fait que contenir la fuite) ;
  - 1 DEV (YOLO en vol, qualité non évaluée) ;
  - 1 bloquée par les données (attribution) ;
  - 1 partielle (localisation des détections) ;
  - 4 abandonnées, non valides ou non opérationnelles (RTAB-Map/OctoMap, Table 4, VLM, inférence hors ligne).
- **Objectifs du PDF** (navigation visuelle, YOLO-seg évalué, jeu de données, drone réel) : environ 1 sur 4 atteint au sens strict, à savoir la simulation réaliste et le vol autonome.

---

## 8. Audit technique et qualité du code

### 8.1 Constats classés

| Gravité | Constat | Preuve | Risque |
|---|---|---|---|
| **Critique** | Le simulateur n'a qu'un commit (12 nov.) ; ses fichiers centraux ne sont **pas suivis** (`scripts/appdrone_executor.py`, `apartment_surfaces.py`, `campaign_checkpoint.py`, `sortie_budget.py`, `safety/battery_reserve.py`, `tests/analysis/`…) | `git status` | perte totale du travail de novembre en cas d'incident disque ou de suppression |
| **Critique** | Suppression récursive non attribuée à une procédure : la plupart des runs ont été effacés le 29 nov. à 13:55 | horodatages, `NETTOYAGE…` | données de preuve perdues ; 1 test en échec (`test_saada_px4_profile`) |
| **Élevé** | Fuite mémoire de Gazebo, ~330 Mo/min sur le chemin GPU, cause dans le rendu D3D12/WSL | `resources.jsonl` des runs 142835, 144032, 150450, 151623, 154313 | gels de télémétrie, atterrissages hors H ; contenue seulement |
| **Élevé** | Les métriques IA publiées (Table 4) sont **des constantes** | `scripts/run_6condition_sweep.py:54-64` | fausse affirmation scientifique si elles sont présentées |
| **Élevé** | Navigation par vérité terrain (`ground_truth_navigation: true`) | `config/environments/residence_saada.yaml:29` | résultats de vol non transposables à un drone réel |
| **Élevé** | `audit_logs` : 1 007 373 lignes (gonflement d'avant le 28 nov.) | SQL | taille de base, sauvegardes, performances du journal |
| Moyen | L'exécuteur écoute sur `0.0.0.0:8765` (HMAC + nonce + ±60 s) | `ss -ltnp`, `appdrone_executor.py:2041` | exposition réseau inutile ; `127.0.0.1` suffirait si Docker y accède via `host.docker.internal` [HYP à vérifier] |
| Moyen | Configuration de développement en service (`ENVIRONMENT=development`, `DEMO_SEED=true`, mot de passe de démo documenté dans le README) | `.env` | inadapté à des données réelles |
| Moyen | Logique d'attribution dupliquée (`apartment_surfaces.py` ↔ `saada_surfaces.py`) | code | divergence future |
| Moyen | Documentation contradictoire (voir § 16) | — | décisions sur une base fausse |
| Moyen | 19 tests du paquet ROS en échec (préexistants) | pytest | régressions masquées |
| Moyen | Après un redémarrage, montages Docker vides → exécuteur « hors ligne » | `scripts/ensure_docker_mounts.sh` | procédure manuelle |
| Moyen | Données de test accumulées dans la base isolée (pagination) | tests du 29 nov. | tests fragiles |
| Faible | Fichiers parasites : `frontend/vite.probe.config.ts`, `*.Zone.Identifier`, `final_experiment_guide.aux/log` | `ls` | encombrement |
| Faible | Aucun test unitaire frontend (uniquement Playwright) | `package.json` | régressions UI détectées tard |
| Faible | Le statut `failed` de la mission B10 `42701050` ne reflète pas sa couverture complète | exécuteur | lecture trompeuse de l'historique |

### 8.2 Analyse par axe

- **Qualité et maintenabilité.**
  - Le backend est lisible et découpé par domaine.
  - `simulator.py` (932 l.) et `appdrone_executor.py` (~2 000 l.) sont longs et à forte densité, avec de longues lignes d'une seule instruction.
  - Le frontend a de gros composants (`DetailPage`, `EntityForm`, `BusinessPanels` : > 1 000 l.) et du JSX très compacté dans `InspectionsPage.tsx`, difficile à relire.
- **Cohérence de l'architecture.**
  - La séparation API ↔ exécuteur ↔ simulateur est saine : aucune commande n'est transmise depuis le navigateur, les appels sont signés et le plan est scellé.
  - En revanche, l'état est réparti entre PostgreSQL, SQLite (exécuteur) et des fichiers JSON (checkpoints), ce qui oblige à les réconcilier.
- **Performances.**
  - L'API est adaptée au volume actuel.
  - La galerie est paginée et chargée à la visibilité.
  - Le simulateur fonctionne en temps réel (×1,0), mais ses ressources sont saturées par la fuite.
- **Fiabilité.** Les barrières de sécurité de vol sont nombreuses et testées. Les gels proviennent de l'environnement WSL/GPU.
- **Sécurité.**
  - Points solides : Argon2id, jetons opaques, contrôle d'accès serveur, fichiers privés, images réencodées, PDF filtrés, CORS limité au front, ports liés à `127.0.0.1`.
  - Points faibles : jeton en `sessionStorage` (exposé en cas de XSS) ; exécuteur exposé sur `0.0.0.0`.
- **Gestion des erreurs.** Elle est bonne côté simulateur : statuts explicites et causes affichées. L'interface présente les causes à l'utilisateur.
- **Couverture des tests.** Voir § 10. Elle est bonne sur le métier et la sécurité de vol, faible sur l'IA, nulle en tests unitaires frontend.
- **Mise à l'échelle.**
  - L'exécuteur est volontairement mono-mission, sans vols concurrents.
  - Une seule machine porte la simulation (RTX 4060, 16 Go RAM).
  - La campagne de 1 628 vues a demandé une dizaine de sorties et des corrections répétées.
- **Préparation à la production.** Non prête : configuration de développement, SMTP absent, pas de TLS, journaux d'audit gonflés, code simulateur non versionné.

---

## 9. Algorithmes, IA et traitement des données

### 9.1 Planification de couverture [VÉRIFIÉ, code]

- **Résidence et bâtiment** (`exterior_coverage.floor_grid`) :
  - pour chaque étage (hauteur moyenne des repères), un rang de vues ;
  - nombre de vues par façade : `ceil(largeur / (0,7 × empreinte))` ;
  - empreinte = `2 × d_min × tan(HFOV/2)`, avec `d_min` = 2,0 m et HFOV = 75° ;
  - altitude = `max(plancher + 0,05, h_étage − 0,50078)` ;
  - distance de vue choisie la plus proche de 4,0 m dans [2,0 ; 6,0], validée par `validate_waypoint` (obstacles + géorepérage).
- **Appartement** (`city_coverage.apartment_views`) :
  - vues normales qui pavent le secteur présumé jusqu'à ses bords ;
  - préférence pour la plus petite distance qui couvre toute la bande d'étage.
- **Secteur présumé** (`apartment_surfaces.building_surfaces`) :
  - partage du mur au repère le plus proche ;
  - bandes exclues : ±0,25 m aux murs mitoyens, ±0,15 m aux nez de dalle ;
  - parties communes : acrotère, et élément de rez-de-chaussée large ≤ 3 m (entrée probable) ;
  - contrôle « grille régulière » : repère à moins de 0,25 m du centroïde de sa zone. Ce contrôle **ne prouve pas** les limites des logements.
- **Empreinte photo** : intersection des 4 rayons d'angle du capteur (pose optique réelle) avec le plan du mur.
  - Classification par part de l'image : `exclusive` (≥ 99,9 % dans le secteur), `primary` (≥ 70 %), sinon `to_confirm` ou `common`.
- **Routes** : A* 3D sur grille de voxels avec marges (`obstacle_clearance` 2,0 m, `tracking_margin` 0,4 m), budget de nœuds borné (200 000 pour le retour), élagage des voxels dynamiques contenus dans les volumes statiques.
- **Sorties** :
  - plafond `sortie_flight_budget_s` de 2 200 s, estimé environ 1,9 fois trop haut par rapport au temps armé ;
  - fin de sortie sur la batterie : déclenchement à `max(15 %, réserve de retour)` ;
  - fin de sortie sur le budget de temps ;
  - fin de sortie sur la réserve mémoire : `MemAvailable < 3 500 Mo`, ou `MemAvailable + swap < 2 500 Mo`.

### 9.2 Détection IA [VÉRIFIÉ]

- **Modèle** : `models/yolo/yolo_earthen_v11.pt`.
  - Tâche **detect** (pas segmentation) ; base `yolo11s.pt`, 50 époques, imgsz 640.
  - Données d'entraînement : `/home/uas/inspection/data/unified_yolo/unified_defects.yaml`, **absent** du dépôt.
  - Produit le 29 août 2026 avec Ultralytics 8.4.126.
- **Classes** : `crack`, `leakage`, `abscission`, `corrosion`, `bulge`. Elles diffèrent de `data/earthen_defects.yaml` (`structural_crack`, `surface_erosion`, `moisture_stain`) et du PDF (fissures, décollements, érosion).
- **Entrée** : image RGB 1280×720 à la capture. Inférence sur GPU CUDA (RTX 4060 Laptop), `yolo_image_size` 640.
- **Bande d'ambiguïté** des revisites : [0,50 ; 1,00]. **Seuil** de confiance : paramètre `confidence_threshold` du paquet (valeur non relevée dans cet audit).
- **Localisation** : centre de la boîte englobante → profondeur → point 3D → repère odom ; normale de surface.
  - **Observé** : sur les anomalies 95–99, la position est à environ 0,6 m de la caméra, à environ 4,5 m du mur.
  - **Observé** : dans le run 150450, la position du candidat était à 2,7 m de hauteur, environ 2 m devant le mur.
- **Métriques réellement mesurées** : **aucune**.
  - Le tableau `results/table4_summary.json` provient de constantes.
  - Les dossiers `data/SDNET2018`, `MBDD2025` et `evaluation_set` sont vides.
  - Le dossier de vérité terrain Blender (150 anomalies simulées, `anomaly_sources`) existe dans les métadonnées et pourrait servir d'évaluation [REC].
- **Résultats observés en vol** : 35 anomalies YOLO importées, toutes « à vérifier », aucune confirmée par un humain, **0** attribuée à un appartement (volontaire).
- **Biais et limites** :
  - domaine synthétique (rendu Gazebo) ;
  - classes issues d'un jeu générique (béton) ;
  - aucune évaluation sur le monde Saada.

### 9.3 Traitements de données

- **Preuve de photo** (`capture_evidence.verify_run`) :
  - empreintes SHA-256 de l'image et du sidecar ;
  - pose d'exposition à moins de 0,3 m de la pose prévue ;
  - décodage JPEG complet ;
  - correspondance des clés de couverture et du plan scellé.
- **Checkpoint** : clés `[bâtiment, façade, étage, sample]`, observations et rejets (historique conservé).
- **DataSum** : une photo par clé (`scripts/analysis/build_datasum.py`).
- **Vidéo** : 640×360, cadence caméra (4 Hz), H.264 ultrafast, MP4 fragmenté puis `faststart`, contrôle ffprobe.

---

## 10. Tests et validation

### 10.1 Résultats exécutés le 29 nov. 2026 (soir) [VÉRIFIÉ]

| Suite | Commande / lieu | Résultat |
|---|---|---|
| Backend AppDrone | pytest dans un conteneur jetable (image `residia-api`) | **66/66** |
| Simulateur `tests/navigation` | pytest dans `uas_sim` (ROS sourcé) | **311 passés, 2 ignorés** |
| Simulateur `tests/analysis` | idem | **39/39** |
| Simulateur `tests/simulation` | idem | **32/33** — échec `test_saada_px4_profile::test_archived_firmware…` : le run d'archive `full_inspection_20261127_115752_40751` a été supprimé le 29 nov. à 13:55 |
| Simulateur `tests` en une seule commande | idem | **erreur de collecte** (`ImportMismatchError` : modules de test homonymes) ; lancer dossier par dossier |
| Paquet ROS `uas_earthen_inspection/test` | idem | **50 passés, 19 échecs préexistants** (22 sans les modifications du 29 nov.) |
| Exécuteur (unittest) | hôte | **27/27** |
| Navigateur, pile isolée 8081 | Playwright, lots espacés | `application` + `business-v2` 7/7 ; `accounts-apartments` + `forms-notifications` 4/4 (après correction) ; `session-security` + `ux-tour` 11/11 ; sondes de rôles, crash, titres et anomalies 6/6 ; `saada-apartment-scope` 3/3 ; `executor-offline` 1/1 ; `saada-video` 3/3 |
| Sondes API | Python | nomenclature 17/17 ; matrice d'accès (6 faux positifs vérifiés) |
| Typescript | `tsc --noEmit` | OK |

### 10.2 Vols de validation (SPEED = 1)

| Date | Mission | Points | Atterrissage H |
|---|---|---:|---|
| 29 nov. | C2+C6 ×2, C5, C6, C1 | 7, 7, 4, 4, 3 | 0,085 / 0,005 / 0,045 / 0,055 / 0,066 m |
| 29 nov. | B10 reprise | 89 (112/112) | 0,033 m |
| 29 nov. | B12, 2 sorties | 54 + 58 | 0,025 / 0,030 m |
| 27–28 nov. | campagne résidence [DOC] | 1 628 | 0,020–0,064 m ; 3 sorties hors H (25–69 m) |

### 10.3 Tests manquants

- évaluation YOLO (précision, rappel, mAP) sur une vérité terrain ;
- tests unitaires frontend ;
- test de charge de l'API ;
- test SMTP réel ;
- test de restauration de sauvegarde (récent) ;
- test de sécurité externe (pentest, analyse des dépendances) ;
- arrêt coopératif rejoué après les changements du 29 nov. ;
- double clic au lancement (rejoué) ;
- sortie « repli de sécurité posé au H » rejouée en vol ;
- endurance sur campagne complète avec la nouvelle garde mémoire.

### 10.4 Conditions de validation définitive

| Composant | Condition |
|---|---|
| Vol | campagne résidence complète sans atterrissage hors H |
| IA | métriques mesurées sur un jeu annoté indépendant |
| Attribution | données de partition des logements, puis test client de bout en bout |
| Production | déploiement avec configuration de production, sauvegarde et restauration testées |

---

## 11. Ce qui reste à réaliser

| # | Tâche | Objectif | Priorité | Dépendances | Complexité | Fichiers | Critère de validation |
|---|---|---|---|---|---|---|---|
| 1 | Versionner le simulateur (commit et push des fichiers modifiés et non suivis) | ne plus risquer de perte | **Critique** | accord de l'utilisateur | faible | dépôt simulateur | `git status` propre, push vérifié |
| 2 | Versionner AppDrone | idem | Élevée | — | faible | dépôt AppDrone | idem |
| 3 | Politique de rétention et de sauvegarde de `rosbags/` (non destructive) | éviter une nouvelle suppression | Élevée | 1 | moyenne | scripts, doc | sauvegarde testée et restaurée |
| 4 | Décision et correction de la fuite Gazebo (rendu logiciel avec réévaluation de la barrière, ou pilote WSL/Mesa) | stabilité des sorties longues | Élevée | décision | élevée | `run_full_inspection.sh`, `check_gazebo_renderer.py` | 30 min de vol sans croissance > 50 Mo/min |
| 5 | Identifier l'origine des blocages E/S | gels PX4 | Élevée | 4 | moyenne | `monitor_resources.py` (instrumentation prête) | cause attribuée à la prochaine occurrence |
| 6 | Purger ou archiver `audit_logs` (avec sauvegarde) | taille de la base | Élevée | sauvegarde | faible | SQL, procédure | base réduite, aucune perte d'audit utile |
| 7 | Évaluation réelle de YOLO (vérité terrain Blender des 150 anomalies, ou jeu annoté) | mesurer la qualité | Élevée si l'IA est livrée | — | élevée | `scripts/analysis`, données | P/R/mAP publiés avec méthode |
| 8 | Retirer ou étiqueter la Table 4 codée en dur | intégrité scientifique | Élevée | — | faible | `run_6condition_sweep.py`, `results/` | aucun chiffre non mesuré présenté |
| 9 | Projection 3D des détections (positions hors façade) | localisation fiable | Moyenne | 7 | moyenne | `managed_inspection.py`, `revisit_waypoint_generator.py` | > 90 % des candidats à moins de 0,5 m du mur |
| 10 | Données de partition des logements (plan d'étage ou table ouverture → logement) | attribution fiable | Moyenne | source Résidia | moyenne | métadonnées, `apartment_surfaces.py` | test : défaut → bon client |
| 11 | Exécuteur sur `127.0.0.1` (si compatible avec `host.docker.internal`) | réduire l'exposition | Moyenne | test | faible | `appdrone_executor.py`, unité systemd | AppDrone toujours en ligne |
| 12 | Configuration de production (SECRET_KEY, `DEMO_SEED=false`, SMTP, TLS, base vide) | mise en production | Moyenne | 2 | moyenne | `.env`, proxy | démarrage refusé sinon (déjà codé) |
| 13 | Rejouer : arrêt coopératif, double clic, sortie avec repli au H | non-régression | Moyenne | — | faible | specs existantes | vols OK |
| 14 | Corriger les 19 tests ROS et l'erreur de collecte | fiabilité des tests | Moyenne | — | moyenne | `src/.../test`, `tests/` | suites vertes |
| 15 | Factoriser `apartment_surfaces` / `saada_surfaces` (paquet partagé ou test croisé) | éviter la divergence | Faible | — | faible | — | un test commun |
| 16 | Mettre à jour la documentation (`fonctionnalites_application.md`, README du simulateur) | cohérence | Faible | — | faible | docs | aucune contradiction |
| 17 | Automatiser la reprise après redémarrage (`ensure_docker_mounts.sh` au démarrage) | exploitation | Faible | — | faible | systemd | exécuteur en ligne après redémarrage |
| 18 | Tests unitaires frontend | qualité | Faible | — | moyenne | `frontend` | — |
| 19 | Parcours vol → anomalie confirmée → rapport publié → client | valeur métier | Moyenne | 7, 10 | moyenne | — | test navigateur de bout en bout |
| 20 | Navigation sans vérité terrain (EKF/VIO) | réalisme | Faible (phase 2) | — | élevée | navigation | vols stables sans vérité terrain |

---

## 12. Feuille de route

| Phase | Objectifs | Tâches (ordre) | Prérequis | Livrables | Acceptation | Risques | Effort [HYP] |
|---|---|---|---|---|---|---|---|
| **A — Sécuriser l'existant** (immédiat) | ne rien perdre | 1, 2, 3, 6 (avec sauvegarde) | accord utilisateur | dépôts propres et poussés, sauvegarde testée | restauration testée | erreur de manipulation | 0,5–1 j |
| **B — Stabilité de la simulation** | sorties longues sans gel | 4, 5, 13 | A | rapport mémoire et E/S, vols d'endurance | 1 campagne bâtiment × 3 sans gel | décision de rendu ; pilotes | 2–5 j |
| **C — Intégrité IA** | résultats IA honnêtes et mesurés | 8, 7, 9 | A | rapport d'évaluation | métriques reproductibles | données insuffisantes | 3–10 j |
| **D — Valeur métier de bout en bout** | défaut → client | 10, 19 | C, données Résidia | parcours validé | test navigateur | données de partition indisponibles | 3–5 j |
| **E — Production** | déploiement | 11, 12, 17, 14, 16 | A | instance de préproduction | checklist sécurité | TLS, SMTP | 3–5 j |
| **F — Réel (PDF phase 2)** | drone physique | 20 + matériel | B–E | prototype | vols réels | sécurité, réglementation | non estimable |

**Prochaine action concrète : la tâche 1**, versionner le code du simulateur.

Pourquoi elle passe en premier :
- `appdrone_executor.py` et toute la logique de novembre ne sont pas suivis par git ;
- une suppression récursive a déjà effacé des données le 29 nov. ;
- elle ne modifie aucun comportement et conditionne la sûreté de toutes les phases suivantes.

Elle demande l'**autorisation explicite** de l'utilisateur : commit et push vers `github.com/aMiNe-eLKaRMi/Autonomous-Drone-Inspection-`, éventuellement sur une branche dédiée.

---

## 13. Installation, configuration et exécution

### 13.1 Prérequis

- Windows + WSL2 (distribution FedoraLinux-44 dans l'environnement actuel) ;
- Docker Desktop avec intégration WSL ;
- GPU NVIDIA avec CUDA dans WSL (RTX 4060 utilisée) ;
- 16 Go de RAM minimum (insuffisant pour de longues sorties à cause de la fuite) ;
- espace disque > 50 Go (les rosbags font 19 Go actuellement) ;
- Node 22, Python 3.12 (développement hors Docker).

### 13.2 AppDrone

```bash
cd /home/amine/Project/AppDrone
cp .env.example .env        # puis remplir, sans committer
docker compose up --build -d   # db, api, web, simulator-files
# Application http://localhost:8080 ; OpenAPI http://localhost:8000/api/docs
```

Variables (`.env`, valeurs non reproduites) : `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `SECRET_KEY`, `ENVIRONMENT`, `DEMO_SEED`, `DEMO_PASSWORD`, `FRONTEND_URL`, `WEB_PORT`, `API_PORT`, `TZ`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS`.

Le secret de l'exécuteur est le fichier `AppDrone/data/simulator_executor.secret` ; il ne doit jamais être versionné. Le chemin du simulateur se règle par `SIMULATOR_HOST_ROOT` (défaut `../Autonomous-Drone-Inspection`).

**Pile isolée de test** (ports 8081/8001, Mailpit) : `docker compose -p residia-e2e --env-file <env modifié> -f docker-compose.yml -f docker-compose.test.yml up -d`. Le fichier env temporaire doit contenir `WEB_PORT=8081`, `API_PORT=8001`, `FRONTEND_URL=http://localhost:8081` et `SMTP_HOST=mailpit`.

**Après un redémarrage de Windows** : lancer `bash scripts/ensure_docker_mounts.sh` (recrée `api` et `simulator-files` si les montages sont vides).

### 13.3 Simulateur

```bash
# Conteneur de simulation (image uas/sim_stack, nom uas_sim)
cd /home/amine/Project/Autonomous-Drone-Inspection/docker && docker compose up -d
# Exécuteur (service utilisateur systemd)
systemctl --user enable --now appdrone-executor.service
# Run manuel (hors AppDrone)
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Variables utiles :

| Variable | Valeur par défaut / rôle |
|---|---|
| `UAS_SIM_SPEED` | 1 pour les missions AppDrone |
| `UAS_RECORD_RAW_CAMERA` | 0 (la vidéo légère est indépendante) |
| `UAS_GZ_RENDERER` | `gpu` |
| `SAADA_SIM_BAT_DRAIN_S` | 1 200 |
| `SAADA_SORTIE_FLIGHT_BUDGET_S` | budget de sortie |
| `SAADA_TEST_MODE` + `SORTIE_MAX_POINTS` | sorties de test limitées |

### 13.4 Tests

```bash
# Backend (conteneur jetable, code local) — voir le script bt.sh décrit dans PROJECT_HANDOVER.md
# Simulateur, dossier par dossier (l'exécution globale échoue à la collecte)
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; cd /home/uas/inspection && python3 -m pytest -q tests/navigation'
python3 -m unittest tests.analysis.test_executor_fallback_on_h   # sur l'hôte
# Navigateur (pile isolée) : vider login_attempts de la base ISOLÉE seulement, lots espacés
cd AppDrone/frontend && E2E_BASE_URL=http://localhost:8081 npx playwright test e2e/application.spec.ts --workers=1
```

### 13.5 Problèmes d'installation connus

- montages Docker vides après un redémarrage ;
- libx264 absent sur l'hôte (les tests vidéo se lancent dans `uas_sim`) ;
- limite de connexions pendant les suites ;
- Chromium headless très gourmand pendant un vol : ne jamais lancer de tests navigateur lourds pendant un vol ;
- deux exécuteurs simultanés interdits : le profil `container-executor` ne doit pas être actif en même temps que le service systemd.

---

## 14. Transmission du contexte

Voir le fichier autonome **`/home/amine/Project/PROJECT_HANDOVER.md`**.

---

## 15. Conclusion et recommandations

**Bilan.** Le projet a livré :
- une application de gestion immobilière solide (Résidia V2) ;
- une chaîne de simulation complète et pilotable depuis le navigateur : plan scellé, vol autonome PX4, preuves photo vérifiables, campagnes multi-sorties avec reprise, vidéo ;
- une couverture prouvée des 1 628 vues de la Résidence Saada.

**Points forts :**
- rigueur des preuves (empreintes, poses, checkpoints, statuts explicites) ;
- sécurité de vol testée ;
- séparation API / exécuteur ;
- contrôle d'accès serveur ;
- documentation de validation abondante.

**Points faibles :**
- IA non évaluée, avec des métriques fictives dans le dépôt ;
- navigation par vérité terrain ;
- fuite mémoire Gazebo ;
- attribution aux logements impossible avec les données actuelles ;
- code simulateur non versionné ;
- documentation partiellement contradictoire ;
- journal d'audit hypertrophié.

**Principaux risques :** perte de code ou de données ; présentation de résultats IA non mesurés ; instabilité des sorties longues ; écart simulation / réel.

**Maturité :**

| Axe | Maturité |
|---|---|
| Application de gestion | élevée (TRL logiciel « démonstrateur intégré ») |
| Chaîne drone | prototype validé en simulation |
| IA | expérimental, non évalué |
| Production | non prêt |

**Conditions pour considérer le projet terminé** (au sens du résultat attendu en § 1.9) :
1. code versionné ;
2. campagne complète stable sans gel ;
3. évaluation IA mesurée ;
4. attribution logement fondée sur des données réelles ;
5. parcours vol → rapport client validé ;
6. configuration de production déployée et sauvegardée.

**Recommandations prioritaires :**
1. versionner immédiatement ;
2. retirer ou étiqueter les métriques codées en dur ;
3. trancher la question du rendu Gazebo ;
4. purger `audit_logs` après sauvegarde ;
5. obtenir les données de partition des logements ;
6. mesurer YOLO sur la vérité terrain Blender déjà disponible.

---

## 16. Annexes

### 16.1 Contradictions relevées

| Sujet | Document | Réalité vérifiée |
|---|---|---|
| Drone / IA / 3D absents | `AppDrone/docs/fonctionnalites_application.md` § 23 et `docs/evolutions_futures.md` (« aucun pilotage, ROS2, PX4… ») | intégration complète présente (`simulator.py`, `InspectionsPage.tsx`, `SaadaModelViewer.tsx`) |
| Localisation par RTAB-Map + EKF2 | `projet_description.pdf` § 3.3 | `ground_truth_navigation: true` ; RTAB-Map non lancé ; OctoMap vide |
| YOLOv11n-seg, segmentation | PDF § 3.5 | YOLO11s **détection** |
| Classes structural_crack / erosion / moisture | `data/earthen_defects.yaml`, `knowledge_base/` | classes du modèle : crack, leakage, abscission, corrosion, bulge |
| Résultats Table 4 (P/R/F1) | `results/table4_summary.json`, README | constantes dans `run_6condition_sweep.py` |
| Équipe de 4 ingénieurs | PDF | README du simulateur : « 3-Person Team » |
| Budget de sortie de 1 600 s | `RAPPORT_GLOBAL_PROJET.md` § B (27 nov.) | 2 200 s dans `sortie_budget.py` (modifié ensuite) |
| « 44 points sans preuve » puis « 1 628 valides » | `RAPPORT_GLOBAL_PROJET.md` (correction puis rectification) | rectification retenue (vérificateur corrigé) ; checkpoint inchangé |
| « Cellules vérifiées » | `INSPECTION_CIBLEE_APPARTEMENT.md` (matin du 29 nov.) | requalifiées en « secteur présumé » (contrôle circulaire), `AUDIT_DERNIERES_SIMULATIONS.md` |
| Mission B10 `failed` | exécuteur | couverture 112/112 et atterrissage au H (statut historique non réécrit) |

### 16.2 Ressources non consultées ou partiellement consultées

- `projet_description.pdf` : texte extrait, figures non vues.
- `PAUSE_SAADA.md` (904 l.) et `RAPPORT_AVANCEMENT.md` (390 l.) : titres et sections principales seulement.
- Environ 60 sous-dossiers de `docs/validation/*` des deux dépôts : non ouverts individuellement.
- `/home/amine/Project/adi_nav_repair_worktree` : copie de réparation du 9 nov., non auditée.
- `/home/amine/Autonomous-Drone-Inspection` : ancienne copie dans le répertoire personnel, non auditée.
- `.agents`, `.aws`, `.codex`, `.git` à la racine de `/home/amine/Project` : non ouverts (identifiants possibles).
- `docker/ai/`, `deploy/systemd/`, `knowledge_base/ref_crops/` : listés seulement.
- `docs/*.tex|pdf` du simulateur (guide d'expérience, blueprint) : non lus.
- `results/session_20260824` : listé seulement.
- Seuil `confidence_threshold` exact du paquet ROS : non relevé.
- Contenu métier détaillé des 167 inspections : non examiné.
- Conteneurs `namenode`, `datanode`, `nodemanager`, `resourcemanager` (HDFS) actifs sur la machine : sans lien établi avec le projet.
