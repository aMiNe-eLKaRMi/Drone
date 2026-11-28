# Résidia V2 — Gestion immobilière et maintenance

Application web en français : patrimoine, clients, achats, inspections **manuelles**, signalements et interventions. Le PDF fourni sert de contexte au projet futur ; la demande de cette version définit le périmètre réalisé ici.

Les [parcours et règles V2](docs/regles_metier_v2.md) décrivent les inspections technicien, les reprises, les rendez-vous et les publications versionnées. Consulter aussi le [diagnostic initial](docs/diagnostic_metier.md), les [vérifications V2](docs/verification_v2.md), le [guide d’exploitation](docs/exploitation.md) et les [évolutions futures](docs/evolutions_futures.md).

Pour piloter les vols simulés de Résidence Saada depuis le navigateur, suivre le [guide AppDrone ↔ simulateur WSL](docs/saada-simulator.md).

Le [rapport PDF](docs/rapport_projet.pdf) et sa [source Markdown](docs/rapport_projet.md) sont les archives de présentation **V1**, antérieures aux corrections métier V2.

## Lancement avec Docker

Prérequis : Docker Desktop démarré et Docker Compose v2. Depuis ce dossier :

```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
```

- Application : **http://localhost:8080**
- Documentation OpenAPI interactive : **http://localhost:8000/api/docs**
- Santé API et connexion à la base : **http://localhost:8000/api/health**

Le premier démarrage applique la migration Alembic puis insère les données de démonstration si `DEMO_SEED=true`. Le démarrage suivant conserve les données existantes. PostgreSQL et les pièces jointes utilisent deux volumes persistants distincts. La base n’expose aucun port vers l’hôte.

```bash
docker compose logs --tail=100 api
docker compose restart
docker compose down
docker compose up -d
```

`down` conserve les volumes. N’utilisez pas `down -v` si vous souhaitez garder les données. Le serveur web et l’API sont liés à l’interface locale `127.0.0.1`.

## Comptes fictifs

Mot de passe commun avec `.env.example` : **`DemoResidia2026!`**.

| Rôle | Email | Particularité |
| --- | --- | --- |
| Administrateur | `admin@residia.demo` | Lina Benali, gestion complète |
| Client | `yasmine@residia.demo` | Trois appartements dans deux résidences |
| Client | `mehdi@residia.demo` | Vérification de l’isolation entre clients |
| Client | `salma@residia.demo` | Compte client supplémentaire |
| Client | `omar@residia.demo` | Compte client supplémentaire |
| Technicien | `amine@residia.demo` | Plomberie et étanchéité |
| Technicien | `nora@residia.demo` | Structure et revêtements |

Les boutons de démonstration remplissent le formulaire avec ces identifiants ; ils ne sont affichés que lorsque `DEMO_SEED=true`. Si vous personnalisez `DEMO_PASSWORD`, saisissez le mot de passe personnalisé dans le formulaire. Le seed conserve deux résidences, quatre bâtiments, seize appartements et les dossiers V1. Il ajoute des zones communes réutilisables et une inspection à renseigner par Amine. Toutes ces données sont fictives ; aucun rendez-vous confirmé ni aucune coordonnée géographique ne sont inventés.

## Parcours utilisables

