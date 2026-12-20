# 04 – Entraînement et MLflow

## Données

Aucun jeu annoté n'existait sur la machine. `training/build_dataset.py` le reconstruit à partir de 1 628 photos de vol **simulées**, de la pose enregistrée de la caméra et de la géométrie des défauts dans Blender (lancer de rayons, occultations comprises).

| Partie | Bâtiments | Photos | Défauts |
|---|---|---|---|
| Entraînement | B01–B08 | 804 | 224 |
| Validation | B09–B10 | 196 | 67 |
| Test | B11–B16 | 628 | 146 |

Un bâtiment n'appartient qu'à une partie : pas de fuite entre entraînement et test. Version du jeu : `89c7ba372026` (empreinte du contenu).
Contrôle indépendant avec les masques Blender : 417 boîtes sur 417 retrouvées, IoU médian 1,0, minimum 0,998.

> Ces mesures portent sur des photos de **simulation**. Elles ne disent rien de la performance sur de vraies façades.

## Entraînement complet du 19 décembre

[Exécution 50497518255](https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50497518255), [décision](evidence/mlflow/full/decision.json), [relevé de la machine](evidence/mlflow/full/resources.csv).

| Candidat (entraînement complet) | Durée | F1 (validation) | mAP50-95 (validation) |
|---|---|---|---|
| YOLO11n, poids COCO | 10 min 43 s | 0,754 | 0,511 |
| YOLO11s, poids COCO | 18 min 54 s | 0,772 | 0,551 |
| **YOLO11s, à partir du champion** | 13 min 30 s | **0,781** | **0,606** |

Le meilleur candidat est ensuite jugé sur les bâtiments de test :

| Mesure (test) | Ancien champion (v1) | Nouveau champion (v5) |
|---|---|---|
| Précision | 0,815 | **0,894** |
| Rappel | 0,696 | **0,723** |
| F1 | 0,751 | **0,799** |
| mAP50 | 0,724 | **0,810** |
| mAP50-95 | 0,483 | **0,589** |

Versions suivantes, entraînements rapides du pipeline :

| Version | F1 | mAP50 | mAP50-95 | Décision |
|---|---|---|---|---|
| v6 | 0,805 | 0,811 | 0,584 | promue par l'ancienne règle, puis v5 rétablie |
| v7 | 0,806 | 0,811 | 0,570 | promue par l'ancienne règle, puis v5 rétablie |
| v8, v9 | 0,805 | 0,811 | 0,584 | [refusées](evidence/mlflow/refus_v8.txt) par la règle renforcée : mAP50-95 inférieur à celui de v5 |

| mAP50 par classe | v1 | v5 |
|---|---|---|
| Fissure | 0,931 | 0,931 |
| Fuite | 0,966 | 0,939 |
| Abscission | 0,845 | 0,942 |
| Renflement | 0,616 | 0,649 |
| Corrosion | 0,259 | 0,590 |

La version 5 respecte toutes les règles et a été promue automatiquement ; la version 1 est conservée. Seule la fuite recule légèrement, dans la tolérance de 0,10. La corrosion reste le point faible : rappel de 0,179, donc 82 % des défauts manqués.

Machine pendant l'entraînement : 79 °C au maximum, 4,9 Go de VRAM, au moins 8,7 Go de RAM libres.

## Ancien champion (version 1), en détail

Mesuré sur la partie test :

| Classe | Précision | Rappel | F1 | mAP50 | mAP50-95 |
|---|---|---|---|---|---|
| **Toutes** | **0,815** | **0,696** | **0,751** | **0,724** | **0,483** |
| Fissure | 0,945 | 0,933 | 0,939 | 0,931 | 0,725 |
| Fuite | 0,781 | 1,000 | 0,877 | 0,966 | 0,649 |
| Abscission | 0,887 | 0,783 | 0,832 | 0,845 | 0,616 |
| Renflement | 0,915 | 0,594 | 0,720 | 0,616 | 0,308 |
| Corrosion | 0,546 | 0,172 | 0,262 | 0,259 | 0,120 |

## Règle de promotion

1. Le meilleur candidat est choisi sur la **validation** (mAP50-95 puis F1).
2. Il est jugé une seule fois sur le **test** : F1 ≥ 0,67, mAP50 ≥ 0,65, mAP50-95 ≥ 0,43, rappel ≥ 0,62.
3. Il doit égaler ou dépasser le champion en mAP50 et en F1, sans perdre plus de 0,10 de mAP50 sur une classe.
4. Promu : nouvelle version et alias `champion`. Refusé : version conservée avec le statut `refused`, le champion reste servi.
5. Si aucun modèle, champion compris, ne respecte les seuils, le job échoue et bloque le déploiement.

Le seuil F1 ≥ 0,90 du TP vaut pour Iris. Ici les planchers sont à environ 10 % sous la référence mesurée, car le test ne contient que 146 défauts. **Choix à valider avec le professeur.**

## Suivi

MLflow écoute sur `127.0.0.1:5000` seulement (service utilisateur `residia-mlflow`). Chaque candidat enregistre : version du jeu, hyperparamètres, courbes, matrices de confusion, poids, durée, CPU, RAM et GPU, métriques globales et par classe.

| Mode | Contenu | Durée |
|---|---|---|
| `quick` | 1 photo sur 4, quelques époques, 2 candidats : prouve la chaîne | environ 1 min |
| `full` | 100 époques au plus, 3 candidats, RTX 4060 | 45 min environ, lancé à la main |

L'entraînement ne démarre que si le code, la configuration ou les données changent (`training_needed.sh`).

Captures : [exécutions](evidence/mlflow/experiment_runs.png), [registre](evidence/mlflow/registry.png).

Sources : [alias MLflow](https://mlflow.org/docs/latest/ml/model-registry/workflow/), [Ultralytics et MLflow](https://docs.ultralytics.com/integrations/mlflow).
