# 01 — Sauvegarde et sécurité des données

## Sauvegarde Phase 0 — 29 nov. 2026, 23:14–23:16 UTC

Dossier : `/home/amine/Project/PROJECT_FINALIZATION/backups/20261129_phase0/`, situé hors des deux dépôts.

| Fichier | Contenu | Taille | Vérification |
|---|---|---|---|
| `sim_worktree.tar.gz` | arbre de travail complet du simulateur, sans `rosbags/`, `.git`, `__pycache__` | 984 Mo | présence vérifiée : `appdrone_executor.py`, `apartment_surfaces.py`, `campaign_checkpoint.py`, `sortie_budget.py`, `safety/battery_reserve.py`, `tests/analysis/*`, `config/environments/residence_saada.yaml`, `models/yolo/yolo_earthen_v11.pt` |
| `sim_repo.bundle` | historique git du simulateur | 2 Mo | `git bundle verify` OK |
| `sim_tracked.diff`, `sim_untracked.txt`, `sim_git_status.txt` | modifications suivies, 60 fichiers non suivis, état git | — | — |
| `app_worktree.tar.gz` | arbre de travail AppDrone, sans `node_modules`, `dist`, `test-results`, `.git`, `.env`, secret | 298 Mo | 25 fichiers `backend/app` |
| `app_repo.bundle` | historique git AppDrone | 275 Mo | — |
| `app_tracked.diff`, `app_untracked.txt`, `app_git_status.txt` | état git AppDrone | — | — |
| `secrets/` (droits 700, fichiers 600) | `appdrone.env`, `simulator_executor.secret` | — | jamais versionnés |
| `residia_prod.dump` | `pg_dump -Fc` de la base de production | 15 Mo | **restauration testée** dans un conteneur jetable `postgres:17-alpine` sans volume nommé : 9 comptages identiques (users 7, apartments 240, inspections 167, anomalies 40, attachments 2 801, reports 2, simulator_missions 72, audit_logs 1 007 373, alembic `dd0105`) |
| `executor.sqlite3` | copie de la base de l'exécuteur (API `backup` SQLite) | — | 99 missions |
| `uploads_data.tar.gz` | volume `residia_uploads_data` | 268 Mo | 2 802 fichiers, identique au volume |
| `c880868e_checkpoint.json` | copie du checkpoint de la campagne terminée | — | sha256 `a8eb8d6d80248558…`, inchangé |

Aucun commit ni push n'a été fait. Les dépôts restent tels quels.

## Incident constaté pendant la sauvegarde (ISS-21)

Un premier `docker run -v <chemin WSL>:/b` a écrit l'archive des uploads **ailleurs que dans le dossier WSL** : Docker Desktop a résolu le chemin dans sa propre machine virtuelle. Le fichier était absent côté hôte. La sauvegarde a été refaite par le flux standard (`tar … > fichier`) puis vérifiée. Règle : vérifier côté hôte tout fichier produit par un conteneur via un bind mount.

## Règles appliquées en continu

- Aucune suppression de données ou de dossier de run. Aucune commande destructive (`rm -rf`, `git reset --hard`, `git clean`, `down -v`, `prune`).
- DataSum en lecture seule ; checkpoint `c880868e` jamais modifié ; campagne non relancée.
- Écritures de test dans la pile isolée `residia-e2e` uniquement ; e-mails capturés par Mailpit.
- Sauvegarde et restauration testée avant toute migration ou purge ; purge de la base principale seulement avec l'accord de l'utilisateur.
