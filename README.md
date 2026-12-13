# Résidia — inspection autonome de bâtiments par drone et gestion de la maintenance

Résidia relie, dans une seule chaîne pilotée depuis un navigateur :

- un **système d'inspection autonome de façades par drone**, entièrement **simulé** (ROS 2, PX4 SITL, Gazebo) ;
- une **plateforme web de gestion immobilière et de maintenance**, qui transforme les photographies du vol en constats validés, en rapports PDF et en interventions.

Le cas d'étude est la **Résidence Saada** : 16 bâtiments, 64 façades, 224 appartements, modélisés en 3D.
Application en ligne : **https://elkarmi.com**

> Le vol est validé en simulation uniquement. Le système n'a pas été essayé sur un drone réel.

## Objectifs et fonctionnalités

- **Planifier** une inspection sur un périmètre choisi (résidence, bâtiments ou appartements), avec un plan de prises de vue vérifié avant le décollage.
- **Voler de façon autonome** : suivi de trajectoire, évitement d'obstacles (OctoMap, A* 3D), géobarrière, gestion de la batterie, découpage en sorties et retour au H.
- **Acquérir** des photographies et des vidéos traçables, rattachées au bâtiment, à la façade, à l'étage et à l'appartement.
- **Valider les anomalies** : l'administrateur confirme, corrige ou rejette chaque proposition. Cinq catégories : fissure, infiltration, décollement, corrosion, gonflement.
- **Produire** des rapports PDF versionnés, publiés seulement aux clients concernés.
- **Gérer la maintenance** : interventions, rendez-vous, reports, notifications et suivi jusqu'à la clôture.

## Architecture générale

```
Navigateur ─► https://elkarmi.com ─► Cloudflare Tunnel ─► cloudflared (WSL)
          ─► Nginx (web, 127.0.0.1:8080) ─► API FastAPI ─► PostgreSQL 17
                                                  │ HTTP signé HMAC-SHA256
                                                  ▼
                       Exécuteur de missions (systemd, WSL, port 8765)
                                                  ▼
               Conteneur uas_sim : Gazebo Sim ◄─► ROS 2 Humble ◄─► MAVROS ◄─► PX4 SITL
```

Le navigateur ne communique jamais directement avec le simulateur. L'API signe chaque commande envoyée à l'exécuteur et importe les résultats de vol en lecture seule, de façon idempotente.

## Technologies

| Domaine | Technologies |
|---|---|
| Simulation et vol | ROS 2 Humble, PX4 Autopilot SITL v1.15 (EKF2), Gazebo Sim 8.15, MAVROS 2.17, ros_gz_bridge, caméra RGB-D `x500_depth` 1280 × 720 |
| Navigation | OctoMap, A* 3D, `path_follower`, `ros_guard` (garde-fous), points de reprise multi-sorties |
| Modélisation | Blender (export GLB), métadonnées des bâtiments, façades, niveaux et appartements |
| Vision | YOLO11 (Ultralytics) : évaluation sur images simulées et réelles, scripts sous `ai_evaluation/` |
| Frontend | React 19, TypeScript 5.9, Vite 7, React Router 7, Tailwind CSS 4, three.js |
| Backend | FastAPI 0.162, Uvicorn, SQLAlchemy 2.1, Alembic, ReportLab, Argon2id |
| Données | PostgreSQL 17 (42 tables), 134 opérations REST documentées en OpenAPI |
| Exploitation | Docker Compose, Nginx 1.28, Windows 11 + WSL 2 (Fedora), systemd, Cloudflare Tunnel |
| Qualité | pytest, Vitest + Testing Library, Playwright, ESLint, SonarQube |

## Structure du dépôt

```
Drone/
├── AppDrone/                     Plateforme web Résidia (backend FastAPI, frontend React, Docker Compose)
│   └── docs/                     Architecture, fonctionnalités, règles métier, exploitation
├── Autonomous-Drone-Inspection/  Simulateur et pile de vol (ROS 2, PX4, Gazebo, navigation, exécuteur)
│   └── docs/                     Architecture, installation, commandes, exécuteur, Résidence Saada
├── ai_evaluation/                Vérité terrain Blender et évaluation du modèle sur images réelles
├── DEPLOIEMENT_CLOUDFLARE/       Mise en ligne par Cloudflare Tunnel (guide et service cloudflared)
└── PROJECT_FINALIZATION/         Guide de démonstration et preuves de validation (captures, journaux, mesures)
```

Les documents historiques de suivi et de finalisation ont été retirés du dépôt le 13 décembre 2026. Ils restent consultables dans l'historique Git (commit `863ad36`).

## Installation et démarrage

Prérequis : Windows 11 avec WSL 2, Docker Desktop (Compose v2) et, pour la simulation, un GPU NVIDIA.

**1. Plateforme web** : voir [AppDrone/README.md](AppDrone/README.md).

```bash
cd AppDrone
cp .env.example .env        # puis adapter les valeurs ; ne jamais versionner .env
docker compose up --build -d
docker compose ps
```

- Application : http://localhost:8080
- Santé de l'API : http://localhost:8000/api/health

