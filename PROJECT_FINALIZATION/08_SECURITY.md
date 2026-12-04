# 08 — Sécurité et préproduction

Date : 30 nov. 2026. Tout ce qui suit a été mesuré ou exécuté. Aucun déploiement public n'a eu lieu.

## 1. Corrigé

| ID | Problème | Correctif | Preuve |
|---|---|---|---|
| ISS-27 | Pages HTML servies **sans** CSP, X-Frame-Options ni nosniff (clickjacking possible). En nginx, un `add_header` dans `location /` annule ceux hérités du `server`. | `frontend/security_headers.conf`, inclus au niveau `server` et dans `location /`. Ajout de `Permissions-Policy`. | Avant, sur la production : `/` et `/inspections` ne renvoyaient que `Cache-Control`. Après : 4/4 en-têtes sur toutes les pages, en isolé comme en production. `e2e/csp-headers.spec.ts` vérifie aussi qu'il n'y a aucune violation de CSP. `application.spec.ts` réussit 4/4 sous la CSP. |
| ISS-09 | Exécuteur du simulateur à l'écoute sur `0.0.0.0:8765` | Écoute par défaut sur `127.0.0.1` ; Docker Desktop l'atteint via `host.docker.internal`. | `ss` ; AppDrone `online: True` ; test unitaire |
| ISS-11 | Deux exécuteurs possibles | Verrou `flock` et bail d'instance | 2e instance refusée ; 4 tests |
| ISS-16 | Schéma OpenAPI public, pas de modèle de préproduction | `docs_url`, `openapi_url` et `redoc_url` désactivés en `ENVIRONMENT=production`. Modèle `.env.preproduction.example`, sans aucune valeur réelle. | `test_openapi_schema_is_not_published_in_production` |
| ISS-25 | Dépendances non auditées | npm : Vitest 3.2.4 → 4.1.12 (dépendance de dev). | `npm audit` : 0 ; `pip-audit` backend : 0 |

## 2. Garde-fous existants, vérifiés

- **Démarrage en production refusé** (`backend/app/config.py`) dans ces cas :
  - `SECRET_KEY` de moins de 32 caractères, ou valeur de développement ;
  - `DEMO_SEED` actif ;
  - `SMTP_HOST` vide ;
  - `FRONTEND_URL` qui n'est pas en HTTPS.
- **Limitation de débit** sur la connexion et la réinitialisation du mot de passe (`auth.py`, `rate_limit`).
- **CORS** limité à `FRONTEND_URL`.
- **Exécuteur** : HMAC, nonce anti-rejeu, fenêtre de ±60 s. Le secret est monté en lecture seule (`/run/secrets`).
- **Ports Docker** publiés uniquement sur `127.0.0.1` : 8080, 8000, 8081 et 8001.
- **Pile de test** isolée (`residia-e2e`), avec ses propres volumes, ses propres images (`:e2e`) et Mailpit comme SMTP : aucun e-mail réel ne peut partir.

## 3. Restant (documenté, non masqué)

1. **TLS et HSTS** : aucun terminateur TLS dans le dépôt. Il dépend de l'hébergement choisi et doit être placé devant `WEB_PORT`, jamais exposer le port directement.
2. **Conteneur `uas_sim`** : 8 paquets sur 125 ont des avis connus, détaillés dans ISS-25. Il s'agit surtout de paquets système Ubuntu 22.04 requis par ROS 2 Humble. Le conteneur n'expose aucun service réseau. Une mise à niveau risque de casser ROS : à faire lors d'une reconstruction d'image validée.
3. **En-têtes dupliqués sur `/api`** : le backend et nginx ajoutent tous deux `nosniff` et `Referrer-Policy`. Les valeurs sont identiques, donc sans effet, mais à dédupliquer.
4. **La pile dite « production » (8080/8000) n'est pas une configuration de production.**
   - Elle tourne avec `ENVIRONMENT=development` et `DEMO_SEED=true` (comptes de démonstration), donc sans les garde-fous ci-dessus.
   - C'est acceptable pour un usage local en loopback, mais toute mise en ligne doit partir de `.env.preproduction.example`.
   - Seul son service web a été reconstruit (ISS-27). Son API garde l'ancien `main.py` jusqu'à une reconstruction autorisée ; en mode développement, la documentation OpenAPI reste visible de toute façon.
5. **Fichiers de secrets** : sauvegardés en 600 dans `backups/20261129_phase0/secrets/`. Jamais transmis à un service externe ; les audits de dépendances n'ont envoyé que des noms et versions de paquets.

## 4. Retour arrière

- Production web : l'image précédente est conservée sous `residia-web:before_iss27_20261130`.
- Configuration nginx d'origine : `backups/20261129_phase0/nginx.conf.orig`.
- `main.py` d'origine : `backups/20261129_phase0/main.py.orig`.
- Manifeste npm d'avant Vitest 4 : `package.json.vitest3` et `package-lock.json.vitest3`.
