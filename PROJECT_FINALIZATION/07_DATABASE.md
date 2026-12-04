# 07 — Base de données

Date : 30 nov. 2026.

## 1. `audit_logs` (ISS-08) — procédure du 29 nov. (mise à jour au §1 bis)

**Constat** : 1 007 373 lignes, dont 1 006 751 « Run Saada importé ». Elles viennent du sondage d'état, qui réimportait chaque run terminé (14–28 nov.). La cause est corrigée depuis le 28 nov. : un import qui n'ajoute rien n'écrit plus de ligne.

**Procédure** : `AppDrone/scripts/archive_audit_logs.py`.

| Commande | Effet |
|---|---|
| `report` | Comptage, sans écriture |
| `export ARCHIVE.jsonl.gz` | Archive gzip et manifeste (SHA-256, nombre de lignes, id max) |
| `purge ARCHIVE --confirm-purge` | Vérifie l'archive contre son manifeste. Supprime, en **une transaction**, uniquement les ids à la fois archivés et encore sélectionnés. Annule tout si le compte diffère. |
| `restore ARCHIVE` | Réinsère les lignes avec les mêmes ids (`ON CONFLICT DO NOTHING`) |

**Conservé** :
- toute autre action ;
- la 1re ligne de chaque run (134) ;
- toute ligne ayant ajouté des captures ou des candidates (98).

**Essai sur une copie restaurée de la base principale** :
- 1 006 617 lignes supprimées en 13 s ;
- base de 256 Mo → 18 Mo après `VACUUM FULL` (lancé séparément, hors transaction) ;
- restauration exacte vérifiée.

**Archive de production déjà produite** : `backups/20261129_phase0/audit_dup.jsonl.gz`, 1 006 617 lignes, SHA-256 `64032f53…`.

**Pour exécuter, sur votre accord explicite :**
```
# le script n'est pas dans l'image : on le copie, ainsi que l'archive
docker cp AppDrone/scripts/archive_audit_logs.py residia-api-1:/tmp/
docker cp PROJECT_FINALIZATION/backups/20261129_phase0/audit_dup.jsonl.gz residia-api-1:/tmp/
docker cp PROJECT_FINALIZATION/backups/20261129_phase0/audit_dup.jsonl.gz.manifest.json residia-api-1:/tmp/
docker exec -u 0 residia-api-1 python /tmp/archive_audit_logs.py report
docker exec -u 0 residia-api-1 python /tmp/archive_audit_logs.py purge /tmp/audit_dup.jsonl.gz --confirm-purge
docker exec residia-db-1 psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c 'VACUUM FULL audit_logs'
```
Avant la purge : refaire un `pg_dump` frais et l'export (des lignes ont pu s'ajouter depuis le 29 nov.).

## 1 bis. Nouvelle vérification complète (30 nov., ~20:00) — **en attente de votre accord**

Copie isolée : un conteneur PostgreSQL 17 temporaire, données en mémoire (`tmpfs`), donc **aucun volume Docker** créé ni supprimé. Il a été restauré depuis le dump de production de 19:10 (`backups/20261130_phase2_deploy/residia_prod_20261130.dump`, SHA-256 dans `SHA256SUMS`), puis supprimé après l'essai.

**Lignes concernées (liste exacte, archive `backups/20261130_phase2_deploy/audit_dup_20261130.jsonl.gz`)**

