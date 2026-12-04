# Sécurité et performances (P9, 4 déc. 2026)

## Dépendances
| Périmètre | Outil | Résultat |
|---|---|---|
| Frontend AppDrone | `npm audit` | 0 vulnérabilité |
| Backend AppDrone (`requirements.txt`) | `pip-audit`, conteneur jetable | 0 vulnérabilité connue |
| Image simulateur `uas/sim_stack` | `pip-audit`, conteneur jetable (image non modifiée) | **vulnérabilités connues** : pillow 12.3.0 (34 avis, corrigé en 13.0.0), protobuf 3.12.4 (paquet Ubuntu de ROS Humble), setuptools 79.0.1, wheel 0.37.1, zipp 1.0.0, pytest 6.2.5 |

L'image du simulateur n'est **pas** mise à jour : protobuf est attaché à ROS Humble et pillow est utilisé par YOLO et l'export vidéo. Une montée de version exige une reconstruction de l'image et une revalidation en vol (à faire). Exposition : le conteneur est local, sans port publié.

## Rôles et accès
- Audit Playwright, 3 rôles × 3 largeurs, sur 8081 puis **8080 en production** : 69 pages, 0 erreur JS, 0 requête en échec, 0 réponse 4xx/5xx inattendue.
- La galerie archivée et la carte des runs sont réservées à l'administrateur (tests backend).
- Limite de connexion vérifiée en pratique : « Trop de tentatives. Réessayez dans 15 minutes. » après des connexions répétées.

## Secrets
- Aucun jeton ni mot de passe dans le code, les rapports ou git : `sonar-project.properties` et `sonar_scan.sh` lisent l'environnement.
- Les mots de passe de démonstration restent dans `backups/20261129_phase0/secrets/` (hors dépôts).

## En-têtes HTTP (8080)
`Content-Security-Policy` restrictive (`default-src 'self'`, `script-src 'self' 'wasm-unsafe-eval'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`.

## Performances
| Mesure | Valeur |
|---|---|
| Repos, production | API 0,15 % CPU, 52 Mo ; web 15 Mo ; PostgreSQL 110 Mo |
| Exécuteur au repos | 4,8 % CPU (environ 14 % avant le cache JSON) |
| Base de production | 257 Mo, dont `audit_logs` 235 Mo |
| `audit_logs` | 1 007 468 lignes, **0 nouvelle en 24 h** : pas de croissance anormale. Purge non faite, en attente d'autorisation |
| Vue 3D, 20 ouvertures sans rechargement | 0 contexte WebGL restant (16 avant ISS-74) ; tas JS 6,7 → 8,1 Mo, plateau dès la 12e visite |
| GPU | non sollicité au repos ; YOLO sur RTX 4060 pendant les vols |
| `path_follower` en vol | 64 % d'un cœur (environ 90 % avant ISS-64) |
| Simulation | facteur temps réel 0,57 à 0,89 selon le profil (rendu logiciel) |
