# Déploiement local final — 8 déc. 2026

Le déploiement du 4 déc. est remplacé. L'ancien rapport reste lisible dans l'historique des fichiers.

## Ordre suivi

1. **Validation sur la pile isolée 8081/8001** :
   - vols appartement et B12 ;
   - chaîne de référence ;
   - vidéo, audit des pages, parcours métier ;
   - redémarrage de l'API et de PostgreSQL.
2. **Sauvegardes** :
   - `backups/20261208_final/` : prod, test, référentiel avec ses photos, pièces jointes, état des missions ; SHA-256 ; restauration testée ;
   - `backups/20261208_predeploy/prod_db.dump` (16,2 Mo, SHA-256), juste avant la reconstruction de prod.
3. **Migrations** : aucune. La tête Alembic `ff0107` est identique dans le code et en prod.
4. **Production 8080/8000** : `docker compose up -d --build --no-deps api web` (14:15), puis l’API seule après la correction de l’image. Le web est reconstruit à nouveau après la recette des boutons (voir § Recette).
5. **Exécuteur** : `appdrone-executor.service` redémarré à 14:08, hors vol, avec la correction « comparer puis écrire ». Il est actif.

## Contenu déployé

| Composant | Changement |
|---|---|
| API | Erreur active seulement pour les missions en échec + historique `incidents` ; origine `human_review` servie ; titre et texte de l'inspection « référence de simulation » (plus de mention Groq) ; image sans venv de développement (697 → 410 Mo) |
| Web | Bloc « Incidents de sécurité antérieurs » ; message de l'exécuteur en historique, gris, quand la mission n'a pas échoué ; libellés de fin de sortie (`BATTERY_RETURN_LANDED`, `INCOMPLETE`, `LANDED_OUTSIDE_H`) ; source « vérification humaine » dans la visionneuse ; typage `incidents` ; `type="submit"` explicites |
| Simulateur (hôte, chargé à chaque sortie) | `live_voxel_escape` (sortie 13) ; libellés de fin de sortie et abandon ignoré après atterrissage confirmé (`path_follower.py`) |
| Exécuteur | Écriture « comparer puis écrire » (ISS-49) avec le motif d'échec dans une seconde requête |
| Référentiel | 11 classifications humaines (déjà rechargées dans les deux API) |

## Recette en production (8080/8000)

| Contrôle | Résultat |
|---|---|
| Conteneurs | `residia-api-1`, `residia-web-1`, `residia-db-1` en état `healthy` ; `/api/health` → `{"status":"ok"}` ; web 200 |
| 3 rôles | Connexion admin, client (`yasmine@`) et technicien (`amine@`) : rôles corrects |
| Analyse | `provider=reference`, `configured=true`, 1 628 points ; Groq et YOLO désactivés |
| Campagne `cf0c7449` | `finished`, erreur vide, 4 incidents en historique (dont la sortie 13, `outside_H`) |
| Historique | 30 missions : 19 `finished` sans erreur, 8 `failed` avec leur motif, 3 `planned` |
| Accès | Client et technicien : 403 sur `/ai/photos` et `/saada/missions` |
| Vidéo | `Range` → 206 |
| Montages | Référentiel lu (1 628 points), `rosbags` (vidéos servies) ; droits 644 sur les fichiers de référence et les vidéos |
| systemd | `appdrone-executor.service` actif ; `appdrone-backup.timer` en attente (prochaine sauvegarde vers 03:40) |

## Retour arrière

```bash
cd ~/Project/Drone/AppDrone
# base (si nécessaire) :
docker exec -i residia-db-1 sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' \
  < ../PROJECT_FINALIZATION/backups/20261208_predeploy/prod_db.dump
# code : copies des fichiers modifiés dans le dossier temporaire de la session
# (non durable) ; le dépôt git garde l'état précédent (rien n'a été commité).
```
