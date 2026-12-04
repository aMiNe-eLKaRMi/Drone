# CLEANUP_INVENTORY — inventaire de nettoyage (4 déc. 2026)

Règle appliquée : en cas de doute, on conserve le fichier. Ici, rien n'a été supprimé. Les éléments retirés de l'architecture active ont été **déplacés** (`mv`) dans une archive identifiable, avec empreintes SHA-256 avant et après.

## 1. Fait : archivage réversible

| Élément | Destination | Vérification | Statut |
|---|---|---|---|
| `detection_node.py`, `rag_knowledge_base.py`, `gpu_runtime.py` (paquet ROS) | `Autonomous-Drone-Inspection/archive/onboard_detection_20261204/ros_package/` | SHA256SUMS.before = .after | VALIDÉ |
| `check_gpu_runtime.py`, `verify_yolo_gpu.py`, `audit_capture_chain.py`, `replay_capture_validation.py` | `…/archive/onboard_detection_20261204/scripts/` | idem | VALIDÉ |
| Section YAML du détecteur (`inspection_params.yaml`) | `…/inspection_params.detection_section.yaml` | contenu d'origine | VALIDÉ |
| Test GPU/RTX (`require_rtx`) | `…/archive/onboard_detection_20261204/tests/test_gpu_runtime.py` (non collecté) | — | VALIDÉ |

Pour revenir en arrière : remettre les fichiers à leur place avec `mv`. Copies d'avant modification : `backups/20261204_groq_session/`.

## 2. Conservé volontairement (protégé par la mission)

| Élément | Taille | Raison |
|---|---|---|
| `Autonomous-Drone-Inspection/rosbags/` (133 entrées) | 53 Go | rosbags, preuves historiques, campagne et banc d'essai |
| `rosbags/map_cache` | 5,5 Go | cache de cartes réutilisé par les lancements (régénérable mais coûteux) |
| `models/yolo`, `models/embeddings` | 37 Mo | poids YOLO et points de contrôle (interdit de les supprimer) |
| DataSum (1 628 photos) | — | photos originales |
| Scripts d'entraînement et d'évaluation YOLO (`scripts/train_yolov11.py`, `scripts/evaluation/*`) | — | reproductibilité des résultats historiques ; s'exécutent dans l'image `uas/ai_stack` |
| Volumes Docker et bases de données | — | données |

## 3. Candidats sans valeur, régénérables : laissés en place

| Élément | Quantité | Décision |
|---|---|---|
| `*.pyc` et `__pycache__` (hors Git, ignorés) | 57 (AppDrone), 217 (simulateur) | Gain négligeable (quelques Mo) ; régénérés à chaque exécution. Conservés. |
| Fichiers `*.orig`, `*.rej`, `*~`, `*.swp` | 0 | — |

## 4. Candidats à décider par l'utilisateur (non traités)

| Élément | Espace concerné | Précondition |
|---|---|---|
| Anciennes étiquettes d'images de retour arrière `residia-*:before_*_2026113x/12010x` (≈ 30 étiquettes) | Couches en grande partie partagées ; gain réel à mesurer | Garder au moins `before_groq_20261204` et `pre_20261204`. Utiliser `docker image rm <tag>` (jamais `prune`), avec accord. |
| `uas/sim_stack:latest` (18,6 Go) après adoption de `no_onboard_ai_20261204` | ≈ 6 Go de paquets torch/CUDA | Seulement après 12 démarrages et 1 vol validés avec la nouvelle image, et avec accord. |
| `requirements.txt` du simulateur (transformers, bitsandbytes, accelerate) | — | Concerne le volet VLM historique ; conservé comme documentation de l'outillage hors ligne. |

## 4 bis. Nettoyage du code (4 déc. 2026, après-midi)

Chaque suppression a été vérifiée avant d'être appliquée :
- aucun autre module ni test ne réimporte le nom supprimé (recherche dans `app/`, `tests/`, `alembic/`, `scripts/`, `src/`) ;
- aucune importation n'est faite pour ses effets de bord ;
- les suites de tests restent vertes.

