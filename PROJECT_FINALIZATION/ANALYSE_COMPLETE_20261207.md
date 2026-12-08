# Analyse complète du projet Drone — 7 décembre 2026

Ce fichier est hors du projet (scratchpad) : aucun fichier du dépôt n'a été créé, modifié, déplacé ni supprimé pendant l'analyse.
Vérification : `git status` identique avant et après. Les caches, la couverture, les builds et les traces Playwright sont tous allés dans le scratchpad.

## 1. Méthode

| Domaine | Ce qui a été fait réellement |
|---|---|
| Backend AppDrone | pytest dans un venv séparé (scratchpad), SQLite temporaire, couverture lignes + branches |
| Frontend | `tsc --noEmit`, Vitest + couverture v8, build Vite vers le scratchpad, `npm audit` |
| Simulateur | suite complète pytest dans `uas_sim` (`tests/` + `src/.../test`), `nice 19`, sans bytecode ni cache, chien de garde qui l'arrête si une mission démarre |
| Interface | 9 specs Playwright qui n'écrivent rien dans le dépôt, sur la pile de test 8081/8001 |
| API | test de fumée en lecture seule : 28 routes × 3 rôles, temps de réponse, cloisonnement entre clients |
| Sécurité | Bandit, ruff (B, S, PLW…), `pip-audit`, `npm audit`, en-têtes HTTP, ports exposés, configuration de production (variables non secrètes), vérification **locale** des empreintes de mots de passe |
| Qualité | ruff, radon (complexité cyclomatique), longueur des lignes, copies de code |
| Exploitation | services systemd, sauvegardes, images et volumes Docker, mémoire pendant un vol réel |
| SonarQube | **non exécuté** : serveur 26.12 opérationnel, mais aucun jeton fourni (`~/.config/appdrone/sonar.token` absent après plus d'une heure d'attente) |

Un vol réel de production a eu lieu pendant l'analyse : mission `e9853d94`, bâtiment B01, lancée à 10 h 29 par le compte n° 1. Il a été observé, sans aucune intervention.

## 2. Résultats des tests

| Suite | Résultat | Commentaire |
|---|---|---|
| Backend pytest | **115 réussis, 1 ignoré** (69 s) | couverture **83 %** (lignes + branches) |
| Frontend `tsc` | OK | |
| Frontend Vitest | **33/33** | couverture **15,5 %** des instructions, 10,4 % des branches |
| Build Vite | OK | bundle principal **1,10 Mo** (301 Ko gzip), avertissement > 500 Ko |
| `npm audit` / `pip-audit` | **0** vulnérabilité | |
| Simulateur (suite complète) | **589 réussis, 1 ignoré** (56 s) | 587/2 le 5 déc. : l'ignoré en moins demande un vol enregistré, présent maintenant |
| Playwright (specs sans écriture) | **17 tests réussis** sur 8 specs | la sonde `saada-outside-h-probe` est bloquée par la limite de connexions (HTTP 429, RI-08) |
| Playwright du 5 déc. (rappel) | 38 réussis, 3 en échec | données perdues (2) ; un test exige l'exécuteur arrêté (1) |

## 3. Ce qui fonctionne (vérifié)

- **Authentification et sessions :**
  - jetons hachés en HMAC ;
  - mot de passe argon2 vérifié en temps constant ;
  - limite de connexions ;
  - révocation des sessions au changement de mot de passe ;
  - jeton en `sessionStorage`.
- **Contrôle d'accès :** les 103 routes exigent une session, sauf `login`, `activate`, `reset-request` et `reset`.
  - Client et technicien reçoivent 403 sur les routes admin, IA et exécuteur.
  - Un client ne voit que ses biens : arbre Saada de 1,3 Ko pour Yasmine (4 appartements), 183 octets pour Mehdi (3), 44,5 Ko pour l'admin (240).
- **En-têtes HTTP :** CSP stricte, `X-Frame-Options DENY`, `nosniff`, `Referrer-Policy no-referrer`.
- **Ports :** tous les services sont liés à 127.0.0.1 ; PostgreSQL n'est pas exposé.
- **Parcours métier** (Playwright + e2e du 5 déc.) :
  - comptes et appartements ;
  - tickets, interventions et notifications ;
  - rapports PDF et leur cloisonnement par client ;
  - titres de pages ;
  - sécurité de session ;
  - absence de plantage côté client.
- **Chaîne drone → application :**
  - planification, lancement et suivi en direct ;
  - import des photos ;
  - analyse Groq, puis validation humaine, puis anomalie, rapport et intervention (validé le 5 déc.).