1. **Achat et activation** : l’administrateur ouvre « Achats & propriétaires », choisit un appartement et un client existant, ou renseigne l’email et le nom d’un nouveau client. L’email est normalisé et unique. Un nouveau compte reçoit une invitation ; le client définit lui-même son mot de passe (12 caractères minimum).
2. **Invitation sans email** : en développement, le lien apparaît après création et dans « Mon profil → Liens de développement » de l’administrateur. Il est à usage unique et expire après 48 heures. L’administrateur peut renouveler une invitation depuis le détail du compte. Une réinitialisation expire après une heure. Les clients et techniciens n’ont pas accès à cette liste.
3. **Biens du client** : le client retrouve ses appartements, les inspections publiées, les rapports, les signalements et les interventions autorisés. Les contrôles s’appliquent à chaque requête serveur, y compris les téléchargements.
4. **Inspection technicien** : l’administrateur affecte la visite ; le technicien autorisé renseigne observations, anomalies proposées et photos puis soumet. L’administrateur approuve ou demande des corrections avant toute publication. Réalisation, validation et publication sont séparées.
5. **Parties communes** : façade, toiture, escalier, parking, ascenseur et local technique sont des zones réutilisables. Une anomalie commune peut n’affecter directement aucun appartement. Les destinataires de communication sont sélectionnés séparément. Un signalement client reste privé même s’il concerne une zone commune.
6. **Rapport** : chaque publication crée une version datée et numérotée, avec auteur, destinataires, instantané public et copies privées des photos sélectionnées. Le PDF d’une ancienne version conserve son contenu. Une correction suit retrait de publication, demande de corrections, nouvelle validation et nouvelle publication.
7. **Signalement mobile** : quatre étapes, bien prérempli depuis sa fiche, brouillon conservé en cas d’erreur, photos, clé d’envoi contre les doublons et référence après création. Le client choisit son appartement ou une zone autorisée.
8. **Intervention et résolution** : le technicien remet son compte rendu ; l’administrateur valide la clôture des travaux. Le problème exige ensuite une confirmation explicite ou une décision administrative motivée. Le délai normal de retour client est de sept jours ; une visite de contrôle peut être imposée. Fermer toutes les interventions ne résout jamais automatiquement le problème.
9. **Reprise** : « Le problème persiste » crée un dossier motivé, avec photo facultative et examen administratif. Une reprise acceptée peut recevoir de nouveaux travaux ; le dossier initial garde son historique. Une reprise déjà ouverte empêche la répétition de la demande sur le même problème pour le même client.
10. **Organisation** : créneaux de début/fin, disponibilité client, accès autorisé, proposition distincte de la confirmation, conflit de technicien et reports/annulations motivés. L’échéance de traitement est séparée du rendez-vous. L’attente exige explication, responsable, prochaine action et relance. La priorité reste indépendante de la gravité ; les changements sont justifiés.
11. **Communication** : le personnel choisit message public ou note interne avant l’envoi. Les restrictions s’appliquent aux fichiers, téléchargements, notifications et PDF. Les tableaux de bord ouvrent des dossiers et des listes filtrées selon le rôle.
12. **Transfert** : un transfert exige une confirmation explicite et conserve l’achat précédent. L’ancien propriétaire perd l’accès aux dossiers associés. Le nouveau propriétaire n’hérite ni des signalements privés ni des versions de rapports publiées pour l’achat précédent ; une nouvelle publication peut le désigner.

Les listes disposent de recherche, pagination et filtres d’état lorsqu’ils s’appliquent. Les suppressions demandent confirmation ; les ressources référencées et l’historique sont protégés par les contraintes de la base. Les comptes sont désactivés plutôt que supprimés.

## Architecture

```text
frontend/                 React 19, TypeScript, Vite, Tailwind CSS
  src/pages/              Espaces, formulaires, dossiers, profil
  src/api.ts              Requêtes authentifiées et téléchargements
  e2e/                    Parcours navigateur Playwright
backend/
  app/models.py           Modèle SQLAlchemy et contraintes
  app/access.py           Autorisations par rôle et ressource
  app/auth.py             Sessions, activation, réinitialisation
  app/api.py              API métier et indicateurs
  app/files.py            Validation et stockage privé
  app/reports.py          PDF depuis les instantanés filtrés
  app/report_versions.py  Publications et photos immuables
  app/business.py         Actions, reprises et tableaux de bord
  app/workflows.py        Validation, résolution, attente et rendez-vous
  app/mail_queue.py       Échecs email chiffrés et reprises
  app/services.py          Transitions, notifications et audit
  app/seed.py              Démonstration idempotente
  alembic/versions/        Schémas V1 et migration conservatrice V2
  tests/                  Tests métier et sécurité
scripts/backup_restore.py  Sauvegarde coordonnée et restauration isolée
docker-compose.yml        PostgreSQL 17 + FastAPI + Nginx/React
```

