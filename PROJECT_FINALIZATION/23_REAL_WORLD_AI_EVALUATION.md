# 23 — Évaluation de l'IA sur des images réelles (Phase 6)

Date : 1er déc. 2026. Statut : **première évaluation réelle faite ; résultat défavorable**. Le modèle actuel ne détecte pas les fissures réelles. Aucun nouveau modèle n'est intégré.

## 1. Écart entre l'objectif initial et l'existant

| | Prévu (document initial) | Réalité |
|---|---|---|
| Modèle | Détection et segmentation des défauts de façades | Détection YOLO11 seulement (`yolo_saada_ft1.pt`) ; aucune segmentation |
| Classes | Défauts de bâtiments | `crack`, `leakage`, `abscission` (écaillage), `corrosion`, `bulge` |
| Données d'entraînement | Images de bâtiments | Images **simulées** (Gazebo, Résidence Saada) |
| Mesure annoncée | — | mAP50 = 0,690 sur des images simulées (04) : **ne dit rien du réel** |

## 2. Jeu réel utilisé

« Concrete Crack Images for Classification » (Özgenel, 2019) :
- **source officielle** : Mendeley Data, DOI 10.17632/5y9wdsg2zt.2 ;
- **licence CC BY 4.0**, lue dans l'API officielle ;
- SHA-256 de l'archive identique à celui publié ;
- 20 000 patchs avec fissure et 20 000 sans, en 227 × 227, tirés de **murs réels** de bâtiments du campus METU.

Provenance complète : `ai_evaluation/datasets/ozgenel_concrete_crack_v2/PROVENANCE.md`.

Ce jeu n'a pas de boîtes : l'évaluation se fait **au niveau de l'image**. Une image compte comme « fissure » si au moins une boîte `crack` dépasse le seuil. Le **mAP ne peut pas être calculé** sur ce jeu.

Il sert à l'évaluation **uniquement**. Les patchs viennent de 458 photos, sans table de correspondance : un découpage entraînement/test sans fuite est impossible.

Écartés :
- SDNET2018 : le site officiel refuse le téléchargement automatisé (403) ;
- miroirs Hugging Face : provenance invérifiable ;
- Roboflow : compte requis ;
- CODEBRIM : 36 Go.

## 3. Résultats mesurés

`yolo_saada_ft1.pt`, imgsz 640, RTX 4060. Script : `scripts/evaluation/eval_real_crack_patches.py`. Résultats : `ai_evaluation/real_world/ozgenel_ft1/` (`report.json`, `per_image.jsonl`).

| Seuil | Précision | **Rappel** | F1 | Faux positifs (taux) |
|---|---|---|---|---|
| 0,05 | 0,971 | **2,71 %** | 0,053 | 0,08 % |
| 0,25 | 0,971 | **0,34 %** | 0,007 | 0,01 % |
| 0,50 (seuil de vol) | 1,000 | **0,03 %** | 0,001 | 0 % |

- **ROC-AUC = 0,54**, presque le hasard (0,5), sur le score maximal `crack` de chaque image.
- La PR-AUC calculée (0,75) n'est pas interprétable ici : avec des classes équilibrées, la référence est 0,5, et la courbe est dominée par des seuils sans prédiction.
- Sur les 20 000 fissures réelles, 151 images reçoivent une boîte ≥ 0,25, toutes classes confondues. Classes prédites :

  | Classe | Images |
  |---|---|
  | `crack` | 67 |
  | `leakage` | 63 |
  | `bulge` | 22 |
  | `abscission` | 3 |

- **Faux positifs** sur 20 000 patchs sains, au seuil 0,25 :

  | Classe | Images |
  |---|---|
  | `leakage` | 14 |
  | `abscission` | 5 |
  | `crack` | 2 |

  Au seuil 0,50 : 2 `leakage` et 2 `abscission`.
- **Éclairage** : la luminance moyenne du patch sert d'approximation, le jeu ne décrit pas les conditions de prise de vue. Au seuil 0,25 :

  | Tiers | Rappel |
  |---|---|
  | Sombre | 0,24 % |
  | Moyen | 0,30 % |
  | Clair | 0,72 % |

- **Distance et angle** : non mesurables, le jeu ne les fournit pas.
- **Performances** :

  | Mesure | Valeur |
  |---|---|
  | Latence, lot de 1 | 8,7 ms (médiane), 21,7 ms (p95) |
  | Débit, lots de 64 | 132 images/s |
  | Mémoire GPU maximale | 2,77 Go |
  | Mémoire du processus | 1,68 Go |

## 4. Interprétation

- Le modèle **ne généralise pas** des images simulées vers des fissures réelles en gros plan. Ce n'est pas un problème de seuil : même à 0,05, le rappel reste sous 3 %.
- Biais possible du protocole : ces patchs sont des **gros plans**, la fissure traverse toute l'image, alors qu'en vol la caméra est à environ 2 m d'une façade entière. Mais un détecteur utile devrait au moins séparer les deux classes au niveau de l'image, ce qui n'est pas le cas (ROC-AUC 0,54).
- Conclusion honnête : la détection d'anomalies du projet est **validée en simulation seulement**. Sur données réelles, elle est **non fonctionnelle** en l'état. La revue humaine obligatoire reste la seule garantie avant toute publication.

## 5. Suite

1. Trouver un jeu réel **avec boîtes ou masques**, à licence vérifiée, de taille raisonnable. Seule une telle évaluation peut fournir mAP50, mAP50-95 et l'IoU de segmentation demandés.
2. Préparer un découpage sans fuite (par photo ou par bâtiment), puis comparer :
   - le modèle actuel ;
   - un YOLO ré-entraîné ;
   - un modèle de segmentation.
3. N'intégrer un modèle que s'il est meilleur sur un test indépendant **et** si les tests d'intégration passent.
4. `yolo_saada_ft1.pt` et `yolo_earthen_v11.pt` sont conservés, comme tous les poids.
