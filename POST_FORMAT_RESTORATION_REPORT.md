# Rapport de restauration après formatage du PC

**Période :** 5 au 7 décembre 2026.

**Environnement :** Windows, WSL2, FedoraLinux-44, RTX 4060 Laptop (8 Go).

**Dépôt :** `/home/amine/Project/Drone` (branche `main`, commit `ae6c11e`, aucun commit ni push effectué).

Preuves : `PROJECT_FINALIZATION/evidence/post_format_20261205/`. Problèmes restants : `REMAINING_ISSUES.md`.

## 1. Résumé

| Domaine | État après restauration |
|---|---|
| Application AppDrone (production 8080/8000) | **Opérationnelle** : données du 4 déc. restaurées, migration Groq `ee0106` appliquée, analyse IA activée |
| Pile isolée de test (8081/8001) | **Opérationnelle** : copie des données de production, Groq activé |
| Simulateur (ROS 2 Humble, PX4 v1.15.2, Gazebo Harmonic 8.15, MAVROS) | **Opérationnel** : image reconstruite, PX4 recompilé, 4 corrections de compatibilité |
| Chaîne de bout en bout (application → vol → photos → Groq → revue → PDF → client → technicien) | **Validée une fois** (vol 1). Le vol 2 a pris ses photos, mais s'est posé hors H (RI-01) |
| GPU | Visible et utilisable dans Docker (CUDA 13.4). **Rendu Gazebo GPU non utilisé** : la fuite mémoire de WSL est toujours là (345 Mo/min), les vols restent en rendu logiciel |
| IA | **Aucun modèle dans le drone ni dans le simulateur.** Groq `qwen/qwen3.8-27b` côté backend uniquement |
| Données | Pertes partielles : 1 905 photos de la campagne du 1er-2 déc., état de l'exécuteur, jeux de données IA (RI-03) |

**L'état d'avant le formatage n'est pas retrouvé à l'identique.** Les fonctions essentielles marchent, mais avec des paquets du simulateur plus récents, des données en partie perdues et un retour à H dont la fiabilité n'est pas démontrée.

## 2. État avant le formatage (rapports du 4 déc.)

- **Tests :** backend 115 réussis et 1 ignoré ; frontend 33 tests, `tsc` OK ; simulateur 588 réussis et 1 ignoré (dernière suite complète avant nettoyage).
- **Simulateur :** image `uas/sim_stack:no_onboard_ai_20261204` sans IA embarquée, validée par 11 démarrages sur 11. Un vol avait réussi 3 photos sur 3 et s'était posé sur H, avec un repli `home_descent_corridor_unsafe` à 11 cm du sol.
- **Groq :** intégré et testé sur la pile isolée seulement. La production était encore sans Groq (`dd0105`).
- **Rendu :** logiciel imposé (fuite du GPU mesurée à 339 Mo/min).

## 3. Environnement et logiciels

| Élément | Version | Remarque |
|---|---|---|
| WSL | 3.0.5.0, noyau 6.18.58.1, systemd actif | — |
| Docker Desktop | 29.10.1, Compose 5.8.1 | **Intégration WSL activée** pour FedoraLinux-44 (`settings-store.json`, copie `.bak_20261205`) ; `amine` ajouté au groupe `docker` |
| Pilote NVIDIA | 616.92 (CUDA 13.4) | `nvidia-smi` OK sous WSL et dans Docker (`--gpus all`, runtime `nvidia`) |
| Git, Git LFS | 2.56.1 ; git-lfs 3.7.1 | **Installé** (`dnf`) ; `git lfs pull` effectué, `residence_saada.glb` identique à la sauvegarde |
| Python | hôte 3.14.3 ; **3.12.16 installé** | venv `AppDrone/backend/.venv` (ignoré par Git), avec `requirements-dev.txt` et ruff 0.17.6 |
| Node.js | **22.23.1 installé** (`nodejs22`) | Même version majeure que l'image `node:22-alpine` |
| Outils hôte | **tmux 3.8, ffmpeg 8.1.3 installés** ; bibliothèques Chromium (nss, nspr…) | tmux et ffmpeg sont indispensables au lanceur et à la validation des photos |
| Playwright | 1.64.1, chromium-headless-shell (120 Mo) | — |
| PostgreSQL | 17.12 (`postgres:17-alpine`) | — |
| API | Python 3.12.16, FastAPI 0.162.0, SQLAlchemy 2.1.6, **opentelemetry-api 1.45.3** | Épinglage respecté |
| Simulateur | ROS 2 Humble, Gazebo Sim 8.15.0, PX4 v1.15.2, MAVROS 2.17.0, RTAB-Map 0.23.13, OctoMap 2.3.1 | Voir RI-04 pour les écarts |