Le navigateur appelle `/api` sur le même serveur Nginx. Nginx transmet les requêtes à FastAPI ; SQLAlchemy accède à PostgreSQL. Les fichiers restent dans un volume privé et sont servis uniquement après autorisation. Aucun répertoire de téléversement n’est publié comme fichier statique.

Voir [l’architecture détaillée](docs/architecture.md) et [les vérifications](docs/verification.md).

## Sécurité et configuration

- Mots de passe hachés avec Argon2id ; aucun mot de passe client créé ou envoyé en clair.
- Sessions opaques aléatoires de 12 heures, empreinte HMAC en base, révocation à la déconnexion, à la désactivation et au changement de mot de passe. Le navigateur garde le jeton dans `sessionStorage` de l’onglet.
- Invitations et liens de réinitialisation hachés, expirants et consommés dans une transaction. Seul le mode développement conserve temporairement le jeton récupérable par l’administrateur.
- Limitation persistante des tentatives de connexion et demandes de réinitialisation ; réponse identique pour un email connu ou inconnu.
- Images JPEG/PNG/WebP vérifiées, limitées à 24 mégapixels et réencodées en JPEG avec retrait des métadonnées. Taille maximale : 10 Mo par fichier. PDF simples de 50 pages maximum, sans formulaire, annotations, pièce embarquée ou action automatique acceptés ; documents servis en téléchargement.
- Transactions et verrouillage PostgreSQL pour les achats et la consommation des liens ; un index partiel impose un seul propriétaire courant.
- Documentation OpenAPI, validation Pydantic, contraintes SQL et journal d’audit.

Pour une installation avec des données réelles : configurez `ENVIRONMENT=production`, `DEMO_SEED=false`, une `SECRET_KEY` aléatoire d’au moins 32 caractères, SMTP et une `FRONTEND_URL` HTTPS. L’application refuse de démarrer en production avec la clé de développement, le seed activé, SMTP absent ou une URL HTTP. Placez le service derrière votre terminaison TLS et adaptez les ports à votre infrastructure. Utilisez par exemple un mot de passe PostgreSQL hexadécimal aléatoire ; sinon encodez les caractères réservés dans l’URL de connexion.

Utilisez une base distincte et vide pour la production : désactiver le seed ne supprime pas les comptes fictifs déjà créés.

Créer le premier administrateur d’une base vide, sans placer son mot de passe dans l’historique du shell :

```bash
docker compose exec api python -m app.create_admin
```

SMTP est facultatif en développement. Configurez `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` et `SMTP_STARTTLS`. En cas d’échec SMTP, le compte et l’achat restent enregistrés ; le travail email est conservé avec un code d’erreur et peut être repris dans « Envois email » ou avec `python -m app.mail_queue --limit 20`. Un lien expiré nécessite une nouvelle invitation. La livraison SMTP n’a pas été testée avec un fournisseur externe. Voir le [guide d’exploitation](docs/exploitation.md).

## Développement sans Docker

Prérequis : Python 3.12 ou supérieur, Node 22.12 ou supérieur. PostgreSQL est la base cible. SQLite est également supporté pour les tests rapides et un démarrage local sans serveur SQL.

Depuis le dossier du projet :

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
cd backend
../.venv/bin/alembic upgrade head
DEMO_SEED=true ../.venv/bin/python -m app.seed
DEMO_SEED=true ../.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Dans un deuxième terminal, depuis le dossier du projet :

```bash
cd frontend
npm ci
npm run dev
```