| Propriété | Valeur |
|---|---|
| Nombre de lignes | **1 006 617** (manifeste vérifié, SHA-256 `2dfddced4cc04c2d…be452aab`) |
| Action | uniquement `Run Saada importé` |
| Auteur | uniquement l'utilisateur id 1 (sondage automatique) |
| Période | 15 nov. 2026 18:16 → 28 nov. 2026 15:19 |
| Ids | 191 → 1 007 593 |
| Runs | 109 runs distincts (jusqu'à 23 858 lignes pour un seul run) |
| Lignes avec captures ou candidates > 0 | **0** (toutes conservées) |

**Conservé** : 767 lignes. Ce sont toutes les autres actions, dont les connexions et toutes les actions métier, la 1re ligne d'import de chaque run (134) et chaque import ayant ajouté des données. **Aucune donnée métier n'est concernée** : les lignes visées n'existent que dans `audit_logs`.

**Mesures sur la copie**

| Étape | Résultat |
|---|---|
| Export (archive gzip + manifeste) | **32 s** (voir correctif ci-dessous) |
| Purge (une transaction) | 1 006 617 lignes en 25 s |
| `VACUUM FULL audit_logs` | table 234 Mo → **152 ko** ; base 251 Mo → 17 Mo |
| Restauration depuis l'archive | 2 min 37 s ; **identique** à l'original (empreinte MD5 sur les 1 007 384 lignes : id, action, détail, date) |

Requêtes du journal d'activité (médiane de 7 exécutions, `EXPLAIN ANALYZE`) :

| Requête | Avant | Après |
|---|---:|---:|
| `count(*)` | 32,6 ms | 0,17 ms |
| 12 dernières lignes | 40,2 ms | 0,24 ms |
| 8 dernières lignes hors actions « silencieuses » (tableau de bord) | 35,4 ms | 0,16 ms |
| Recherche `ilike '%inspection%'` | 89,8 ms | 0,28 ms |

**Correctif du script** (`archive_audit_logs.py`, original dans `backups/20261130_phase2_deploy/`). L'export par curseur serveur prenait environ 0,5 s par lot de 100 lignes, soit environ 1 h 30. La cause : le planificateur optimise un curseur pour les premières lignes (`cursor_tuple_fraction = 0,1`), et `NOT IN (sous-requête)` était alors réévalué ligne à ligne. Deux corrections, à sélection identique (même compte, 1 006 617) :
- `NOT EXISTS` à la place de `NOT IN` (les ids ne sont jamais nuls, donc les deux formes sont équivalentes) ;
- `SET cursor_tuple_fraction = 1.0` pour l'export.

**Pour exécuter sur la base principale, sur votre accord explicite seulement :** la procédure du §1 reste valable, avec l'archive du 30 nov. :
```
docker cp AppDrone/scripts/archive_audit_logs.py residia-api-1:/tmp/
docker cp PROJECT_FINALIZATION/backups/20261130_phase2_deploy/audit_dup_20261130.jsonl.gz residia-api-1:/tmp/
docker cp PROJECT_FINALIZATION/backups/20261130_phase2_deploy/audit_dup_20261130.jsonl.gz.manifest.json residia-api-1:/tmp/
docker exec -u 0 residia-api-1 python /tmp/archive_audit_logs.py report
docker exec -u 0 residia-api-1 python /tmp/archive_audit_logs.py purge /tmp/audit_dup_20261130.jsonl.gz --confirm-purge
docker exec residia-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "VACUUM FULL audit_logs"'
```
La purge ne supprime que les ids présents dans l'archive et encore sélectionnés. Elle annule tout si le compte diffère. Retour arrière : `restore` (vérifié ci-dessus) ou le dump complet du 30 nov.

## 2. Statut historique de B10 (ISS-18) — conservé

La mission `42701050…` reste `failed` :
- 112/112 points sont couverts ;
- mais la sortie 1 s'est posée **hors du H, à 38,4 m**, et la sortie 2 s'est arrêtée sur `frame_sync_invalid`.

Le statut est un fait historique exact. Il n'a **pas** été réécrit.

## 3. Missions en plusieurs sorties (ISS-26)

- La couverture du secteur d'un logement est agrégée sur tous les runs de la même `mission_id`, par clé de couverture distincte.
- Un run rétrogradé « en cours » est rétabli « terminé » seulement si une sortie suivante complète le secteur **et** si son propre atterrissage était sûr.
- La métadonnée `sector_incomplete_demoted` garde la trace de la rétrogradation : rien n'est réécrit en silence.

## 4. Base isolée `residia-e2e` (ISS-23)

Elle contient les données accumulées des tests (missions, comptes `navigateur-*@example.com`). Elle n'a pas été purgée, car elle sert de témoin aux preuves de validation existantes. Un nettoyage reste possible plus tard, sur accord.