Rien n'a été installé en dehors de Fedora (`dnf`) et de Docker. Aucune configuration globale de Windows n'a été modifiée, à part l'intégration WSL de Docker Desktop.

## 4. Fichiers restaurés

Toutes les copies ont été faites avec `rsync --ignore-existing`, sans les fichiers `:Zone.Identifier`. Les originaux de `Drone_fichiers_locaux/` sont intacts.

| Source | Destination | Remarque |
|---|---|---|
| `secrets/AppDrone.env` | `AppDrone/.env` (mode 600) | — |
| `secrets/AppDrone_data/` | `AppDrone/data/` | `simulator_executor.secret` en 444 : l'API (uid 10001) doit pouvoir le lire |
| `cartes_3d/` | Mêmes chemins relatifs | Dont `custom_map.glb` (889 Mo) |
| `modeles/yolo/` | `Autonomous-Drone-Inspection/models/yolo/` | Conservés, non utilisés |
| `archives/map_cache` | `Autonomous-Drone-Inspection/rosbags/map_cache` | 5,5 Go |
| `archives/PROJECT_FINALIZATION_backups/` | `PROJECT_FINALIZATION/backups/` | Fichiers `secrets/*.env` passés en mode 600 |
| `config_systeme/systemd_user/` | `~/.config/systemd/user/` | `appdrone-executor` et `appdrone-docker-mounts` actifs |
| Dump `backups/20261204_predeploy/residia_prod.dump` (4 déc., 06:31) | Base `residia` | 211 inspections, 191 anomalies, 4 706 pièces jointes, 7 comptes |
| `backups/20261129_phase0/uploads_data.tar.gz` (29 nov.) | Volumes `residia_uploads_data` et `residia-e2e_uploads_data` | 2 801 fichiers |

**Volontairement non restaurés :**
- DataSum et les 107 runs supprimés avant le formatage ;
- les 18 `runs_preuves`, qui étaient hors de `rosbags/` avant le formatage ;
- `executor.sqlite3` du 30 nov. : trop ancien, il aurait pu relancer d'anciennes campagnes.

**Absents de la sauvegarde :** voir RI-03.

**Chemins :** le dépôt est maintenant dans `Project/Drone/`, alors que le code contient 93 chemins `/home/amine/Project/<sous-projet>`. Pour ne pas les modifier, quatre **liens symboliques** ont été créés dans `/home/amine/Project/`. Les montages Docker fonctionnent à travers ces liens.

## 5. Docker

- **Images de l'application :** `residia-api` et `residia-web` reconstruites depuis le dépôt (660 et 140 Mo). Les étiquettes `:e2e` désignent les mêmes images.
- **Image du simulateur :** `uas/sim_stack:no_onboard_ai_20261205`, également étiquetée `latest` (7,37 Go, contre 7,38 Go avant).
  - L'ancienne image n'avait pas été sauvegardée.
  - Le dépôt OSRF ne publie plus `gz-sensors` 8.2.2 : la reconstruction utilise donc les paquets actuels (RI-04).
  - PX4 v1.15.2 a été recompilé dans un volume neuf, `autonomous-drone-inspection_px4_build`.
- **Volumes :** aucun n'a été supprimé.
- **Commandes interdites :** aucun `prune`, `rm -rf`, `git clean` ni `reset` n'a été utilisé.

## 6. Corrections réalisées

Seules les corrections nécessaires à la restauration ont été faites. Le détail est dans `REMAINING_ISSUES.md` §B.

