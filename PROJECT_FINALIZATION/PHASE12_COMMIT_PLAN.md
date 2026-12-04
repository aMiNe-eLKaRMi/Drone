# Plan de versionnement (Phase 12) — rien n'est commité ni poussé sans votre accord

Relevé du 1er déc. 2026, ~13:30.

| Dépôt | Branche | Dernier commit | Modifiés | Non suivis |
|---|---|---|---|---|
| AppDrone | `test` | `17a7cbe` (28 nov.) | 61 | 41 |
| Autonomous-Drone-Inspection | **`main`** | `56d7f5e` (12 nov.) | 74 | 63 |

## Contrôles faits

- `.env` ignoré dans les deux dépôts ; aucun secret suivi.
- `rosbags/` et les poids (`*.pt`) sont ignorés : aucun run ni modèle n'entrerait dans un commit.
- Fichiers non suivis de plus de 1 Mo : seulement 3 dossiers de captures de validation d'AppDrone (`docs/validation/*`, 1,7 à 4,3 Mo). Pas de fichier volumineux.
- Le simulateur est sur `main` : il faudrait d'abord créer une branche, par exemple `finalisation-20261201`.

## Découpage proposé

**AppDrone** (branche `test` ou nouvelle branche) :
1. `fix(web): CSP du modèle 3D (ISS-34) + tests 3D/pixels`.
2. `feat(saada): galerie historique en lecture seule depuis DataSum (ISS-39)`.
3. `feat(saada): arrêt contrôlé d'une session conservée (ISS-48)`.
4. `fix(saada): clôture sans vol, états de récupération (ISS-38/40/49/51)`.
5. `fix(import): imports concurrents sérialisés + tests d'idempotence (ISS-53)`.
6. `feat(saada): carte reconstruite par les capteurs (Phase 4)`.
7. `fix(ui): tableaux mobiles, libellés, PDF client lisible (ISS-35/36/46)`.
8. `test(e2e): audit des rôles, scénarios d'échec, session conservée`.
9. `docs(validation): captures de validation`.

**Autonomous-Drone-Inspection** (nouvelle branche) :
1. `perf(nav): planification du retour exacte et rapide, processus séparé (ISS-45)`.
2. `fix(executor): récupération (ISS-38/44/47/49/50/51/52/55), session conservée (ISS-48)`.
3. `feat(nav): profil capteurs, confirmation d'atterrissage (ISS-29/41/42/43)`.
4. `feat(nav): profil 3 odométrie visuelle → EKF2 (expérimental, non par défaut)`.
5. `feat(diag): cycles de démarrage au sol, classement, mode léger (Phase 2)`.
6. `feat(eval): bancs d'essai retour/IA/carte, inventaire du stockage`.
7. `fix(sim): relance bornée de PX4 sur délai d'horloge gz_bridge` (après validation).

Chaque commit se terminera par la ligne d'attribution demandée par l'outil. **En attente de votre autorisation explicite.**
