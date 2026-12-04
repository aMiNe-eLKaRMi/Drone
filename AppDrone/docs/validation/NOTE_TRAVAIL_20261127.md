# Note de travail — reprise du 27 nov. 2026 (soir)

## Fichiers examinés
- PAUSE_SAADA.md, RAPPORT_AVANCEMENT.md, RAPPORT_GLOBAL_PROJET.md (dernières sections)
- rosbags/full_inspection_20261127_191852_22654 : run_status.json, coverage_preflight.{json,log}, coverage_plan.json, navigation_config.yaml
- rosbags/full_inspection_20261127_140126_44731/navigation.log:2840-3020
- scripts/navigation/preflight_city_coverage.py, safety/trajectory.py, safety/obstacles.py, safety/ros_guard.py:700-960, safety/recovery.py

## Constats
1. Prévol 191852 : retour B12→H 106 m ; replan() 5 candidats tous « no route after 25000 nodes (frontier≈17 300) » = plafond, pas épuisement. Budget 200k/60 s → route trouvée 46 310 nœuds, 3,3 s, 7 segments (marge 1,0). Le retour n'a pas la relance bornée des routes photo, et son motif n'est pas écrit.
2. Vol 140126 : retour planifié 25 s (5×4 s délai A* sur carte vivante ~69k voxels, ~250 nœuds/s) → repli via_checked_history contrôlé sur carte nominale (pas marge 1,0) → drone à z=16,331 sous l'enveloppe 16,332 de box_0072 → CLEARANCE_CONFLICT route_changed_current_position → fail() → AUTO.LAND à 63,28 m. « search deadline after 992 nodes » = last_failure périmé (cible inspection ligne 2789).
3. Statut 191852 : startup_failed mais return_result=returned / landing_result=landed_on_H (jamais décollé).
4. Codex (PID 444) ouvert, inactif.

5. Exécuteur : process_alive faux négatif (lecture /proc environ/cmdline vide pendant exec puis par intermittence) → mission marquée recovery_required alors que le pilote volait (PID 28140, run 201543).
6. Run 201543 : PX4 1er démarrage « gz_bridge timed out waiting for clock » → relance PX4 attachée → « barometer 0 missing » → 15× Arming denied → startup_OFFBOARD_not_confirmed (jamais armé). Même chemin de relance que 134009 (échec aussi).
7. Docker compose up web → démarrait aussi residia-simulator-executor-1 (2e exécuteur sur la même SQLite).
8. Découpage : estimation prévol ×1,9 trop haute (134353 : 921 s estimé, 492 s armé) + bornes préliminaires 15 s/point et ×2 → sorties ~55 points, retour à 55–65 %.

## Corrections (simulateur)
- safety/trajectory.py : résultat structuré (found/direct/exhausted/node_cap/deadline…), return_route = A* budget retour (200k nœuds, 0,6×planning_timeout) à marge 1,0 → historique à marge 1,0 → historique nominal (journalisé) ; last_return_plan.
- safety/obstacles.py : prune_subsumed_dynamic() (voxels dont le cube de dégagement est dans un volume statique) — snapshots de planification seulement ; décisions identiques testées.
- safety/recovery.py + ros_guard.py : sortie d'enveloppe statique peu profonde (≤ tracking_margin) par axe vérifié au lieu d'AUTO.LAND ; [RETURN_ROUTE_PLAN], [ENVELOPE_ESCAPE] ; last_failure remis à zéro par cible.
- preflight_city_coverage.py : même planificateur retour, return_search dans le rapport, contrôle segments, réserve pire cas 1,5×distance max, trim par préfixe.
- battery_reserve.py + path_follower.py : réserve de retour live depuis la position courante.
- saada_sorties.py : bornes préliminaires 9 s/point ×1,3 ; retry auto (≤2) d'une sortie non armée prouvée au sol sur H.
- sortie_budget.py : Saada 2 200 s.
- run_full_inspection.sh : raison coverage_preflight_failed ; PX4 relancé attaché → arrêt avant navigation (px4_first_start_failed).
- write_run_status.py : flight_attempted ; return_result not_attempted si jamais armé.
- appdrone_executor.py : process_alive robuste + réadoption ; diagnostics prévol/PX4 ; gates de reprise étendues.
## Corrections (AppDrone)
- InspectionsPage.tsx : « Aucun décollage » + pas d'« Import en cours » pour un run non volé.
- backend/app/simulator.py : navigation_failed jamais armé + contact H vérifié → failed (pas recovery_required).
- docker-compose.yml : simulator-executor derrière le profil container-executor (exécuteur hôte = mode configuré).
- e2e/saada-helpers.ts, saada-campaign-sorties.spec.ts, saada-recon.spec.ts.

## Tests
- tests/navigation 289 ok (5 échecs préexistants hors périmètre), tests/analysis 30 ok (1 préexistant), tests/simulation 31 ok.
- Rejeu prévol 191852 : retour trouvé 46 310 nœuds 4,0 s, 7 segments ; prévol 2200 s : 155 points, est. 2050 s, réserve 185 s.

## Incidents de la soirée (causes établies)
- 20:29 run 202921 : 114 photos mais 113 clés déjà validées ; la revalidation de début de sortie a réduit le checkpoint 812→143 car mon nettoyage avait retiré `environment.glb` (la revalidation hache ce fichier). Réparation : liens physiques vers le GLB source (85 runs, hash enregistré par chaque run = c7aaf2… vérifié), checkpoint 812 restauré depuis revalidation_backups/…ade66f0a…json, audit-only : 812 vérifiés, 934 observations. Version dégradée conservée : checkpoint.degraded_256_20261127_2054.json.
- Même run : AUTO.LAND à 32,8 m du H sur `frame_sync_invalid: px4:no_fresh_acquisition` à 24 % (seuil réserve 20,2 %). Cause : surcharge hôte créée par mes essais concurrents (Chrome headless de l'observateur ~400 % CPU en rendu 3D logiciel, tests backend/e2e, Vite) → swap 0 Mo, charge ~20. Correctif : l'observateur interroge l'API page fermée (about:blank) ; plus de tests lourds pendant un vol.
- AppDrone client/technicien : écran blanc après connexion (React #130) — `reopens` absent d'`iconMap` (Layout.tsx). Corrigé.
- Specs métier (application/business-v2) : connexion par boutons de rôle supprimés → formulaire ; limite de connexions (10/15 min) à vider sur la base e2e isolée seulement.

## Prochaine vérification
- Campagne lancée 20:3x via Playwright (2 sorties) : vérifier armement, photos, retour H, recharge, reprise.
- Nettoyage rosbags : inventaire /tmp/.../scratchpad/inventory.json (64 runs sans réf/photo, 253 Go de bags).