- **Sécurité du vol** (vol réel d'aujourd'hui) :
  - la garde mémoire a coupé la sortie, ramené le drone et l'a posé **sur H à 3,7 cm** ;
  - drone désarmé, 24 photos sur 24 prises sans échec avant la coupure.
- **Architecture IA conforme :**
  - aucune IA embarquée dans le chemin de vol ;
  - `torch` et `ultralytics` seulement dans les outils hors ligne et l'image archivée `docker/ai` ;
  - Groq uniquement côté backend, avec quotas et validation humaine obligatoire.
- **Dépendances :** aucune vulnérabilité connue (npm et pip backend).

## 4. Problèmes détectés

Priorités : **Critique** (bloque un usage sûr), **Élevée** (à traiter avant toute campagne ou exposition), **Moyenne** (prochaine session), **Faible** (amélioration).

### A-01 — Production avec les mots de passe de démonstration publics — Élevée (Critique si exposée)
- **Constat :** la pile de production (8080/8000) tourne avec `ENVIRONMENT=development` et `DEMO_SEED=true`. Les **7 comptes**, administrateur compris, acceptent le mot de passe de démonstration écrit en clair dans `backend/app/config.py:14`. Vérifié localement sur les empreintes, sans aucune connexion.
- **Cause :** passage en `production` non fait, car il exige HTTPS et un SMTP réel (choix d'hébergement en attente).
- **Conséquences :**
  - les garde-fous de `config.py:61-75` sont inactifs ;
  - le schéma OpenAPI est public (`/api/openapi.json` répond 200) ;
  - le panneau « Liens de développement » est actif ;
  - aucun e-mail réel n'est envoyé.
  Toute personne qui atteint le port 8000 peut se connecter en administrateur ; seule la liaison à 127.0.0.1 protège aujourd'hui.
- **Fichiers :** `AppDrone/.env`, `backend/app/config.py`, `backend/app/seed.py`.
- **Correction :** changer immédiatement les mots de passe des 7 comptes, ou mettre `DEMO_SEED=false` avec des comptes réels. Prévoir `ENVIRONMENT=production` (HTTPS + SMTP) avant toute exposition.
- Déjà signalé en partie (`08_SECURITY.md:34`), mais sans mention du mot de passe public sur le compte administrateur.

### A-02 — Aucune sauvegarde automatique, et pas de copie sur un autre disque — Élevée
- **Constat :** aucun timer systemd ni cron (seul `systemd-tmpfiles-clean`). Les sauvegardes de `PROJECT_FINALIZATION/backups` sont manuelles et sur le même disque virtuel WSL que les données.
- **Conséquence :** la perte du 4-5 déc. (1 905 photos, état de l'exécuteur, jeux de données, images du simulateur) peut se reproduire.
- **Fichiers :** `AppDrone/scripts/backup_restore.py` (outil présent, non planifié).
- **Correction :**
  - timer quotidien (dump PostgreSQL + volume `uploads` + `rosbags/app_missions` + base de l'exécuteur) ;
  - copie hors WSL (disque Windows ou externe) ;
  - test de restauration mensuel.

### A-03 — Mémoire insuffisante pour faire voler le drone en même temps que d'autres charges — Élevée
- **Constat** (vol réel `e9853d94`, 10 h 39) : la garde `host_memory_reserve` a coupé la sortie après 24 photos sur 112, avec 3 172 Mo libres pour un seuil de 3 500 Mo.
- **Au point bas :**

| Processus | Mémoire | CPU |
|---|---|---|
| `uas_sim` | 5,8 Go | 800 % |
| SonarQube | 2,1 Go | — |
| `flight-analytics-tools-run-…` (autre projet, lancé pendant le vol) | 1,2 Go | 350 % |
| Sessions de l'analyse | environ 0,35 Go | — |

  Machine : 15,6 Go visibles par WSL, swap 4 Go.
- **Conséquence :** une campagne longue s'arrête dès qu'un autre service lourd tourne. La sécurité fonctionne, mais la mission échoue.
- **Correction :**
  - consigne d'exploitation : SonarQube et les autres projets arrêtés pendant les vols ;
  - vérification de la mémoire libre **avant** le décollage, côté exécuteur, avec un refus explicite ;
  - limites `mem_limit` sur SonarQube et les autres piles ;
  - ou plus de mémoire pour WSL (`.wslconfig`).

### A-04 — Mission en échec sans message d'erreur — Moyenne
- **Constat :** mission `e9853d94` enregistrée `finished`, exécuteur `failed`, avec `error` vide dans la table et dans `executor_status`. La raison n'existe que dans `navigation.log` (`stop_reason` du statut de vol).
- **Conséquence :** l'interface ne dit pas pourquoi la mission a échoué. L'opérateur ne peut pas distinguer une panne d'une coupure de sécurité réussie avec atterrissage sur H.
- **Fichiers :** `Autonomous-Drone-Inspection/scripts/appdrone_executor.py` (calcul de l'état final), `AppDrone/backend/app/simulator.py` (relais du statut).
- **Correction :** reporter `flight.stop_reason` et `return_result` dans `error`, ou dans un champ dédié affiché par l'interface.

### A-05 — Retour à H interrompu par une carte d'obstacles périmée (RI-01) — Élevée
- **Constat :** le 5 déc., la carte avait 141 s de retard, puis `AUTO.LAND` a posé le drone à 22 m de H (désarmé). Cause racine non analysée. Aujourd'hui, le retour s'est bien passé.
- **Fichiers :** `scripts/navigation/path_follower.py`, `scripts/navigation/safety/*`, carte octomap.
- **Correction :** analyser le rosbag de la mission `19767178`. Hypothèse plausible à vérifier : la saturation CPU et mémoire (voir A-03) retarde la carte.

### A-06 — Clé Groq exposée, puis perdue à chaque redémarrage (RI-05, RI-06, RI-07) — Élevée
- **Constat :**
  - la clé a été collée en clair dans une conversation ;
  - la production la perd à chaque démarrage de Windows (constaté deux fois, remise à la main ce matin) ;
  - la valeur par défaut `groq_max_completion_tokens=1200` (`config.py:44`) fait échouer une analyse sur trois avec le raisonnement `medium`.
- **Correction :**
  - régénérer la clé ;
  - la persister (`ensure_docker_mounts.sh` via `compose_with_groq.sh`, ou `.env` en mode 600) ;
  - mettre 3 000 par défaut, ou dans `.env`.

### A-07 — Fiabilité scientifique de l'analyse IA non établie — Élevée (pour l'usage métier)
- **Constat :** un seul essai, 3 photos, sur un décor simulé. Aucune évaluation indépendante sur des photos réelles annotées. Jeux de données IA perdus (RI-03).
- **Conséquence :** les résultats Groq ne peuvent être que des suggestions ; la validation humaine reste obligatoire (déjà imposée par le code).
- **Correction :** constituer un jeu de test annoté (catégories fissure, fuite, décollement, corrosion, gonflement, sans défaut) et mesurer précision et rappel avant tout usage décisionnel.

### A-08 — Simulateur non reproductible (RI-04) — Moyenne
- **Constat :** l'image `uas/sim_stack` (7,4 Go) et le volume `px4_build` n'ont jamais été exportés. Une reconstruction installe des versions plus récentes : MAVROS 2.17 et Gazebo ont déjà cassé le démarrage le 5 déc.
- **Correction :** `docker save` de l'image et archive du volume, hors WSL. Figer les versions apt dans le Dockerfile.

### A-09 — Images Docker non figées — Faible
- **Constat :** `postgres:17-alpine` et `alpine:3.21` sont des étiquettes flottantes (`docker-compose.yml:4,17`).
- **Correction :** figer la version mineure, ou le digest.

### A-10 — Interface : couverture de tests unitaires faible et pas d'ESLint — Moyenne
- **Constat :** Vitest couvre 15,5 % des instructions. Il n'y a ni ESLint ni script `lint` ; `prettier` est installé mais non appliqué. Les parcours sont couverts par Playwright, que SonarQube ne compte pas.
- **Conséquence :** le Quality Gate SonarQube échouera probablement sur la couverture du frontend ; régressions possibles dans la logique des pages.
- **Fichiers :** `AppDrone/frontend/src/pages/*` (`DetailPage.tsx` 1 193 lignes, `EntityForm.tsx` 1 184, `BusinessPanels.tsx` 1 103).

### A-11 — `InspectionsPage.tsx` illisible (code compacté) — Moyenne
- **Constat :** 153 lignes, dont 45 de plus de 300 caractères ; **une ligne fait 11 575 caractères**. C'est la page de pilotage des missions de drone, la plus critique.
- **Conséquence :** relecture, revue et débogage presque impossibles ; diffs Git inexploitables ; SonarQube signalera des fonctions démesurées.
- **Correction :** reformater avec prettier, puis découper en composants (planification, suivi, reprise, historique).

### A-12 — Complexité très élevée dans le code critique — Moyenne
- **Constat** (radon) : 91 fonctions de rang D à F. Les pires :

| Fonction | Fichier | Complexité |
|---|---|---|
| `import_run` | backend `simulator.py` | 179 |
| `PathFollower._timer_cb` | `path_follower.py` | 167 |
| `Handler.do_POST` | `appdrone_executor.py` | 141 |
| `startup_retry_checks` | `appdrone_executor.py` | 112 |
| `sitl_loss_checks` | `appdrone_executor.py` | 103 |

  `appdrone_executor.py` fait 2 541 lignes, `run_full_inspection.sh` 1 170 lignes.
- **Conséquence :** risque de régression élevé à chaque correction ; tests difficiles à écrire. La couverture du backend `simulator.py` est de 73 %.
- **Correction :** découpage progressif, couvert par les tests existants (587 tests simulateur).

### A-13 — Exceptions avalées et chaînage perdu — Faible
- **Constat :** ruff signale 57 `except Exception` génériques (BLE001), 25 `raise` sans `from` (B904) et 9 `try/except/pass` (S110), surtout dans `simulator.py`, `appdrone_executor.py` et `saada_sorties.py`.
- **Conséquence :** des causes d'erreur disparaissent des journaux, comme A-04.

### A-14 — Bundle frontend de 1,1 Mo — Faible
- **Constat :** un seul fragment de 1,10 Mo (301 Ko gzip) ; seul `SaadaModelViewer` est séparé.
- **Correction :** chargement différé par page (`React.lazy`) pour l'IA, les inspections et le tableau de bord.

### A-15 — Temps de réponse élevés sur quelques routes admin — Faible
- **Constat** (pile de test) : `/catalog` 1,15 s, `/action-center` 0,67 s, `/dashboard` 0,43 s, `/saada/tree` 0,32 s. Les autres routes restent sous 70 ms.
- **Correction :** profilage SQL (requêtes N+1 probables), cache court.

### A-16 — Données historiques perdues (RI-03) — Élevée (non récupérable sans autre copie)
- **Constat :**
  - 98 pièces jointes en 404 dans la page admin ;
  - mission de campagne `c880868e` sans ses vols ;
  - 23 missions « planifiées » de production probablement à recalculer.
- **Conséquence :** 2 des 3 échecs Playwright du 5 déc. ; affichages incomplets.

### A-17 — Fuite mémoire du rendu GPU sous WSL (RI-02) — Moyenne
- Toujours présente : 345 Mo/min. Elle est contournée par le rendu logiciel, qui charge le CPU et alimente A-03.

### A-18 — Mot de passe PostgreSQL de production identique à `.env.example` (RI-09) — Moyenne
- Base non exposée, mais il faut le changer lors d'une maintenance planifiée.

### A-19 — Outillage des tests — Faible
- **Constat :**
  - les specs Playwright se bloquent sur la limite de connexions (RI-08) ;
  - 21 specs écrivent dans `docs/validation` et écrasent des preuves suivies par Git (RI-15) ;
  - les tests du simulateur exigent `MPLBACKEND=Agg` (RI-12) ;
  - le backend n'a pas `pytest-cov` dans `requirements-dev.txt`, alors que `sonar_scan.sh` utilise `--cov` ;
  - `sonar_scan.sh` pointe encore sur les anciens chemins `/home/amine/Project/AppDrone` (qui ne marchent que grâce aux liens symboliques).
- **Correction :**
  - jeton de session partagé entre les specs (`storageState`) ;
  - sorties dans `test-results/` ;
  - `MPLBACKEND` dans `conftest.py` ;
  - `pytest-cov` dans les dépendances de développement.

### A-20 — Restes et code mort — Faible
- **Constat :**
  - `scripts/build_clip_embeddings.py:101` remplace l'embedding texte par un vecteur aléatoire (`torch.randn`), ce qui est trompeur ;
  - 47 copies de code « baseline » sont suivies dans `docs/validation/saada_*` ;
  - imports inutilisés dans `alembic/env.py`, une migration et `scripts/generate_project_report.py` ;
  - 93 chemins absolus vers l'ancienne arborescence.
- **Correction :** archiver ou supprimer (avec accord), passer aux chemins relatifs.

### Faux positifs écartés
- Bandit B608 : SQL construit à partir de constantes ou de noms validés par une regex.
- B310 : schéma limité à http(s) par un validateur.
- B023 : lambda consommée immédiatement.
- S105 : valeurs par défaut de développement, refusées en production.
- B615 : script hors ligne.

## 5. SonarQube

- **Statut : non réalisé.** SonarQube 26.12 tourne sur http://localhost:9000, mais aucun identifiant n'a été transmis à cette session.
- **Ce que l'analyse donnera probablement**, d'après les outils locaux équivalents (estimation, pas un résultat SonarQube) :
  - **Bugs / fiabilité :** peu de vrais bugs (pyflakes propre, `tsc` strict OK) ; quelques signalements sur les exceptions génériques (A-13).
  - **Vulnérabilités :** probablement aucune (dépendances propres, pas d'injection SQL réelle).
  - **Security Hotspots :** sous-processus (`subprocess`, environ 60 occurrences, exécuteur et scripts), `urlopen` (exécuteur, protégé), mots de passe par défaut de `config.py`, parsing XML de fichiers SDF locaux, HMAC/aléa. À revoir un par un, la plupart « sûrs ».
  - **Code Smells :** nombreux, principalement complexité cognitive (A-12), fonctions longues, ligne de 11 575 caractères (A-11), arguments par défaut `Depends()` (idiome FastAPI, faux positif).
  - **Couverture :** backend environ 83 % ; frontend environ 15 % ; simulateur environ 63 % (rapport du 4 déc.).
  - **Duplication :** faible dans les sources analysées. Les copies `docs/validation/*/baseline` sont hors du périmètre `sonar.sources`.
- **Pour la lancer**, une fois le jeton dans `~/.config/appdrone/sonar.token` : scanner `@sonar/scan` avec `sonar.working.directory` et les rapports de couverture dans le scratchpad, pour ne rien écrire dans le projet. Arrêter tout vol pendant l'analyse (A-03).

## 6. Plan d'action priorisé

| # | Action | Problèmes | Priorité | Effort estimé |
|---|---|---|---|---|
| 1 | Changer les mots de passe des 7 comptes de production (ou désactiver `DEMO_SEED`) | A-01 | Critique si exposé / Élevée | 30 min |
| 2 | Régénérer la clé Groq, la persister, `GROQ_MAX_COMPLETION_TOKENS=3000` par défaut | A-06 | Élevée | 1 h |
| 3 | Sauvegarde automatique + copie hors WSL + export de l'image et du volume PX4 | A-02, A-08 | Élevée | 0,5-1 j |
| 4 | Règle d'exploitation « pas d'autre charge lourde pendant un vol » + contrôle mémoire avant décollage | A-03 | Élevée | 0,5 j |
| 5 | Analyse de la cause racine du retour à H raté (carte périmée) | A-05 | Élevée | 1-2 j |
| 6 | Raison de l'arrêt visible dans l'interface | A-04, A-13 | Moyenne | 0,5 j |
| 7 | Lancer SonarQube, traiter les Hotspots et le Quality Gate | §5 | Moyenne | 1 j |
| 8 | Reformater et découper `InspectionsPage.tsx`, ajouter ESLint, viser 50 % de couverture frontend | A-10, A-11 | Moyenne | 2-3 j |
| 9 | Jeu d'évaluation IA annoté + mesure de précision et rappel | A-07 | Élevée (métier) | 3-5 j |
| 10 | Passage en `ENVIRONMENT=production` (HTTPS, SMTP, nouveau mot de passe PostgreSQL) avant toute exposition | A-01, A-18 | Élevée (si exposé) | 1-2 j |
| 11 | Refactorisation progressive de l'exécuteur et de `path_follower` | A-12 | Moyenne | 1-2 sem. |
| 12 | Outillage des tests, restes, performances | A-14, A-15, A-19, A-20 | Faible | 2-3 j |

## 7. Estimation de l'avancement

| Composant | Avancement | Justification |
|---|---|---|
| Application web AppDrone (métier, rôles, rapports, interventions) | **~85 %** | fonctionnalités complètes et bien testées (backend 83 %) ; reste la production réelle (HTTPS, SMTP, comptes) et la dette du frontend |
| Simulateur et vol autonome | **~65 %** | missions de bout en bout réussies, atterrissages précis, sécurités efficaces ; mais 2 vols sur 3 récents interrompus (retour raté le 5 déc., coupure mémoire aujourd'hui), donc une campagne complète n'est pas encore fiable |
| Analyse IA (Groq) | **~50 %** | intégration, quotas et validation humaine faits ; aucune évaluation de fiabilité, jeux de données perdus |
| Exploitation (sauvegardes, reproductibilité, secrets, mise en production) | **~35 %** | pas de sauvegarde automatique, image non exportée, clé non persistée, production en mode démo |
| Qualité du code (SonarQube) | **non mesurée** | analyse non lancée faute de jeton |

**Estimation globale : environ 65-70 %.** Le produit fonctionne en démonstration locale de bout en bout. Il n'est pas prêt pour une utilisation réelle ou exposée, ni pour une campagne complète sans surveillance, tant que les points 1 à 5 du plan ne sont pas traités.
