# 16 — Déploiement et validation de la production locale (8080 / 8000)

Date : 30 nov. 2026. Déploiement **local** autorisé par l'utilisateur. Aucune exposition publique : les ports restent liés à `127.0.0.1` (`127.0.0.1:8080`, `127.0.0.1:8000`) et l'exécuteur à `127.0.0.1:8765`.

## 1. Avant le déploiement

| Contrôle | Résultat |
|---|---|
| Mission active | **Aucune** (aucun état `queued`, `running` ni `stop_requested` dans `simulator_missions` ; aucun processus PX4, Gazebo ou tmux) |
| Sauvegarde de la base | `pg_dump -Fc` → `backups/20261130_phase2_deploy/residia_prod_20261130.dump` (14,7 Mo), SHA-256 dans `SHA256SUMS`. Vérifié par `pg_restore -l` : 32 tables avec données. **Restauration complète testée** dans un conteneur temporaire (07 §1 bis). |
| Sauvegarde de la configuration | `.env` (droits 600) et `docker-compose.yml` copiés dans le même dossier |
| Images précédentes conservées | `residia-api:before_deploy_20261130`, `residia-web:before_deploy_20261130` (version d'origine) ; puis `before_iss38_20261130`, `before_revisit_20261130` avant chaque redéploiement |
| Migrations | Production et code à la même tête Alembic `dd0105`. Les correctifs ne créent **aucune migration** : les nouveaux champs vont dans les métadonnées JSON existantes. |
| Tests avant déploiement | Backend 69/69 puis 70/70 et 71/71 ; navigateur sur la pile isolée (13, 15) |

## 2. Contenu déployé

- **Backend** :
  - ISS-16 : OpenAPI masqué si `ENVIRONMENT=production` ;
  - ISS-26 : couverture agrégée sur plusieurs sorties ;
  - ISS-33 : PDF client honnête ;
  - ISS-38 : état de récupération et clôture sans nouveau vol ;
  - phase 10 : raison de non-revisite.
- **Frontend** :
  - ISS-34 : CSP corrigée, modèle 3D ;
  - ISS-35 : tableaux sur mobile ;
  - ISS-36 : fil d'Ariane, heure, vignettes ;
  - ISS-38 et ISS-40 : panneaux de récupération.
- **Exécuteur** (service systemd, redémarré à chaque changement) :
  - option de profil de navigation (désactivée par défaut) ;
  - clôture sans nouveau vol ;
  - éligibilité d'un démarrage jamais décollé.

## 3. Après le déploiement (8080)

| Vérification | Résultat |
|---|---|
| Services | `residia-api-1`, `residia-web-1` et `residia-db-1` en état *healthy* après chaque redéploiement |
| En-têtes | CSP corrigée servie, avec X-Frame-Options DENY. La page HTML est servie en `Cache-Control: no-cache` : le navigateur reçoit la nouvelle CSP au rechargement suivant. |
| **Vue 3D** | `saada-3d-model.spec.ts` **2/2** sur 8080 (inventaire, 4 résolutions, page Inspections), `csp-headers` 1/1. Capture : `evidence/iss34_3d/prod_8080_after_deploy/` |
| Fonctions et rôles | `audit-all-pages.spec.ts` **3/3** : administrateur (11 pages), client (8), technicien (4), sur ordinateur et mobile, sans erreur JS, sans échec réseau ni débordement |
| Exécuteur | `GET /api/saada/executor` → `online: true` |
| Récupération réelle | La mission utilisateur `07089e44` (démarrage du 30 nov. 11:46, interrompu par l'extinction de WSL) verrouillait l'exécuteur. Elle a été **clôturée via l'interface** : statut `failed`, atterrissage non confirmé, exécuteur libéré. Captures : `evidence/iss38_close_locked_mission/`. |
| Intégrité des données | Aucune donnée métier modifiée par le déploiement (pas de migration, pas d'écriture hors usage normal). Le seul changement d'état métier est la clôture ci-dessus, visible dans le journal d'activité (« Mission clôturée sans nouveau vol après perte SITL »). |

## 4. Procédure de retour arrière

```
cd AppDrone
docker tag residia-api:before_deploy_20261130 residia-api:latest
docker tag residia-web:before_deploy_20261130 residia-web:latest
docker compose up -d --no-deps api web
# base (seulement si nécessaire ; la base n'a pas été migrée) :
docker exec -i residia-db-1 sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' \
  < PROJECT_FINALIZATION/backups/20261130_phase2_deploy/residia_prod_20261130.dump
```

Exécuteur : restaurer `scripts/appdrone_executor.py` depuis `backups/20261130_phase2_sim/`, puis `systemctl --user restart appdrone-executor`.

## 5. Limites connues de la production locale

- Elle tourne toujours en `ENVIRONMENT=development` et `DEMO_SEED=true` : panneau « Liens de développement », OpenAPI visible. Passer en `production` exige HTTPS (cookies sécurisés) et un SMTP réel : c'est un choix d'hébergement à votre charge.
- **ISS-39** : la galerie de la campagne historique `c880868e` est vide depuis la suppression des runs du 29 nov. (photos conservées dans DataSum et dans les inspections importées).
- **ISS-08** : purge d'`audit_logs` prête, **en attente de votre accord**.