| Fichier | Modification |
|---|---|
| `Autonomous-Drone-Inspection/scripts/simulation/run_mavros.sh` | Espace de noms `/uas1` si MAVROS ≥ 2.17 (changement de résolution des noms) |
| `Autonomous-Drone-Inspection/docker/bootstrap_px4.sh` | Lien `rootfs/etc` créé après la compilation |
| `Autonomous-Drone-Inspection/scripts/appdrone_executor.py` | Fermeture des connexions SQLite dans les deux boucles exécutées chaque seconde ; `Commande manquante :` reconnu comme refus pré-simulation sûr |
| `Autonomous-Drone-Inspection/tests/analysis/test_sitl_loss_recovery.py` | +1 test (refus avant démarrage) |

Configuration (hors Git) :
- `GROQ_REASONING_EFFORT=medium` et `GROQ_MAX_COMPLETION_TOKENS=3000` sur les deux piles, comme pour le banc d'essai ;
- clé dans `~/.config/appdrone/groq.key` (mode 600).

Les mécanismes de sécurité du drone n'ont **pas** été modifiés.

## 7. Résultats des tests

| Suite | Avant formatage | Après restauration |
|---|---|---|
| Backend pytest (venv 3.12) | 115 réussis, 1 ignoré | **115 réussis, 1 ignoré** |
| Frontend `tsc` / Vitest / build / `npm audit` | OK / 33 / OK / 0 | **OK / 33 sur 33 / OK / 0 vulnérabilité** |
| Simulateur, suite complète (`tests` + `src/.../test`, dans `uas_sim`) | 588 réussis, 1 ignoré | **587 réussis, 2 ignorés** (*) |
| Simulateur `tests/` après correction de l'exécuteur | — | 516 réussis, 1 ignoré |
| Test hôte `test_attribution_copies_agree` | 1/1 | **1/1** |
| Tests de récupération de l'exécuteur | — | **19/19** (dont le nouveau) |
| Ruff (code actif) | Propre | **Propre** (signalements mineurs dans `archive/` et `alembic/`, RI-11) |
| Playwright, pile isolée | Voir rapports | Voir §7 bis |

(*) Le 2ᵉ test ignoré exige un run enregistré sur disque, absent juste après le nettoyage du 4 déc. Avec un run présent, il s'exécute (516 réussis, 1 ignoré sur `tests/`).

Les tests du simulateur ont été lancés avec `MPLBACKEND=Agg` : sans cela, Qt interrompt pytest (RI-12). **Aucun test n'a été supprimé ni ignoré pour obtenir un succès.**

### 7 bis. Playwright (pile isolée 8081/8001)

Les specs ont été lancées **une par une** : chaque spec se connecte plusieurs fois et dépasserait sinon la limite de connexions (RI-08). Total : **38 réussis, 3 en échec**, sans spec de vol (`saada-*`).

| Spec | Résultat | Commentaire |
|---|---|---|
| application (4 parcours complets admin, client et technicien, PDF client, intervention) | 4/4 | — |
| accounts-apartments, business-v2, forms-notifications | 2/2, 3/3, 2/2 | — |
| ui-states, ux-tour | 7/7, 8/8 | — |
| csp-headers, session-security | 1/1, 3/3 | — |
| Sondes : rôles et inspections, titres de pages, anomalies, client | 2/2, 1/1, 1/1, 2/2 | — |
| audit-all-pages (3 rôles × 3 largeurs) | 2/3 | Client et technicien : OK. **Admin en échec :** 296 réponses HTTP 404 sur `/api/attachments/<id>`, soit 98 pièces jointes des 1er et 2 déc. dont le fichier est perdu (RI-03, vérifié en base). Pas une régression du code. |
| gallery | 0/1 | Vise la mission de campagne `c880868e`, dont les runs ont été supprimés le 4 déc. et que l'exécuteur ne connaît plus (RI-03) |
| executor-offline | 0/1 | Exige que l'exécuteur soit arrêté. Il était en ligne : scénario non préparé, non relancé |

Les specs `saada-*` (vol réel en navigateur) n'ont pas été lancées. La chaîne de vol a été validée par l'API (§8).

Remarque : plusieurs specs écrivent leurs captures dans `AppDrone/docs/validation/` (chemins codés en dur). Les 7 images historiques écrasées ont été restaurées depuis Git, et les nouvelles captures déplacées dans `evidence/post_format_20261205/playwright/`.

Avant le formatage, ces specs avaient été validées dans leurs rapports respectifs (`09_TESTS.md`, `FINAL_DEPLOYMENT_REPORT.md`).

