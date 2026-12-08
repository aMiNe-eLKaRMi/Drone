# Rapport final de sécurité — 8 déc. 2026

Contexte : application **locale**, non exposée. Tous les ports écoutent sur `127.0.0.1` (8080, 8000, 8081, 8001, 9000). PostgreSQL (`residia-db-1`, `residia-e2e-db-1`) n'est joignable que depuis le réseau Docker.

## 1. Authentification et rôles

- Seules 4 routes sont publiques : `POST /auth/login`, `/auth/activate`, `/auth/reset-request`, `/auth/reset` (plus `GET /api/health`). Toutes les autres exigent `current_user` ou `administrator` (inventaire automatique des décorateurs de route).
- Contrôlés aujourd'hui :
  - **Client** et **technicien** reçoivent 403 sur `/api/ai/photos`, `/api/ai/results`, `/api/saada/missions`, les vidéos, la revue des constats et les photos de référence.
  - Le **client** ne télécharge que le PDF publié pour son logement. Il a reçu la notification ; la version 2 publiée après correction est visible.
  - Le **technicien** ne voit que son intervention et peut changer son état.
- Sessions (Playwright `session-security`) :
  - une session expirée côté serveur ramène à la connexion ;
  - l'ancien jeton est refusé après déconnexion ;
  - **10 essais par compte et par 15 min**, réussites comprises. Ce verrouillage s'est déclenché pendant la recette (« Trop de tentatives. Réessayez dans 15 minutes. »), preuve qu'il fonctionne.
- En-têtes et CSP (Playwright `csp-headers`) : présents, toutes les pages fonctionnent sous la CSP. L'audit de toutes les pages ne relève aucune violation CSP.

## 2. Secrets

| Fichier | Droits | Versionné ? |
|---|---|---|
| `AppDrone/.env` | 600 | non (`.gitignore`) |
| `backups/20261129_phase0/secrets/e2e.env` | 600 | non |
| `~/.config/appdrone/prod_accounts.txt`, `sonar.token`, `groq.key` | 600 | hors dépôt |

- Recherche de jetons dans le dépôt et les rapports (`gsk_…`, `squ_…`, `sqa_…`) : aucun résultat.
- Le jeton SonarQube est passé par l'environnement du scanner et par l'entrée standard de `curl`. Il n'a jamais été affiché ni écrit.
- Groq est désactivé : `GROQ_API_KEY` est absente des conteneurs.
- **Corrigé aujourd'hui** (SonarQube S2068) : `AppDrone/scripts/verify_persistence.py` contenait le mot de passe de démonstration en clair. Il le lit maintenant dans `DEMO_PASSWORD`.
- **Reste** : la valeur par défaut `demo_password` de `app/config.py` et `docker-compose.yml`, plus des tests qui l'utilisent. C'est le mot de passe des comptes de **test** semés. La production a ses propres mots de passe, régénérés le 7 déc. et définis dans `.env`.

## 3. Images et dépendances

- **Corrigé aujourd'hui** (SonarQube S6470) : `COPY . .` copiait le venv de développement (211 Mo), `.coverage` et `.ruff_cache` dans l'image de l'API. Le `.dockerignore` les exclut désormais. L'image passe de 697 à 410 Mo ; prod et test sont reconstruites et vérifiées.
  - Le `.env` et les données étaient déjà exclus.
  - L'API tourne sous l'utilisateur non-root `residia` (uid 10001).
- **Accepté** (S6471) : l'image web `nginx:1.28-alpine` démarre en root.
  - Elle ne sert que des fichiers statiques, derrière `127.0.0.1:8080`.
  - Passer à `nginx-unprivileged` imposerait de changer le port interne et la configuration : non fait, pour ne pas risquer la démonstration.
- **Accepté** (S5332) : l'exécuteur parle en HTTP sur `host.docker.internal:8765`.
  - Le canal est local à la machine et chaque requête est signée (HMAC, horodatage et nonce : une requête non signée reçoit « invalid request timestamp or nonce »).
- **Accepté** (S2612) : `reference_tool.py` écrit les fichiers de référence en 644.
  - L'API (autre utilisateur, dans le conteneur) doit les lire.
  - Ils ne contiennent aucun secret.
- **Dépendances** : `npm audit --omit=dev` donne 0 vulnérabilité. `pip-audit` n'est pas installé : le dernier contrôle Python date du 4 déc. (`FINAL_DEPENDENCY_SECURITY_REPORT.md`). Les images de base sont épinglées par empreinte.

## 4. Accès aux fichiers

- **Photos, vidéos et référence** : servies par l'API après contrôle de rôle, jamais par chemin libre. Les photos de référence passent par `point_id` (une valeur inconnue renvoie 404).
- **Vidéos** : seul l'administrateur y a accès, en 200 ou 206.
- **Montages** : référentiel et `rosbags` en lecture pour l'API. Le volume `residia_uploads_data` contient les pièces jointes.

## 5. Sauvegardes

Voir `FINAL_BACKUP_REPORT.md` : jeu final avec SHA-256 et restauration testée, copie sur `C:`. **La copie est sur le même disque physique que WSL** : elle ne protège pas contre un formatage ou une panne de `C:`.

## 6. Non fait / limites

- Pas de test d'intrusion. Pas de TLS : usage local uniquement ; à ajouter avant toute exposition.
- Le mot de passe PostgreSQL de production n'a pas été changé (A-18, BLOQUÉ). Le changer demande une opération coordonnée sur `.env` et le volume, non autorisée sans le propriétaire. La base n'est pas exposée hors de Docker.
