# Déploiement local final (P11, 4 déc. 2026, ~05:32 UTC)

| Étape | Résultat |
|---|---|
| Aucune mission active | 0 en `queued`, `running` ou `stop_requested` ; missions utilisateur `planned` intactes |
| Sauvegardes | `backups/20261204_predeploy/` : `residia_prod.dump` (15,5 Mo, 32 tables, vérifié par `pg_restore -l`), diffs des 2 dépôts, liste des fichiers non suivis. Images `residia-api:pre_20261204`, `residia-web:pre_20261204` |
| Ressources | C: 68 Go libres ; disque WSL 780 Go ; RAM disponible 11 Go |
| Pile isolée 8081/8001 | images `:e2e` reconstruites ; audit 3 rôles × 3 largeurs, ux-tour 8/8, mémoire 3D, chaîne YOLO → PDF client, galerie DataSum (1 628 photos, SHA-256 vérifié) |
| Migration de base | aucune (tête `dd0105` identique) |
| Production 8080/8000 | `docker compose build api web` puis `up -d --no-deps api web` : API et web `healthy` |
| Vérifications après déploiement | audit des 3 rôles sur 8080 : 69 pages, 0 problème ; correctif tablette présent ; galerie : sous-dossier de campagne lu ; 133 runs montés ; exécuteur actif (`/health` 200), profil stable (`APPDRONE_GZ_RENDERER=software` seul) |
| Simulateur | scripts hôte à jour ; `uas_sim` actif, sans mission |

Déployé : ISS-71 (galerie), ISS-73 (tablette), ISS-74 (WebGL). Côté simulateur, déjà en service avant le déploiement web : ISS-64, 67, 68, 69 (GZ_IP), 70 (VO, profil expérimental hors défaut), 72.

## Retour arrière
```
cd /home/amine/Project/AppDrone
docker tag residia-api:pre_20261204 residia-api:latest
docker tag residia-web:pre_20261204 residia-web:latest
docker compose up -d --no-deps api web
```
Base : non migrée, aucune restauration nécessaire. Si besoin :
`docker exec -i residia-db-1 pg_restore -U residia -d residia --clean --if-exists < PROJECT_FINALIZATION/backups/20261204_predeploy/residia_prod.dump`.