| Dépôt | Élément | Décision |
|---|---|---|
| AppDrone backend | 29 importations inutilisées et 1 redéfinition (access, api, business, presentation, report_versions, seed_v2, services, simulator, workflows) | supprimées |
| AppDrone backend | `root = db.scalar(… with_for_update())` dans `business.py` | variable retirée ; **requête conservée** (verrou de ligne), avec un commentaire |
| AppDrone backend | `seed.py` : `enumerate` inutile ; `zip` sans `strict` | corrigés (`strict=True` : 12 appartements et 12 clients, garanti par construction) |
| AppDrone backend | `urlopen` sur l'URL de l'exécuteur | schéma limité à http/https par la configuration (test ajouté) |
| Simulateur | 50 importations inutilisées ou en double (`ros_guard.py` importait numpy deux fois) | supprimées |
| Simulateur | variables mortes sans effet de bord (`plan`, `landed`, `truth`, `local`, `now`, `size`, `crack`, `scatter`, `stamp`, `t0`, `qos_be`, `topic_lock`, `state_before`, `out`) | supprimées |
| Simulateur | références conservées pour maintenir un abonnement ROS ou un écouteur TF (`listener`, `subscriptions`, `subscription`) | **conservées**, renommées `_…` avec un commentaire ; les supprimer aurait introduit un bug (abonnement détruit par le ramasse-miettes) |
| Simulateur | `shell=True` dans `api_mission_validation.py` | remplacé par des listes d'arguments fixes ; URL de base validée |
| Simulateur | chemins `/tmp` codés en dur (`maze_navigator`, `navigation_launch`, `managed_inspection`) | `tempfile` (répertoire unique pour la base RTAB-Map de secours) |
| Simulateur | analyse XML de fichiers SDF locaux (5 emplacements) | conservée et annotée : fichiers générés par le dépôt ; l'ElementTree de la bibliothèque standard ne résout pas les entités externes |
| Simulateur | `build_clip_embeddings.py` (téléchargements Hugging Face sans révision épinglée) | conservé : outil historique du volet VLM, exécuté uniquement dans `uas/ai_stack` ; épingler une révision demande un accès réseau vérifié (à faire si l'outil est réutilisé) |

## 4 ter. Images Docker

| Élément | Décision |
|---|---|
| `uas/sim_stack:capture_only_20261204` (reconstruction complète, 7,37 Go) | **supprimée** (`docker image rm`, étiquette créée par cette session). Elle était défectueuse : 462 paquets système différaient et EKF2 ne recevait aucune donnée (3 démarrages sur 3 en échec). Preuves gardées : `evidence/ros_startup/sim_build_capture_only_20261204.log`, `pk_latest.txt`, `pk_new.txt`. Reproductible depuis le Dockerfile. |
| `uas/sim_stack:no_onboard_ai_20261204` (7,38 Go) | créée à partir de `latest` : désinstallation de torch, torchvision, triton, ultralytics, des wheels CUDA et de polars, puis aplatissement. Les 1 817 paquets système sont identiques à ceux de `latest`. En validation. |
| `uas/sim_stack:latest` (18,6 Go) | conservée (retour arrière) |
| Cache de construction Docker (34,5 Go, dont 20,8 récupérables) | **non purgé** (commande interdite sans accord) ; décision de l'utilisateur |

## 4 quater. Nettoyage demandé par l'utilisateur (4 déc. 2026, soir)

Décisions explicites de l'utilisateur. Inventaire des références avant suppression : `evidence/storage_before_cleanup_20261204/`.

| Élément | Décision |
|---|---|
| 125 runs `full_inspection_*` (44 Go) | **18 conservés**, déplacés dans `/home/amine/Drone_fichiers_locaux/runs_preuves/` : les 5 cités dans les rapports, la série de 12 démarrages et les 2 tentatives du vol de validation. **107 supprimés** (42 Go). 32 d'entre eux étaient référencés par la base de production, mais les 4 706 pièces jointes sont des copies dans le stockage de l'application : rapports et photos intacts ; seules les vidéos et cartes des anciennes sorties disparaissent des pages de mission. |
| DataSum (1 628 photos) | **Supprimé.** La galerie archivée est retirée de l'application : `archive_gallery.py`, `ArchivedGallery.tsx`, montage `/simulator/datasum`, source « archive » de l'analyse Groq. Les tests sont adaptés (source « run »). |
| `PROJECT_FINALIZATION/dev_iss45` | supprimé : copie de développement identique au dépôt, déjà appliquée le 3 déc. ; `evidence/iss45_return_planning/run_wide.sh` pointe désormais vers le dépôt. |
| `PROJECT_FINALIZATION/dev_venv` | supprimé : environnement Python régénérable (numpy, scipy, PyYAML, pillow, libarchive-c). |
| `adi_nav_repair_worktree/` | supprimé : worktree orphelin du 9 novembre ; aucun fichier plus récent que le dépôt ; ses scripts YOLO sont déjà archivés. |
| Scripts obsolètes | supprimés (historique Git) : `audit_px4_height.py`, `export_frame_residuals.py`, `fit_frame_geometry.py` (enquête ponctuelle des 8 et 9 nov.), `run_maze_mission.sh` (remplacé par `_v2`), `run_maze_analysis.sh`. |
| Anciens `.git`, `px4_reference_archive_20261109` | déplacés dans `Drone_fichiers_locaux/archives/`. |
| Copies de sécurité | `.env`, cartes `.glb`, `backups/`, `map_cache` copiés dans `Drone_fichiers_locaux/`. |

## 5. Statut

Nettoyage : **PARTIELLEMENT VALIDÉ**. L'archivage du code de détection embarquée est fait et vérifié. Aucune suppression sans accord. Le gain d'espace significatif (anciennes images) attend la décision de l'utilisateur.
