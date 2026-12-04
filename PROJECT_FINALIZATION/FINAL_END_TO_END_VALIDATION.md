# Chaîne de bout en bout réelle (P8, 4 déc. 2026)

**Verdict : VALIDÉ** sur une mission courte, pile isolée 8081/8001, simulateur réel, sans simulation des étapes essentielles.

| Étape | Preuve |
|---|---|
| Planification par l'API (logement SAADA-PREVIEW-42-B12-E03-A01) | mission `530420da-220d-4529-8633-6eeb454cda60`, `api_mission_validation.py` |
| Exécuteur, puis simulateur PX4/Gazebo/ROS 2, vol, 3/3 points | run `full_inspection_20261204_042011_98745` |
| Atterrissage sur H (0,10 m), désarmement confirmé (chemin ISS-72 corrigé) | `landing.log`, verdict PASSED |
| Import : inspection 75 `completed`, 5 images | base isolée |
| Détections YOLO réelles importées « à revoir », jamais confirmées automatiquement | anomalies 61 (crack, 0,41) et 62 (abscission, 0,36) |
| Revue humaine, rattachement au logement par l'admin, rapport validé et publié | `saada-yolo-review-chain.spec.ts` : réussi |
| Le client télécharge le PDF, une intervention est créée | idem |

Limites :
- Les détections ne sont pas validées scientifiquement (modèle IA hors périmètre, ISS-56). La chaîne prouve l'intégration, pas la justesse.
- Les deux bancs au sol de la mission planifiée `e264a44b` ont été importés comme inspections « annulées » (76, 77) sur la pile isolée. Ce sont des effets de mes essais, pas des données de production.