## 8. Validation de bout en bout (pile isolée, données de test)

1. **Connexion** des 3 rôles (admin, client, technicien) : HTTP 200 sur la production et la pile isolée.
2. **Mission de test** créée depuis l'API AppDrone : cible `SAADA-PREVIEW-42-B12-E03-A01` (L13), plan de 3 points sur 2 façades.
3. **Transmission signée HMAC** à l'exécuteur (`/api/saada/executor` → `online: true`).
4. **Vol 1** (mission `bba7a9a8`) :
   - Gazebo et PX4 démarrent ; EKF2 est aligné (cap, GPS, magnétomètre) ;
   - sortie 1 (`full_inspection_20261207_012842_13379`) : décollage, navigation, **3 photos sur 3**, retour, **posé sur H à 2,1 cm**, désarmé ;
   - sortie 2 : idem, posé à 3,9 cm ;
   - les photos n'étaient pas validées dans le point de reprise (`ffmpeg` manquant), d'où des sorties répétées. Après un arrêt opérateur, la 3ᵉ sortie est restée au sol sur H, désarmée. Le motif `home_descent_corridor_unsafe` n'est apparu dans **aucun** vol.
5. **Import automatique** dans AppDrone : inspections 341 et 342, 6 photos dans la galerie, `safe_landing: true`.
6. **Analyse Groq de 3 photos** (mode standard, 3 requêtes, ≈ 3 100 jetons par photo) :
   - 2 photos avec défaut (`leakage`, `corrosion`, `abscission`, incertitude **élevée**), 1 sans défaut ;
   - JSON strict conforme. Le 1er essai à 1 200 jetons de complétion a renvoyé HTTP 400 : erreur signalée comme telle, **jamais** convertie en « aucun défaut » ;
   - une relance ciblée a suffi, sans doublon.
7. **Revue humaine de test :**
   - constat `leakage` confirmé, ce qui crée l'anomalie 255 (`source=ai_groq`) dans l'inspection brouillon 344 ;
   - constat `corrosion` rejeté (doublon).
