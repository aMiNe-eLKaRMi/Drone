# 10 — Performances et stockage

Date : 30 nov. 2026. Ce document ne contient que des mesures. **Aucun fichier n'a été supprimé.**

## 1. Stockage (mesuré)

| Emplacement | Taille / libre |
|---|---|
| Disque WSL `/` (ext4) | 140 Go utilisés, **816 Go libres** |
| **Windows `C:`** (contient les VHDX de WSL et de Docker Desktop) | 864 / 953 Go, **90 Go libres (91 % plein)** |
| `Autonomous-Drone-Inspection/rosbags` | 20 Go (18 runs `full_inspection_*`, `app_missions` 164 Mo, `ai_eval_20261129` 244 Mo, liens physiques) |
| `AppDrone` | 883 Mo |
| `PROJECT_FINALIZATION` (sauvegardes de l'étape 0) | 1,8 Go |
| Docker : images | 54,4 Go (7,1 Go récupérables) |
| Docker : volumes | 35,7 Go (11 Go non attachés) |
| Docker : cache de build | 28,7 Go (19,2 Go récupérables) |

**Contrainte réelle : le disque `C:`.**
- Les VHDX grossissent sur `C:`, et libérer de la place *dans* WSL ou Docker ne réduit pas le fichier sans compactage.
- Seul candidat démontrablement régénérable : le **cache de build Docker** (19,2 Go récupérables, via `docker builder prune`). Il n'a pas été vidé.
- Les volumes « non attachés » ne sont **pas** touchés : interdiction de `docker volume prune`, et ils peuvent contenir des bases.
- Aucun `full_inspection_*` n'a été supprimé. Ce sont des preuves de validation : DataSum, checkpoint `c880868e…`, runs cités dans les rapports.

## 2. Pré-contrôle des ressources avant un vol (nouveau)

`scripts/navigation/resource_preflight.py` s'exécute dans `run_full_inspection.sh`, avant le démarrage du simulateur, **et** avant chaque sortie d'une campagne (`saada_sorties.py`). Il refuse de démarrer (code 2, checkpoint inchangé) si :

| Mesure | Seuil par défaut | Raison |
|---|---|---|
| `MemAvailable` | **10 500 Mo** | Garde en vol à 3 500 Mo + 6 600 Mo réellement consommés par une sortie (vol du 30 nov. en rendu logiciel : 10 232 → minimum 3 613 Mo) + 400 de marge. Le premier seuil (6 500) était trop bas. |
| Disque des runs | 10 Go | Sacs ROS de 0,2 à 0,9 Go par run |
| `C:` | 15 Go | Croissance des VHDX |
| Mémoire GPU libre | 2 000 Mo | YOLO, plus le rendu |
| Entraînement YOLO en cours | refus | « Pas d'entraînement pendant un vol » |

- Les seuils sont réglables par variables d'environnement, mais le contrôle ne peut pas être désactivé. Il mesure seulement et ne libère rien.
- 6 tests. Mesure avant vol : 11 282 Mo → accepté.

**Correction associée** : le lanceur vérifiait la présence de `yolo_earthen_v11.pt` (l'ancien modèle). Il vérifie maintenant le fichier réellement configuré (`yolo_weights_path`, soit `yolo_saada_ft1.pt`).

## 3. Performances de l'IA

- Inférence : 2,8–2,9 ms par image, plus environ 1,1 ms de pré- et post-traitement (RTX 4060 Laptop, imgsz 640).
- Mémoire GPU de l'évaluation : 320 Mo. Détail dans 04.

## 4. Mémoire de la simulation

Voir 03 §2 (ISS-02). En rendu GPU, la croissance de Gazebo est d'environ 320 Mo/min en vol. En **rendu logiciel**, elle tombe à **16 Mo/min** (validé en vol) pour environ 1,5 cœur CPU de plus. Le nœud YOLO prend 0,8 Go une seule fois, à sa première inférence (ce n'est pas une fuite).
