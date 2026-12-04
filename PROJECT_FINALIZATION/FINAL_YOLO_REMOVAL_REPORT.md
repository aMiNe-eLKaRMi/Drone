# FINAL_YOLO_REMOVAL_REPORT — retrait de YOLO de l'architecture active du simulateur

Date : 4 déc. 2026. Dépôt : `Autonomous-Drone-Inspection`.

## 1. Décision

Le drone n'effectue plus aucune inférence de défauts à bord. Les photos sont analysées **après le vol** dans AppDrone (FastAPI + Groq ; voir FINAL_GROQ_INTEGRATION_REPORT.md), puis validées par un humain. Les poids, jeux de données, points de contrôle et résultats YOLO sont **conservés** : les anomalies historiques gardent leur provenance (`yolov11_prediction`).

## 2. Audit des dépendances (avant retrait)

Chaîne de capture : `path_follower` → `capture_request` → `per_waypoint_capture_node` → `captured_frame/depth` → **nœud de détection** → `/inspection/inference_result` et `/inspection/detections` → `ManagedInspection` → `capture_complete` → `path_follower`.

La navigation attend seulement un **accusé de capture** sur `/inspection/detections` (même vide) et le champ `valid` de `/inspection/inference_result`. Aucune autre logique ne lit les boîtes de détection. Les revisites en vol, déclenchées par des détections, deviennent des revisites proposées après le vol à partir des anomalies validées (`GET /api/ai/findings/{id}/revisit-proposal`).

## 3. Changements

| Zone | Avant | Après |
|---|---|---|
| Nœud ROS | `detection_node` (YOLO/VLM, CUDA RTX obligatoire) | `capture_validation_node` : appariement RGB-D, `InspectionFrameGate` inchangé, mêmes sujets, `onboard_inference: false`, Detection2DArray vide |
| Lanceur | `detector_backend:=yolo`, paramètres YOLO | supprimés (`detector_output_topic` conservé) |
| `run_full_inspection.sh` | contrôle des poids, `check_gpu_runtime.py`, attente « Successfully loaded YOLOv11 », `yolo.log` | contrôles supprimés ; attente « Capture validation ready » ; `perception.log` ; étape `capture_validation_ready` |
| Configs (`inspection_params.yaml`, 4 environnements) | bloc `yolo`, `detector_backend` | supprimés ; JSON/YAML relus avec succès |
| Rapports | `frames_valid_for_yolo` | `frames_valid` ; les anciens runs restent lisibles (repli sur l'ancienne clé et sur `yolo.log`) |
| Provenance des anomalies en vol | `yolov11_prediction` | `post_flight_analysis` |
| Image Docker du simulateur | torch 2.7.1+cu128, torchvision, ultralytics (≈ 6 Go) | retirés ; nouvelle étiquette `uas/sim_stack:capture_only_20261204`, `latest` conservée |

Archive : `archive/onboard_detection_20261204/` (détails dans CLEANUP_INVENTORY.md).

## 4. Tests

| Suite | Résultat |
|---|---|
| Paquet ROS (`src/uas_earthen_inspection/test`, dans `uas_sim`) | **72/72** réussis (75 avant : test GPU archivé ; 4 cas de boîtes mal formées remplacés par 2 cas d'accusé de capture) |
| Simulateur (`tests/`, dans `uas_sim`) | **515 réussis, 1 ignoré** |
| Nouveaux tests | une image rejetée est accusée `valid=false` sans modèle ; RGB attend sa profondeur ; toute exposition valide est accusée sans détection ; lecture des runs antérieurs (`frames_valid_for_yolo`) |

## 5. Points restants

| Élément | Statut |
|---|---|
| Code et tests | VALIDÉ |
| Image sans torch : 12 démarrages + 1 vol ciblé | NON VALIDÉ (image en construction) |
| Performances avant/après (CPU, mémoire, temps de démarrage, §12) | NON VALIDÉ : mesure à faire pendant les démarrages avec la nouvelle image |
| Documentation historique (`docs/`) qui cite YOLO | HORS PÉRIMÈTRE : conservée comme trace scientifique |

## 6. Statut global : **PARTIELLEMENT VALIDÉ**