Application : http://localhost:5173. Sans variable `DATABASE_URL`, le stockage local est `backend/data/residia.db` et les pièces jointes sont dans `backend/data/uploads`. Pour PostgreSQL, exportez `DATABASE_URL=postgresql+psycopg://utilisateur:mot_de_passe@hote:5432/residia` avant les commandes Alembic, seed et Uvicorn. Le fichier `.env` racine est utilisé par Compose ; le développement Python lit les variables exportées ou un éventuel `backend/.env`. N’exécutez pas simultanément l’API Docker et l’API locale sur le même port.

## Tests reproductibles

Tests API sur une base SQLite temporaire, créée puis migrée par les fixtures :

```bash
cd backend
../.venv/bin/python -m pytest -q
```

La suite n’utilise jamais la base de démonstration. Pour PostgreSQL, fournissez une base dédiée nommée `residia_test` ; la suite vide exclusivement cette base entre tests. Exemple si PostgreSQL écoute localement sur 5432 :

```bash
cd backend
TEST_DATABASE_URL=postgresql+psycopg://residia:mot_de_passe@localhost:5432/residia_test ../.venv/bin/python -m pytest -q
```

Vérification TypeScript et compilation de production :

```bash
cd frontend
npm run build
```

Tests navigateur sur une instance Docker séparée (Google Chrome installé) :

```bash
docker compose build
WEB_PORT=8081 API_PORT=8001 FRONTEND_URL=http://localhost:8081 docker compose --env-file .env.example -p residia-e2e -f docker-compose.yml -f docker-compose.test.yml up -d --no-build
cd frontend
npm ci
npm run test:e2e
```

Les tests navigateur créent un achat sur `D-101` et d’autres dossiers : ils doivent être lancés uniquement sur une instance de test, jamais sur vos données réelles. Arrêter l’instance de test sans toucher à l’application principale :

```bash
WEB_PORT=8081 API_PORT=8001 FRONTEND_URL=http://localhost:8081 docker compose --env-file .env.example -p residia-e2e -f docker-compose.yml -f docker-compose.test.yml down
```

Les volumes `residia-e2e_*` sont propres aux tests et peuvent être supprimés manuellement pour relancer un parcours sur une base neuve. Les tests navigateur fonctionnent aussi avec `E2E_BASE_URL` pointant vers une autre instance de test.

## Migration et exploitation

La migration `7f007663d731` conserve les données V1, prépare les zones et destinataires et fige les anciens rapports avec une mention historique. Les anciennes résolutions automatiques restent signalées comme non confirmées. Une sauvegarde coordonnée et une restauration séparée sont requises avant une mise à jour avec des données réelles. Les commandes et les essais réalisés sont dans [exploitation.md](docs/exploitation.md).

## Limites de cette version

- Les versions de rapports sont des instantanés applicatifs privés ; elles ne sont pas signées ni certifiées pour un archivage probatoire. Les versions V1 ont été capturées lors de la migration, faute d’archives antérieures.
- Les photos directement liées à une inspection sont communes à ses destinataires explicites. Une photo réservée à certains biens doit être attachée à l’anomalie correspondante.
- Le catalogue des options de formulaire est limité à 1 000 éléments par catégorie ; les listes principales sont paginées. Le centre d’actions personnel présente un nombre limité de dossiers récents, avec accès aux listes complètes.
- Les notifications sont actualisées à la navigation et toutes les 30 secondes. Les emails disposent d’un suivi et d’une reprise, mais le premier essai est synchrone ; aucun worker permanent n’est installé et le SMTP externe reste à vérifier.
- La sauvegarde et la restauration disposent d’un script vérifié ; aucune planification, rétention ou copie hors machine n’est installée automatiquement. Pas d’antivirus externe, de MFA ni de supervision hébergée.
- Incidents regroupés, équipements, maintenance préventive, carte, drone et IA sont réservés à une [phase suivante](docs/evolutions_futures.md).
