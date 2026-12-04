# Remise : intégration du modèle IA (projet IA indépendant)

**Statut scientifique : HORS PÉRIMÈTRE — PROJET IA INDÉPENDANT.** `yolo_saada_ft1.pt` n'est PAS validé sur fissures réelles (ISS-56 : rappel 0,34 % au seuil 0,25).

## Remplacer le modèle
1. Déposer le `.pt` dans `models/yolo/` sans écraser les existants.
2. Modifier `yolo_weights_path` (et seuils si besoin) dans `src/uas_earthen_inspection/config/inspection_params.yaml`.
3. Lancer une mission courte : `run_full_inspection.sh` refuse des poids absents ou vides.

## Contrat (lecture du code, non essayé avec un autre modèle)
- Modèle **de détection** Ultralytics, boîtes sur CUDA, image BGR uint8.
- Les noms de classes sont conservés sans remappage ; écart au manifeste = avertissement.
- Les masques d'un modèle de segmentation ne sont pas exploités (seules les boîtes le sont).
- AppDrone importe `class_name` et `confidence` tels quels, en « à revoir » ; catégorie « other ».
- GPU RTX 4060 exigé (`require_rtx`), pas de repli CPU.