8. **Rapport :** association de L13 à la cliente de démonstration (base de test), inspection terminée, soumise, validée puis publiée. Résultat : `RAP-IA-bba7a9a8-42-B12-V1`.
9. **Côté client :**
   - notification « Un rapport est disponible » ;
   - PDF téléchargé (`evidence/post_format_20261205/rapport_e2e_groq_RAP-IA-bba7a9a8.pdf`, qui mentionne Groq et l'incertitude) ;
   - un autre client reçoit **404**.
10. **Côté technicien :** intervention `INT-2026-13E17C` sur l'anomalie, planifiée, en cours puis terminée par le technicien assigné. Un autre technicien reçoit 404.
11. **Vol 2** (mission `19767178`, après les corrections `ffmpeg` et descripteurs) :
    - 3 points photographiés **et validés** dès la 1ʳᵉ sortie (`acquired=3`) ;
    - **échec du retour** : arrêt sur la route de retour, carte d'obstacles périmée, atterrissage d'urgence **hors H (22 m)**, désarmé (RI-01). Mission clôturée par la procédure de récupération prévue.

État final : missions de test terminées, drone désarmé, PX4 arrêté, aucune session tmux, exécuteur libre (`active: null`).

Les résultats de Groq **ne sont pas scientifiquement validés** : un seul essai, sur un décor simulé, et le banc d'essai n'est pas terminé.

## 9. Architecture IA (vérifiée)

- **Simulateur :**
  - `capture_validation_node` vérifie netteté, exposition et profondeur ;
  - aucun `detection_node`, aucune dépendance YOLO, torch ou ultralytics dans l'image, les points d'entrée, le lanceur ou la navigation (seulement des commentaires) ;
  - le contrôle avant vol refuse de voler si un entraînement YOLO tourne.
- **YOLO :**
  - code archivé dans `archive/onboard_detection_20261204/` ;
  - poids conservés dans `models/yolo/` ;
  - l'image `uas/ai_stack` n'est pas construite ;
  - aucun service YOLO n'est actif.
- **Backend :**
  - `backend/app/ai/` appelle Groq `qwen/qwen3.8-27b` (prompt `facade-v1.6`) ;
  - catégories : `crack`, `leakage`, `abscission`, `corrosion`, `bulge`, plus les statuts `no_defect`, `needs_review` et `insufficient_quality` ;
  - plafond de 190 000 jetons par jour ;
  - revue humaine obligatoire ;
  - la clé n'est jamais envoyée au navigateur.
- Aucun entraînement n'a été lancé, et rien n'a été dépensé (offre gratuite).

## 10. GPU et ressources

- **GPU :** détecté sous Windows, sous WSL (`nvidia-smi`) et dans Docker.
- **Rendu Gazebo sur la RTX (D3D12)**, pendant l'essai au sol : 20 % d'utilisation du GPU, 1,2 Go de VRAM. **La fuite est de 345 Mo/min.**
- **Rendu logiciel (llvmpipe) :** 0 Mo/min, 1,9 cœur. C'est la configuration conservée (`20-software-renderer.conf`).
- **Vol en rendu logiciel** (échantillons toutes les 10 s) :
  - GPU ≈ 0 % (pic 50 %), VRAM au plus 479 Mo ;
  - conteneur `uas_sim` jusqu'à 6,0 Go de RAM et ≈ 12 cœurs en pointe (≈ 8 en régime) ;
  - RAM disponible de l'hôte : au plus bas 3,5 Go sur 15,2 Go ;
  - facteur de temps réel ≈ 0,78 à 0,86.
- **Ce qui utilise réellement le GPU aujourd'hui :** rien en continu. Groq est distant ; l'IA n'est pas locale.

## 11. Stockage

- **Disque WSL :** 35 Go utilisés sur 1 To ; fichier `ext4.vhdx` de 38 Go.
- **Disque Docker :** `docker_data.vhdx` de 38 Go. Images : 20 Go, dont des images ajoutées hors projet (SonarQube…). Cache de construction : 14,4 Go.
- **C: :** 745 Go libres.
- **Projet :**
  - `Drone/` : 11 Go, plus `rosbags/` (8,7 Go, dont 5,5 Go de `map_cache` et ≈ 0,5 à 1 Go par run de vol) ;
  - `Drone_fichiers_locaux/` : 18 Go, intact.
- Aucune suppression de fichier existant.

## 12. Fonctionnalités

- **Opérationnelles :**
  - authentification et rôles ;
  - bâtiments, appartements et façades ;
  - modèle 3D (GLB servis) ;
  - missions (plan, lancement, arrêt, récupération) ;
  - galerie des captures ;
  - analyse Groq et revue humaine ;
  - anomalies, rapports PDF, publication client, notifications, interventions ;
  - exécuteur signé HMAC ;
  - simulateur : démarrage, EKF2, capture, validation des photos, navigation, décollage, atterrissage, désarmement.
- **Partiellement opérationnelles :**
  - retour à H (2 sur 3) ;
  - pages de mission des données antérieures (photos manquantes) ;
  - Groq en production (actif, mais la clé est perdue à chaque redémarrage, RI-06) ;
  - rendu GPU (non utilisable).
- **Non revalidées dans cette session :** cartographie 3D et RTAB-Map en dehors du vol, VO/EKF2 sans GNSS, série de 50 démarrages, banc d'essai Groq, SonarQube.

## 13. Risques et prochaines étapes recommandées

1. **Révoquer la clé Groq** exposée, puis la remplacer (RI-05).
2. **Sauvegarder l'image `uas/sim_stack:latest` et le volume `px4_build`** sur le disque externe (RI-04), puis compléter la procédure de sauvegarde avec les éléments de RI-03.
3. Analyser l'échec du retour (RI-01) et refaire au moins 5 vols identiques.
4. Rendre persistants la clé et les réglages Groq après un redémarrage (RI-06, RI-07).
5. Fournir `SONAR_TOKEN` pour l'analyse SonarQube (RI-10).
6. Reprendre la liste de `PROJECT_STATUS.md` §3 (banc d'essai Groq, série de démarrages, validations restantes).

## 14. Adresses locales (réservées à 127.0.0.1)

- Application : http://localhost:8080. API : http://localhost:8000.
- Pile isolée de test : http://localhost:8081 (API 8001).
- Exécuteur du simulateur : 127.0.0.1:8765 (signé HMAC, inaccessible sans signature).
- SonarQube : http://localhost:9000.
