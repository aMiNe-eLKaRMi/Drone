# 04 — Évaluation réelle de l'IA (détection de défauts)

Date : 29–30 nov. 2026. Toutes les valeurs ci-dessous sont **mesurées**. Les métriques de l'ancienne « Table 4 » ne l'étaient pas (ISS-04).

## 1. Constat de départ

- **Modèle déployé** : `models/yolo/yolo_earthen_v11.pt`, Ultralytics YOLO11s **détection** (pas de segmentation).
  - Base `yolo11s.pt`, 50 époques, entraîné le 29 août 2026.
  - Données : `unified_defects.yaml`, **absent** de la machine.
  - Classes : crack, leakage, abscission, corrosion, bulge.
- **Jeux de données** `data/SDNET2018`, `data/MBDD2025`, `data/evaluation_set` : **vides** (ici et dans `adi_nav_repair_worktree`). Aucune image d'entraînement n'a été retrouvée ; `C:\Users\elkarmi\ResidenceSaadaSynthetic` ne contient que la scène Blender et ses exports.
- **Écart avec le PDF** : il annonçait YOLOv11n-seg (segmentation). Le modèle réel fait de la détection par boîtes. Les classes du PDF et de `data/earthen_defects.yaml` (structural_crack, surface_erosion, moisture_stain) **ne correspondent pas** à celles du modèle. Les classes du modèle sont exactement celles de la scène Saada.

## 2. Vérité terrain indépendante

| Source | Contenu |
|---|---|
| Scène Blender `residence_preview.blend` (Blender 5.2.2, lancé en lecture seule, jamais sauvegardé) | Attribut de face **`defect_instance`** sur les maillages `Facade_*`, `Doublage_*`, `Details_*` : 150 instances, chacune avec ses triangles en coordonnées monde |
| Concordance des repères | Repères d'appartements Blender ↔ odom : écart max **2,2 × 10⁻⁶ m** ; centroïde des défauts ↔ métadonnées : médiane 0,09 m |
| Photos évaluées | **1 628 photos réelles de vol** (DataSum, lecture seule) avec leur pose d'exposition (`camera_pose`, repère odom du run) et `world_to_odom` du run |
| Intrinsèques | `camera_profile.json` : 1280×720, fx = fy = 834,06, cx = 640, cy = 360 |

**Projection et visibilité.**
- La visibilité est mesurée par **lancer de rayons dans Blender**, sur la scène complète (balcons, corniches, bâtiments voisins), avec 48 points échantillonnés par défaut.
- Une boîte est étiquetée si ≥ 50 % du défaut est visible et si elle mesure au moins 6 px.
- Les cas visibles entre 15 et 50 % sont « ambigus » : une détection qui les recouvre n'est comptée ni juste ni fausse.

**Contrôle visuel.** La boîte « crack » recouvre exactement la fissure visible (`ai_evaluation/check/grid4.jpg`). Sur la photo, les défauts confirmés par le modèle tombent dans les boîtes de vérité terrain de même classe.

**Résultat.** 417 boîtes étiquetées (crack 50, leakage 111, abscission 69, corrosion 84, bulge 103) et 256 cas ambigus, sur 1 628 images.

**Découpage par bâtiment** (aucun bâtiment partagé entre les ensembles) :

| Ensemble | Bâtiments | Images | Défauts |
|---|---|---:|---:|
| Entraînement | B01–B08 | 804 | 232 |
| Validation (arrêt anticipé, choix du seuil) | B09–B10 | 196 | 49 |
| **Test tenu à l'écart** | B11–B16 | 628 | 136 |

## 3. Résultats

### 3.1 mAP (Ultralytics 8.4.183, imgsz 640, conf 0,001, IoU 0,6), test B11–B16

