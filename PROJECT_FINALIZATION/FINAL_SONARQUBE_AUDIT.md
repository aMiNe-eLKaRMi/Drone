# Audit SonarQube — refonte web du 8 déc. 2026 (soir)

**Statut :**
- **AppDrone : Quality Gate PASSED** après corrections ;
- **Simulateur : Quality Gate ERROR**, uniquement sur la couverture du code nouveau. Ce code vient du commit utilisateur `999a814` du 8 déc. à 15:58, et le simulateur n'a pas été modifié par la refonte.

Le jeton est lu dans `~/.config/appdrone/sonar.token` ; il n'a jamais été affiché.

Méthode : `PROJECT_FINALIZATION/sonar_scan.sh` (tests et couverture frescos, puis analyse des deux projets). Le code nouveau est défini par rapport à l'analyse précédente, celle de 13:17 UTC.

| Projet | Mesure | Analyse de 14 h (après corrections) | Refonte, 1re analyse | Refonte, finale |
|---|---|---|---|---|
| AppDrone | Quality Gate | PASSED | **ERROR** (couverture du nouveau code 68,5 %, 15 nouvelles violations) | **PASSED** |
| | Nouvelles violations | — | 15 | **0** |
| | Couverture du nouveau code | — | 68,5 % | **82,6 %** (seuil 80 %) |
| | Bugs | 31 | 39 | **30** |
| | Vulnérabilités | 2 | 2 | 2 |
| | Code smells | 8 | 14 | 8 |
| | Security hotspots | 0 | 0 | 0 |
| | Couverture globale | 60,2 % | 62,2 % | **67,3 %** |
| | Duplication | 0,5 % | 0,5 % | 0,5 % |
| | Lignes de code | 25 913 | 29 801 | 29 815 |
| Simulateur | Quality Gate | PASSED | ERROR | ERROR |
| | Nouvelles violations | — | 0 | 0 |
| | Couverture du nouveau code | — | 0,0 % (1 112 lignes nouvelles, 407 à couvrir) | 0,0 % |
| | Bugs / vulnérabilités / smells | 0 / 2 / 0 | 0 / 2 / 0 | 0 / 2 / 0 |

Preuves dans `evidence/sonar/` :
- `redesign_20261208_*` : première analyse et liste des 15 problèmes (`…_AppDrone_new_issues.json`) ;
- `redesign_20261208_after_*` : après les corrections ;
- `redesign_20261208_final_*` : avec les tests ajoutés, et les conditions des portes (`*_gate.json`).

## Les 15 nouvelles alertes, toutes dans le code de la refonte, toutes corrigées

| Règle | Où | Correction |
|---|---|---|
| python:S8786 (regex à retour arrière) | `hub/naming.py` | Les chiffres finaux du code sont lus sans expression régulière |
| typescript:S9383 ×9 (promesse non gérée) | `InspectionDetail.tsx` ×3, `Spaces.tsx` ×6 | `void navigate(...)` et `void publish()` ; `load()` termine par `.catch` ; actions de notification dans des fonctions `try/catch` qui affichent l'erreur |
| typescript:S6848 ×3 (élément interactif non natif) | fonds des modales | `role="presentation"` (le clic hors de la fenêtre la ferme ; la touche Échap reste disponible) |
| typescript:S6853 ×2 (libellé sans texte accessible) | Cases à cocher des techniciens et des appartements | `aria-label` explicite |

## Couverture du code nouveau

