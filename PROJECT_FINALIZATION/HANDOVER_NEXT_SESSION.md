# HANDOVER — reprise de session (mis à jour le 8 déc. 2026, 15 h)

## Mise à jour — 8 déc. 2026, soir (refonte web)

- **État.** Refonte web livrée sur 8080/8000 (`gg0108`) et recettée sur 8081/8001. Rapports `FINAL_*` du jour, plus `../REMAINING_ISSUES.md` (section « refonte web », WR-01 à WR-10).
- **Retour arrière possible** :
  - images `residia-{api,web}:before_redesign_20261208` ;
  - `backups/20261208_web_redesign/residia_predeploy.dump` (révision `ff0107`) ;
  - `alembic downgrade ff0107`, testé.
- **Modifications non commitées.** Elles portent sur AppDrone : backend `app/hub/*`, migration `gg0108`, tests ; frontend `src/pages/hub/*`, `hub.css`, `hub.ts`, `main.tsx`, `Layout.tsx`, specs e2e. Le simulateur n'a pas été modifié. Attendre l'autorisation de la propriétaire avant tout commit.
- **Comptes de production** : `~/.config/appdrone/prod_accounts.txt` (mode 600). Les comptes de la pile isolée utilisent `DEMO_PASSWORD`.
- **Prochaines étapes conseillées** :
  1. corriger les associations des photos de façade utiles aux clients (WR-01) ;
  2. produire la couverture du simulateur hors simulation pour sa Quality Gate (WR-04) ;
  3. réduire les avertissements ESLint (WR-10).


## État
- Finalisation terminée. Rapport principal : `FINAL_PROJECT_STATUS.md` ; tâches : `MASTER_TASKS.md` (phase finale) ; problèmes : `../REMAINING_ISSUES.md` (section « État au 8 décembre »).
- **Aucun vol, aucun moniteur, aucun processus lourd en cours.** `uas_sim` reste démarré au repos, sans PX4 : le drone est posé et désarmé. L'exécuteur est actif, sans mission (`queued`/`running` : 0).
- Production 8080/8000 déployée et recettée. La pile de validation 8081/8001 contient les vols du 8 déc. (`7ececca4`, `cf438240`).
- **Rien n'a été commité ni poussé** : attendre l'autorisation explicite de la propriétaire.

## Fichiers modifiés aujourd'hui (non commités)
- **Simulateur** :
  - `scripts/navigation/safety/recovery.py` et `safety/ros_guard.py` (`live_voxel_escape`) ;
  - `scripts/navigation/path_follower.py` (libellés de fin de sortie) ;
  - `scripts/appdrone_executor.py` (comparer puis écrire) ;
  - `scripts/reference/reference_tool.py` (`human-review`) ;
  - tests : `tests/navigation/test_live_voxel_escape.py` et `test_end_of_sortie_labels.py` (nouveaux), `tests/analysis/test_reference_tool.py` ;
  - données : `data/reference_defects/*`.
- **AppDrone** :
  - backend : `app/simulator.py`, `app/ai/service.py`, `app/ai/reference.py`, `backend/.dockerignore`, `tests/test_simulator.py`, `tests/test_reference_provider.py` ;
  - frontend : `src/pages/{InspectionsPage,AiPhotoViewer,DetailPage,AuthPage,BusinessPanels,EntityForm,ProfilePage,TicketWizard,Dashboard}.tsx`, `src/ai.ts`, `e2e/saada-video-playback.spec.ts` (nouveau) ;
  - `scripts/verify_persistence.py`.
- **PROJECT_FINALIZATION** : `sonar_scan.sh` et les rapports `FINAL_*`.

## Si la session reprend
1. Ne pas relancer la campagne. Ne pas changer les seuils 1 m / 15° / 0,70.
2. Prochaines actions possibles, par ordre d'utilité :
   - quelques vols longs (un bâtiment complet), pour observer `live_voxel_escape` en vol ;
   - copier `backups/20261208_final` sur un support externe ;
   - un administrateur SonarQube reporte les revues des 4 alertes ;
   - ajouter `pytest-cov` à l'image `uas_sim`.
3. Playwright : la limite de 10 connexions par compte et par 15 min se déclenche si l'on enchaîne toutes les suites. `test-results/` est vidé à chaque exécution : utiliser `--output` vers un autre dossier pour conserver le cache de session.
4. Validation sur 8081 d'abord (`docker compose -p residia-e2e … up -d --build --no-deps api web`), puis prod. Sauvegarder la prod avant.

## 09/12/2026 — Corrections finales
Voir `FINAL_FIXES_20261209.md` : validation groupée, validation d'inspection avec rapport PDF automatique versionné, page Rapports, Saada/Inspections corrigés, migration hh0109 déployée en production.
