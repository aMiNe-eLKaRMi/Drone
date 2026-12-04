# 06 — Intégration web ↔ simulateur et application

Date : 30 nov. 2026.

## 1. Exécuteur et conteneurs

| ID | État | Résumé |
|---|---|---|
| ISS-09 | CORRIGÉ | Écoute sur `127.0.0.1:8765`. L'API, dans Docker Desktop, l'atteint via `host.docker.internal`. Vérifié par une requête signée (`online: True`). |
| ISS-11 | CORRIGÉ | Verrou `flock` sur `executor.lock` et bail `executor.instance.json` (30 s, pulsation toutes les 5 s, libéré sur SIGTERM ou à la sortie, repris si le PID est mort). Une seconde instance réelle est refusée. |
| ISS-10 | CORRIGÉ | L'unité `appdrone-docker-mounts.service` relance `db api web simulator-files`, démarre `uas_sim` s'il est arrêté et répare les montages. Testé : conteneur web arrêté, puis relancé et revenu en HTTP 200. |
| ISS-21 | DOCUMENTÉ | Un bind mount Docker Desktop vers un chemin WSL peut écrire hors de l'hôte. Les sauvegardes passent donc par `docker cp` ou la sortie standard, jamais par `-v`. |

## 2. Pile de test isolée

`residia-e2e` :
- web sur 8081, API sur 8001, sa propre base et ses propres volumes, Mailpit comme SMTP ;
- depuis le 30 nov., ses **propres images** `residia-api:e2e` et `residia-web:e2e`. Le fichier `docker-compose.test.yml` imposait jusque-là `residia-api:latest`, l'étiquette de production : reconstruire la pile de test aurait fait passer du code non validé en production au redémarrage suivant.

- **Correctif à la source** : `docker-compose.test.yml` déclare maintenant `residia-api:e2e` et `residia-web:e2e` (original dans `backups/…/docker-compose.test.yml.orig`).
- `e2e.env` (600) a été recréé à partir des variables des conteneurs isolés en marche, le scratchpad ayant été vidé. Il est rangé dans `backups/20261129_phase0/secrets/e2e.env`.

Commande :
```
docker compose -p residia-e2e --env-file PROJECT_FINALIZATION/backups/20261129_phase0/secrets/e2e.env \
  -f docker-compose.yml -f docker-compose.test.yml up -d --build api web
```

## 3. Parcours vol → application

| Étape | État |
|---|---|
| Plan de mission par logement (secteurs présumés), départ, suivi en direct, vidéo | Validé (vols du 29 et du 30 nov.) |
| Mission en plusieurs sorties (ISS-26) | Corrigé : couverture agrégée par mission ; la spec exige le H pour chaque sortie |
| Import des captures, attribution par pose d'exposition | Validé (tests backend) |
| Détections YOLO → candidates à examiner | **À confirmer en vol.** Le vol L13/L14 a donné 0 candidate à cause de la normale de façade (ISS-06, corrigé depuis) |
| Revue humaine (statut, appartements touchés) | L'interface affiche désormais la décision humaine (« Rattachée par un administrateur … ») au lieu d'un texte figé |
| Rapport → PDF → client → intervention | Validé pour une inspection **manuelle** (`application.spec.ts`, 4/4). La spec B à partir d'une détection YOLO reste à exécuter après le vol de confirmation |

Règle respectée : aucune détection n'est confirmée sans revue humaine. Les candidates arrivent en `to_review`, et les secteurs présumés ne rattachent jamais un défaut à un client.

## 4. Frontend

- Vitest : 11 tests unitaires.
- Playwright : parcours complets des rôles administrateur, client et technicien (`application.spec.ts`), plus la spec CSP.