Tests ajoutés pour atteindre le seuil, sans exclusion de fichiers ni baisse du seuil :
- `frontend/src/__tests__/hub.test.tsx` : 17 tests de composants (explorateur, détail, visionneuse, validation groupée, vidéo, PDF, assistant d'intervention, interventions par rôle, tableau de bord, biens, associations, notifications) ;
- `backend/tests/test_inspection_hub.py` : 13 tests (images, miniatures, téléchargement et vidéos ajoutés).

## Limite (simulateur, WR-04)

Le code nouveau du simulateur (commit `999a814`) n'a pas de rapport de couverture.
- Ses tests tournent dans `uas_sim`, où `pytest-cov` n'est pas installé.
- Certains tests démarrent des processus de simulation (`test_gazebo_health`, `test_launch_parameters`).
- La mission interdit toute simulation et toute modification du simulateur pour la partie web : rien n'y a été lancé ni installé.

Le simulateur n'a **aucune nouvelle violation**. `git status` n'y montre aucun fichier modifié.

---

# Audit SonarQube final — 8 déc. 2026 (14 h, avant la refonte)

**Statut : ANALYSÉ.** Quality Gate **PASSED** pour les deux projets, avant et après corrections.

- Serveur : SonarQube 26.12 sur `http://localhost:9000`, état `UP`.
- Jeton : lu dans `~/.config/appdrone/sonar.token` (600), jamais affiché ni écrit.
  - Il est valide (`/api/authentication/validate`) avec les droits globaux `scan` et `provisioning`.
  - Il ne permet ni de commenter ni de changer le statut des alertes (403 sur `issues/add_comment`) : la revue est consignée ici, pas dans SonarQube.
- Projets : `AppDrone` et `Autonomous-Drone-Inspection`, analysés séparément. Ils n'existaient plus sur ce serveur : la première analyse les a recréés.
- `sonar_scan.sh` lit désormais le jeton dans son fichier si la variable est absente, et la durée est bornée (Quality Gate ≤ 900 s, appel ≤ 45 min). Le périmètre (`sonar-project.properties`) n'a pas été réduit.

## Mesures

| Projet | Mesure | 4 déc. (serveur précédent) | 8 déc. avant corrections | 8 déc. après corrections |
|---|---|---|---|---|
| AppDrone | Quality Gate | OK | **PASSED** | **PASSED** |
| | Lignes de code | 21 110 | 25 912 | 25 913 |
| | Bugs | 36 | 42 | **31** |
| | Vulnérabilités | 3 | 3 | **2** |
| | Security hotspots | 0 | 0 | 0 |
| | Code smells | 8 | 8 | 8 |
| | Couverture | 38,6 % | 60,2 % | 60,2 % |
| | Duplication | 0,7 % | 0,5 % | 0,5 % |
| | Notes fiabilité / sécurité / maintenabilité | C / D / A | C / D / A | C / D / A |
| Simulateur | Quality Gate | OK | **PASSED** | **PASSED** |
| | Lignes de code | 21 286 | 20 725 | 20 725 |
| | Bugs | 0 | 0 | 0 |
| | Vulnérabilités | 9 | 2 | 2 |
| | Code smells | 2 | 0 | 0 |
| | Couverture | 43,3 % | **0,0 %** (voir limites) | 0,0 % |
| | Notes fiabilité / sécurité / maintenabilité | A / D / A | A / C / A | A / C / A |

Preuves : `evidence/sonar/final_20261208_*` (avant) et `evidence/sonar/after_20261208_*` (après).

## Corrections faites

| Règle | Fichier | Correction |
|---|---|---|
| python:S2068 (mot de passe en clair) | `AppDrone/scripts/verify_persistence.py:28` | Lu dans `DEMO_PASSWORD` |
| docker:S6470 (copie récursive) | `AppDrone/backend/Dockerfile:6` | Vrai défaut : l'image contenait le venv de développement (211 Mo), `.coverage` et `.ruff_cache`. Le `.dockerignore` les exclut ; l'image passe de 697 à 410 Mo, prod et test sont reconstruites. L'alerte « à vérifier » reste ouverte (§ revue) |
| typescript:S9011 ×10 (bouton sans `type`) | AiPhotoViewer, DetailPage ×2, AuthPage, BusinessPanels ×2, EntityForm, ProfilePage ×2, TicketWizard | `type="submit"` explicite. Ce sont tous des boutons d'envoi de formulaire ; comportement inchangé |
| typescript:S3923 (deux branches identiques) | `Dashboard.tsx:252` | Lien simplifié vers `/app/inspections` |

Après ces corrections : `tsc` sans erreur, vitest 33/33, backend 130 + 1 ignoré. Les tests Playwright sont relancés en recette (voir FINAL_VALIDATION_MATRIX).

## Revue individuelle des alertes restantes

| Alerte | Décision | Justification |
|---|---|---|
| docker:S6470 `backend/Dockerfile:6` | Sûr après correction | Contexte vérifié (`ls /app` dans l'image) : ni `.env`, ni données, ni tests, ni venv, ni caches |
| docker:S6471 `frontend/Dockerfile:8` (nginx root) | Risque accepté | Fichiers statiques seulement, `127.0.0.1:8080`. Passer à `nginx-unprivileged` change le port interne ; reporté pour ne pas risquer la démonstration |
| python:S5332 `appdrone_executor.py:2567` (HTTP) | Risque accepté | Canal local `host.docker.internal:8765`, requêtes signées (HMAC, horodatage et nonce) |
| python:S2612 `reference_tool.py:52` (chmod 644) | Sûr | Annotations de simulation non secrètes, lues par l'API sous un autre utilisateur ; écriture atomique |
| Security hotspots | 0 dans les deux projets | — |

## Bugs restants dans AppDrone (31, tous TypeScript, aucun dans le backend)

- `typescript:S9383` (29) : promesse non attendue ni terminée par `.catch` (gestionnaires `onClick={() => load()}`). Les erreurs sont gérées dans les fonctions appelées (états `error`) : ce n'est pas une panne observée. Une correction en masse (29 endroits) serait un refactor hors du périmètre « sans refactor massif ».
- `typescript:S7727` `RecordsPage.tsx:470` : `items.map(card)`. `card` n'utilise que son premier argument, donc sans effet.
- `typescript:S3923` `InspectionsPage.tsx:2104` : ternaire imbriqué de l'état vide de la galerie, non modifié faute de temps pour une vérification visuelle sûre.

## Limites, dites honnêtement

- **Couverture du simulateur : 0,0 %** dans cette analyse. `pytest-cov` n'est pas installé dans `uas_sim` et l'image n'a pas été modifiée. Il n'existe plus de `coverage.xml` récent : SonarQube n'a reçu aucun rapport. Les tests existent bien (551 réussis dans `uas_sim`), mais leur couverture n'est pas mesurée ici. Le 43,3 % du 4 déc. venait d'un rapport aujourd'hui absent.
- Couverture backend et frontend régénérées aujourd'hui : `pytest-cov==7.1.0`, déclaré dans `requirements-dev.txt` mais absent du venv, a été installé dans le venv du backend (gratuit, local).
- Les notes de sécurité D (AppDrone) et C (simulateur) viennent des alertes « à vérifier » ci-dessus. Le jeton ne peut pas les marquer comme revues : un compte administrateur SonarQube peut le faire en reprenant les justifications de ce tableau.
