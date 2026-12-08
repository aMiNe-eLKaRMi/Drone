# Rapport final de sauvegarde — 8 déc. 2026

## Jeu de sauvegarde final

Dossier : `PROJECT_FINALIZATION/backups/20261208_final/`, pris à 13:22–13:23 pendant un vol de validation sur la pile de test. La production (8080) n'écrivait pas pendant la prise.

| Fichier | Taille | SHA-256 | Contenu |
|---|---|---|---|
| `prod_db.dump` | 16,2 Mo | `7d7a0d0cac74d523662d42c84f6e27b1b28e9b6718c7cf1467616793fdeab38a` | PostgreSQL de production (`pg_dump -Fc`), 37 tables |
| `e2e_db.dump` | 15,6 Mo | `ba41d8c1de367c0c628953f27539133d9e80c885774cedcba4e777687fab5325` | PostgreSQL de la pile de test isolée |
| `reference_defects.tar.gz` | 161 Mo | `3861bc6609c442211e4537033539be705b0f87da369e4cfd104718781d6877a8` | Référentiel complet : `image_defects.json`, `annotations.jsonl` (historique), `image_analysis_progress.json`, `inventory.json` et les **1 628 photos de référence** (`images/`, ignorées par git, donc absentes de tout dépôt) |
| `uploads.tar.gz` | 429 Mo | `75217393cc3f9ca0dc4f4be59b7d8562b8c8019fcce6f235b1e94e1a93c989a9` | Volume `residia_uploads_data` (pièces jointes, photos importées, rapports) |
| `app_missions_state.tar.gz` | 1,3 Mo | `e17a1bbeae15a2789aa227242e8f7d778921c8a86f456430f4667c84cdd3e741` | Plans et états de l'exécuteur (`rosbags/app_missions`, sans vidéos) |

Empreintes recopiées de `SHA256SUMS` (à côté des fichiers), qui fait foi.

Ce jeu ne contient aucun secret : les fichiers `.env`, `e2e.env`, `prod_accounts.txt` et `sonar.token` restent à leur place, en mode 600.

## Contrôles effectués

- `sha256sum -c SHA256SUMS` : 5 fichiers sur 5 corrects, dans l'original comme dans la copie.
- **Test de restauration de la base** : le dump de production a été restauré dans un conteneur jetable `postgres:17-alpine` (même image que la production, nommé `restore-test-20261208`, supprimé ensuite). Résultat : 37 tables sur 37. Effectifs identiques à la production : `users` 7, `anomalies` 191, `ai_analysis_results` 1 083, `ai_analysis_tasks` 1 083. La production n'a jamais été touchée.
- **Test de restauration du référentiel** : l'archive a été extraite dans le dossier temporaire de la session, puis comparée avec `diff -rq` au référentiel en place : identique. 1 628 photos sur 1 628.

## Copie hors du disque WSL

Copie : `C:\Users\elkar\AppDroneBackups\20261208_final\` (595 Mo), vérifiée par `sha256sum -c`.

**Limite, à dire honnêtement** : aucun disque externe n'est branché (`/mnt/d` n'est pas monté). Le disque virtuel de WSL est lui-même stocké sur C:. La copie Windows protège donc :
- contre une corruption ou une désinscription de la distribution WSL ;
- contre un `docker volume rm` accidentel ;

mais **pas** contre :
- une panne ou un formatage du disque C: ;
- la perte ou le vol de l'ordinateur.

Pour une vraie protection, il faut copier ce dossier sur un disque externe ou un stockage distant, au choix du propriétaire (aucune dépense engagée). Pour automatiser cette copie : `APPDRONE_BACKUP_MIRROR=/mnt/<lecteur>/AppDroneBackups` dans `~/.config/appdrone/backup.env`.

## Sauvegardes automatiques

- `appdrone-backup.timer` (systemd utilisateur), chaque jour vers 03:40 ; dernière exécution le 8 déc. à 03:37.
- Contenu : base de production et volume des pièces jointes, avec SHA-256 et contrôle de la table des matières du dump.
- **Ne comprend pas les photos de référence.** Elles sont couvertes par le jeu final ci-dessus. Elles ne changent plus depuis la fin de la campagne : seule une nouvelle vérification humaine les modifierait, et l'outil impose alors une sauvegarde préalable.
- Pas de rotation : rien n'est jamais supprimé.

## Sauvegardes antérieures conservées

`backups/20261129_phase0/` (état initial et secrets de la pile de test), `backups/20261208_before_human_review/` (référentiel avant les 11 classifications humaines), `backups/auto/*`. Aucune n'a été supprimée.

## Restauration (procédure)

```bash
cd ~/Project/Drone/PROJECT_FINALIZATION/backups/20261208_final && sha256sum -c SHA256SUMS
# Base (production arrêtée côté api) :
docker compose -f ~/Project/Drone/AppDrone/docker-compose.yml stop api
docker exec -i residia-db-1 sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < prod_db.dump
# Référentiel :
tar -C ~/Project/Drone/Autonomous-Drone-Inspection/data -xzf reference_defects.tar.gz
# Pièces jointes :
docker run --rm -v residia_uploads_data:/data -v "$PWD":/in:ro alpine:3.21 tar -C /data -xzf /in/uploads.tar.gz
```