| Modèle | Précision | Rappel | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|
| `yolo_earthen_v11.pt` (déployé jusqu'ici) | 0,418 | 0,018 | **0,0021** | 0,0014 |
| `yolo_saada_ft1.pt` (fine-tune) | 0,707 | 0,724 | **0,690** | **0,453** |

Sur les 1 628 images complètes, le modèle d'origine obtient mAP50 = 0,002 et rappel = 0,009. Il ne produit que 20 détections au-delà de conf 0,25 sur 5 558 au total.

**Fine-tune par classe** (test) :

| Classe | P | R | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|
| crack | 0,817 | 0,923 | 0,815 | 0,630 |
| leakage | 0,701 | 0,941 | 0,859 | 0,596 |
| abscission | 0,758 | 0,853 | 0,843 | 0,583 |
| corrosion | 0,690 | 0,352 | **0,421** | 0,204 |
| bulge | 0,569 | 0,552 | **0,514** | 0,251 |

### 3.2 Point de fonctionnement en vol (`scripts/analysis/eval_detector_operational.py`)

Appariement glouton, même classe, IoU ≥ 0,5. Ambigus ignorés.

| Modèle / seuil | Jeu | TP / FP / FN | Précision | Rappel | F1 | FP / image | Rappel < 8 m | Rappel ≥ 8 m |
|---|---|---|---:|---:|---:|---:|---:|---:|
| ancien, 0,5 | test | 0 / 1 / 136 | 0 | 0 | 0 | 0,002 | 0 | 0 |
| ft1, 0,5 (réglage actuel) | test | 74 / 9 / 62 | 0,892 | 0,544 | 0,676 | 0,014 | 0,698 | 0,28 |
| ft1, 0,3 | test | 81 / 10 / 55 | 0,890 | 0,596 | 0,714 | 0,016 | — | — |
| ft1, 0,5 | validation | 19 / 21 / 30 | 0,475 | 0,388 | 0,427 | 0,107 | — | — |
| ft1, 0,3 | validation | 24 / 27 / 25 | 0,471 | 0,490 | 0,480 | 0,138 | — | — |

**Variabilité forte selon le bâtiment.**
- Sur la validation, 24 des 25 faux positifs à conf ≥ 0,3 sont sur **B09**, sur les arêtes de menuiseries des loggias (`rosbags/ai_eval_20261129/fp_check/`).
- C'est un style architectural absent de l'entraînement ; aucun défaut de la vérité terrain n'est à ces endroits. La précision passe ainsi de 0,47 (B09–B10) à 0,89 (B11–B16).

**Choix du seuil.** Sur la validation seulement, le F1 vaut 0,48 à 0,3 contre 0,43 à 0,5. Le seuil en vol reste **0,5** pour l'instant : l'abaisser change le comportement des revisites et doit d'abord être validé en vol (ISS-22).

### 3.3 Performances

| Mesure | Valeur |
|---|---|
| Inférence | 2,8–2,9 ms/image (RTX 4060 Laptop, imgsz 640, lots de 8) |
| Prétraitement + post-traitement | ≈ 1,1 ms |
| Mémoire GPU de l'évaluation | 320 Mo |
| Entraînement | 41 époques (arrêt anticipé, patience 20), 0,111 h, 4,1 Go de VRAM |

## 4. Déploiement

- `models/yolo/yolo_saada_ft1.pt` (sha256 `cc7f9cc66c980b8b…`) est ajouté. `yolo_earthen_v11.pt` (`f855bd3661fe45b2…`) est **conservé**.
- `src/uas_earthen_inspection/config/inspection_params.yaml` : `yolo_weights_path` pointe vers `yolo_saada_ft1.pt`, avec un commentaire qui cite cette preuve.
- À valider en vol : chargement du modèle, détections importées, localisation (ISS-06, ISS-22).

## 5. Limites (à ne pas masquer)

1. **Images simulées uniquement.** Aucune image réelle n'est disponible : aucune performance n'est démontrée sur des façades réelles.
2. **Même générateur de scène.** Les bâtiments de test sont distincts, mais les textures de défauts sortent du même générateur procédural. La généralisation à d'autres défauts reste optimiste.
3. **Petits effectifs.** Test : 136 défauts (13 cracks seulement). Validation : 49. Les intervalles de confiance sont larges.
4. **Distance.** Le rappel tombe à 0,28 au-delà de 8 m : défauts lointains sur les bâtiments voisins.
5. **Classes faibles.** `corrosion` (sur des menuiseries métalliques) et `bulge` (défaut de relief, peu visible en rendu plat).
6. **Segmentation** (YOLO11n-seg du PDF) : non évaluée. Des masques pourraient être produits par la même projection (polygones des triangles visibles) ; expérience à faire si la segmentation est un objectif.

## 6. Reproductibilité

- Scripts Blender (`list.py`, `attrs.py`, `export_defects.py`, `gt_project.py`) dans `C:\Users\elkarmi\AppData\Local\Temp\claude_eval\` (sorties copiées dans `/home/amine/Project/ai_evaluation/blender/`).
- Jeu YOLO et découpage : `Autonomous-Drone-Inspection/rosbags/ai_eval_20261129/{dataset,split}/`.
- Sorties Ultralytics : `val_baseline*`, `train_ft1`, `val_ft1_testsplit`.
- Prédictions : `preds_*.json` ; métriques opérationnelles : `operational_*.json`.
- Graine 42, `deterministic=True`.

**À faire** : consigner les scripts Blender dans le dépôt (`scripts/evaluation/`).

## 7. Analyse des erreurs (30 nov., test B11–B16, `yolo_saada_ft1.pt`, seuil 0,5)

Script reproductible : `scripts/evaluation/analyze_detector_errors.py`. Appariement identique à 3.2. Sortie : `rosbags/ai_eval_20261129/operational_errors_ft1_test.json`. Totaux cohérents avec 3.2 : 74/136 trouvés, 9 faux positifs.

**Rappel par classe**

| Classe | Trouvés / total | Rappel |
|---|---:|---:|
| leakage | 31/34 | 0,91 |
| crack | 10/13 | 0,77 |
| abscission | 16/22 | 0,73 |
| bulge | 13/29 | 0,45 |
| **corrosion** | **4/38** | **0,11** |

**Rappel par distance caméra–défaut**

| Distance | Trouvés / total | Rappel |
|---|---:|---:|
| 4–6 m | 58/82 | 0,71 |
| 6–8 m | 2/4 | 0,50 |
| ≥ 12 m | 14/50 | 0,28 |

Il n'y a aucun cas entre 0 et 4 m ni entre 8 et 12 m dans ce jeu. Le plan de vol photographie à 4–6 m ; les défauts lointains sont ceux des bâtiments voisins.

**Rappel par taille apparente** (√aire de la boîte)

| Taille | Trouvés / total | Rappel |
|---|---:|---:|
| < 24 px | 4/22 | 0,18 |
| 24–48 px | 10/27 | 0,37 |
| 48–96 px | 3/16 | 0,19 |
| ≥ 96 px | 57/71 | 0,80 |

**Les petits défauts sont le point faible principal.**

**Classe × distance (faux négatifs dominants)**
- `corrosion` : 0/9 à 4–6 m et 4/29 au-delà de 12 m. Elle est manquée même de près : ce sont des traces sur menuiseries métalliques, de faible contraste en rendu.
- `bulge` : 12/17 à 4–6 m, mais 1/12 au-delà de 12 m. C'est un défaut de relief, invisible de loin sans ombre portée.
- `leakage` : 22/23 à 4–6 m et 9/9 au-delà de 12 m. C'est la classe la plus robuste.

**Faux positifs** : 9, tous sur le **fond**.
- Aucune confusion de classe sur un vrai défaut, aucun doublon.
- Répartition : 3 leakage, 2 crack, 2 abscission, 2 bulge.
- Scores de 0,53 à 0,83.
- Sur la validation, on a vu au §3.2 qu'ils se concentrent sur les menuiseries de B09.

**Non évaluable avec ces données (dit explicitement)**
- **Éclairage** : la scène a un seul soleil fixe, donc aucune variation à mesurer.
- **Angle de vue** : le plan photographie les façades de face (normale ± faible angle). Une analyse demanderait des prises obliques, qui n'existent pas dans ce jeu.
- **Généralisation à plusieurs scènes** : un seul générateur de scène (limite 2 du §5).

**Pistes, par ordre de rendement attendu**
1. Rapprocher les prises des petits défauts ou réduire la distance de prise : plus de 96 px donne un rappel de 0,80. La revisite à 2–3 m existe déjà pour les candidates.
2. Augmenter les exemples de `corrosion` et de `bulge` à l'entraînement : variation d'éclairage et d'angle dans la scène Blender, en dehors des bâtiments de test.
3. Inférer en `imgsz` 960 ou 1280 au lieu de 640, pour les boîtes < 48 px (coût GPU à mesurer).

Aucun nouveau modèle n'a été entraîné. Le modèle opérationnel n'est remplacé que si un modèle fait mieux sur un jeu indépendant.

## 8. Données réelles publiques (recherche du 30 nov., sources officielles)

| Jeu | Licence (source) | Contenu | Utilité ici |
|---|---|---|---|
| SDNET2018 (Utah State Univ., DOI 10.15142/T3TD19) | **CC BY 4.0** (Digital Commons USU) | Plus de 56 000 patchs de béton fissuré ou sain (tabliers, murs, chaussées). Classification, pas de boîtes. | Test **indépendant et réel** du rappel « crack » et des faux positifs sur béton sain, au niveau du patch |
| Roboflow Universe « Facade Defects Detection » | **CC BY 4.0** (page du jeu) | Boîtes : fissures, délamination, salissures | Seul jeu de façades **en boîtes** à licence claire. Contenu et qualité à vérifier avant usage. |
| dacl10k (WACV 2024) | **CC BY-NC 4.0** selon le supplément officiel. Un miroir indique CC BY 4.0 : se fier à la source officielle. | 9 920 images de ponts, segmentation, 12–13 dégâts | Évaluation et segmentation **non commerciales** seulement |
| CODEBRIM (Zenodo 2620293) | Licence propre (à lire sur Zenodo) | 1 590 images, 5 354 boîtes, 5 défauts de béton, 36,4 Go | Trop volumineux. Licence à vérifier avant tout téléchargement. |
| BFD-UAV2K (Hugging Face) | **Pas encore publiée** | Façades par drone, 2 000 images, 1 classe | À ne pas utiliser avant publication de la licence |

**Rien n'a été téléchargé à ce stade.** Les classes du modèle (crack, leakage, abscission, corrosion, bulge) ne correspondent qu'en partie à celles de ces jeux : seule `crack` est commune à tous. Un test réel honnête porterait d'abord sur `crack` seul, avec SDNET2018.

Sources :
- [SDNET2018 — Digital Commons USU](https://digitalcommons.usu.edu/all_datasets/48)
- [Facade Defects Detection — Roboflow Universe](https://universe.roboflow.com/utp-drone/facade-defects-detection-jnkrf)
- [dacl10k — supplément WACV 2024](https://openaccess.thecvf.com/content/WACV2024/supplemental/Flotzinger_dacl10k_Benchmark_for_WACV_2024_supplemental.pdf)
- [CODEBRIM — Zenodo](https://zenodo.org/records/2620293)
- [BFD-UAV2K — Hugging Face](https://huggingface.co/datasets/RealUAV-SD/UAV2K)
