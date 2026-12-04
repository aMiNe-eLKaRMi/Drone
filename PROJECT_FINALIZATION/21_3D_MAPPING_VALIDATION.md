# 21 — Cartographie 3D (Phase 4)

Date : 1er déc. 2026. Statut : **export, analyse et affichage implémentés et testés ; aucune carte de vol encore mesurée**. Jusqu'ici, aucun run ne conservait la carte OctoMap.

## 1. Constat

- **OctoMap** tourne dans tous les vols avec caméra de profondeur : 0,2 m, repère `odom`, alimenté par `/points_clean`. Il sert d'obstacle vivant au planificateur. Les journaux montrent 28 000 à 55 000 voxels occupés en vol. Mais **la carte n'était jamais enregistrée** avec le run.
- **RTAB-Map** est désactivé dans les missions Saada, faute de base de données de cartographie (doc 20).
- **L'application** n'affichait que le modèle architectural (fichier de conception, GLB) : aucune carte issue des capteurs.

## 2. Implémenté

| Élément | Fichier | Détail |
|---|---|---|
| Export de la carte en fin de run | `run_full_inspection.sh` (piège de fin, avant l'arrêt de la navigation) | `analysis/octomap.ply`, par `octomap_to_ply.py`, borné à 25 s ; événement `octomap_exported` ou `octomap_export_failed` |
| Analyse de qualité | `scripts/analysis/map_quality.py` | Distance de chaque voxel aux volumes de référence de la résidence : médiane, p95, part à moins de 0,2 / 0,5 / 1,0 m ; voxels loin de toute référence ; répartition par objet |
| API | `AppDrone/backend/app/run_map.py` : `GET /api/saada/missions/{id}/runs/{run}/map` | Voxels (affichés à 0,4 m, 20 000 au maximum), points planifiés, trajectoire parcourue, positions EKF2 ; ce qui manque est déclaré indisponible ; administrateur seulement |
| Interface | `RunMapPanel.tsx` | Panneau **séparé** de la vue architecturale, intitulé « Carte reconstruite par les capteurs du drone ». Il précise que ce n'est **pas** le modèle architectural. Légende en 4 couleurs : carte, planifié, parcouru, estimé (EKF2 en pointillés). |

Tests :
- `tests/analysis/test_map_quality.py` ;
- `backend/tests/test_run_map.py` (2 tests : rôles, données, carte absente).

Le chargement du GLB et la CSP corrigée (ISS-34) ne sont pas modifiés.

## 3. Reste à faire

1. Appliquer l'export au lanceur après la série de cycles, puis voler. Mesurer sur 2 à 3 runs : taille, nombre de voxels, cohérence avec la géométrie de référence, évolution pendant l'inspection.
2. Déployer l'API et le panneau sur 8081 puis 8080, puis capturer le panneau avec une vraie carte.
3. RTAB-Map comme SLAM (base de données + nuage dense) : seulement après validation du profil 3 (doc 20).