**2. Simulateur et exécuteur de missions** :
- installation du simulateur : [setup_instructions.md](Autonomous-Drone-Inspection/docs/setup_instructions.md) ;
- commandes de simulation : [simulation_commands.md](Autonomous-Drone-Inspection/docs/simulation_commands.md) ;
- exécuteur : [appdrone-executor.md](Autonomous-Drone-Inspection/docs/appdrone-executor.md). Il tourne comme service systemd utilisateur et partage un secret HMAC avec l'API.
- liaison avec l'application : [saada-simulator.md](AppDrone/docs/saada-simulator.md).

**3. Démonstration complète** : [DEMONSTRATION_GUIDE.md](PROJECT_FINALIZATION/DEMONSTRATION_GUIDE.md).

## Rôles

| Rôle | Ce qu'il peut faire |
|---|---|
| **Administrateur** | Gère le patrimoine (résidences, bâtiments, appartements), les comptes et les achats. Lance et suit les inspections par drone. Valide les anomalies, publie les rapports et organise les interventions. |
| **Client** (propriétaire) | Consulte ses biens et les inspections et rapports publiés le concernant. Signale un problème, répond aux propositions de rendez-vous et confirme la résolution. Il ne voit jamais les données d'un autre client (réponse 404). |
| **Technicien** | Consulte ses interventions et son planning. Accepte ou demande un report et remet son compte rendu. Il n'a pas accès aux rapports (réponse 403). |

## Déploiement

L'application est publiée sur **https://elkarmi.com** depuis le PC, sans port entrant ouvert :

- le service `cloudflared`, lancé par systemd dans WSL, maintient un tunnel sortant chiffré vers Cloudflare ;
- Cloudflare assure le HTTPS et achemine les requêtes vers Nginx sur `127.0.0.1:8080` ;
- Nginx applique une politique CSP stricte ;
- l'API, la base, l'exécuteur et la simulation restent locaux.

Le site n'est joignable que lorsque le PC, WSL et Docker Desktop sont démarrés. Cloudflare Access n'est pas activé : le site est public et la pile tourne en configuration de démonstration (données fictives).

Guide d'installation et état de la configuration : [DEPLOIEMENT_CLOUDFLARE/README.md](DEPLOIEMENT_CLOUDFLARE/README.md).

## Résultats mesurés

Tests automatisés (dernières exécutions archivées) :

| Suite | Date | Réussis | Échecs | Ignorés |
|---|---|---|---|---|
| Backend pytest | 9 déc. 2026 | 149 | 0 | 1 |
| Frontend Vitest | 9 déc. 2026 | 58 | 0 | 0 |
| Simulateur pytest | 8 déc. 2026 | 551 | 0 | 1 |
| Playwright (corrections finales) | 9 déc. 2026 | 41 | 1 (environnement : exécuteur supposé arrêté) | 6 |
| Recettes : permissions / scénario métier / chaîne de bout en bout | 8–9 déc. 2026 | 44/44 · 31/31 · 28/28 étapes | 0 | — |

SonarQube (analyse du 9 déc. 2026) :

| Indicateur | AppDrone | Autonomous-Drone-Inspection |
|---|---|---|
| Porte qualité | **Réussie** | Échec : couverture du nouveau code non transmise |
| Bugs | 30 | 0 |
| Vulnérabilités | 2 | 2 |
| Code smells | 8 | 0 |
| Couverture globale / nouveau code | 68,6 % / 83,5 % | non mesurée |
| Duplication | 0,5 % | 0,1 % |

Simulation, sur la campagne globale de la Résidence Saada (7–8 déc. 2026) :
- 1 628 points photographiés sur 1 628 ;
- 15 atterrissages sur le H sur 16 sorties volées, avec une erreur médiane de 3,59 cm.

Vision : le modèle YOLO11 fine-tuné sur les images simulées atteint un mAP50 de 0,690 sur des bâtiments jamais vus. Sur des images réelles, son rappel reste très faible : c'est un écart de domaine qui reste à combler. YOLO n'est plus dans la chaîne embarquée ; chaque classification publiée est décidée par un administrateur.

## Documentation

**Plateforme web (AppDrone)**
- [Architecture](AppDrone/docs/architecture.md)
- [Architecture de l'intégration Saada](AppDrone/docs/architecture/ARCHITECTURE_PROJET_SAADA.md)
- [Catalogue des fonctionnalités](AppDrone/docs/fonctionnalites_application.md)
- [Règles métier](AppDrone/docs/regles_metier_v2.md)
- [Exploitation : migrations et sauvegardes](AppDrone/docs/exploitation.md)
- [Visionneuse 3D Saada](AppDrone/docs/saada-3d-viewer.md)
- [Vérifications V2](AppDrone/docs/verification_v2.md)

**Simulateur (Autonomous-Drone-Inspection)**
- [README du simulateur](Autonomous-Drone-Inspection/README.md)
- [Architecture](Autonomous-Drone-Inspection/docs/architecture.md)
- [Résidence Saada](Autonomous-Drone-Inspection/docs/residence_saada.md)
- [Pile de navigation 3D (A* + OctoMap)](Autonomous-Drone-Inspection/scripts/navigation/README.md)
- [Notes de migration](Autonomous-Drone-Inspection/docs/migration.md)
