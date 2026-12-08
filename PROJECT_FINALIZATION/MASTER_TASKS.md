# MASTER_TASKS — finalisation (démarrée le 7 déc. 2026)

Statuts : PENDING, IN_PROGRESS, VALIDATED, PARTIAL, BLOCKED.

Base de travail : l'audit A-01 à A-20 du 7 déc. (`/tmp/.../ANALYSE_COMPLETE_20261207.md`, recopié en annexe de `REMAINING_ISSUES.md` à la fin).

Décisions de l'utilisatrice :
- YOLO conservé mais désactivé.
- **Groq retiré du chemin actif** (« retirer grok ») : clé retirée des conteneurs, analyse automatique désactivée, code conservé dormant.
- Fournisseur par défaut : base de référence visuelle (Claude Vision), construite à partir d'une campagne globale.
- SonarQube en dernière étape, facultatif.

| ID | Priorité | Statut | Dépend de | Résultat / preuve | Prochaine action |
|---|---|---|---|---|---|
| T-SONAR-WAIT | — | VALIDATED | — | Attente du jeton arrêtée | — |
| T-VIDEO (vidéos web) | P1 | VALIDATED | — | Cause : la CSP n'avait pas de `media-src` et bloquait l'URL `blob:`. Corrigé dans `frontend/security_headers.conf`. Chromium sur 8081 : chargement, lecture, pause, déplacement à 2:28/4:57, plein écran, image décodée. Le fichier vidéo est sain (H.264 Baseline yuv420p, `moov` en tête). Gestion d'erreur `onError` ajoutée. | Vol neuf f631326b (7 déc. 13:35) : H.264 Constrained Baseline, 208 s, Chromium 8081 : lecture, pause, déplacement à 1:44, plein écran, image de façade décodée, aucune erreur console. Déployé sur 8080 (CSP media-src vérifiée) | Contrôle visuel sur 8080 en fin de campagne |
| A-01 | P1 | VALIDATED | — | 7 comptes de production : nouveaux mots de passe aléatoires dans `~/.config/appdrone/prod_accounts.txt` (mode 600, hors Git). Le mot de passe de démonstration est refusé sur les 7. La pile de test garde son mot de passe de test. | — |
| A-03 | P1 | IN_PROGRESS | — | Seuils inchangés. Attente bornée (180 s) avant la sortie suivante (`saada_sorties.wait_for_resources`). Consigne : SonarQube arrêté pendant les vols. | Valider pendant la campagne |
| A-04 | P1 | IN_PROGRESS | — | `mission_failure_reason` dans l'exécuteur, relayé par le backend (`simulator.py`). Tests : `tests/analysis/test_failure_reason_and_resource_wait.py` (6/6). | Vérifier dans l'interface |
| A-05 | P1 | VALIDATED | — | Cause racine : en ciel ouvert, images de profondeur vides, donc OctoMap non republiée et replan du retour refusé (map_age 141 s, depth 0,1 s). Correction `return_replan_map_usable`, alignée sur la règle déjà appliquée en vol. Tests 7/7, navigation 387 réussis. | Valider en vol |
| A-06 | P1 | VALIDATED | — | Groq retiré du chemin actif : aucune clé dans les deux API, AI_PROVIDER=reference, plafond Groq par défaut porté à 3000 (si réactivé) | — |
| T-SIM-SHORT | P1 | VALIDATED | A-03, A-04, A-05 | f631326b (8081) : 3/3 points, retour en ciel ouvert sans blocage, posé sur H à 1,9 cm, mission « finished » | — |
| T-CAMPAIGN | P1 | VALIDATED | T-SIM-SHORT | cf0c7449 (8080) : 1 628/1 628 points en 17 sorties, mission `finished` le 8 déc. à 04:42, dernière sortie sur le H à 3,8 cm. Voir GLOBAL_REFERENCE_CAMPAIGN_REPORT.md | — |
| T-VISION | P1 | VALIDATED | T-CAMPAIGN | 1 628/1 628 analysées, 0 erreur ; 11 `needs_review` classés par le propriétaire (`human_review`, historique conservé) ; 271 avec défaut / 1 357 sans | — |
| T-REFPROVIDER | P1 | PARTIAL | — | Backend `app/ai/reference.py`, file automatique à l'import (`queue_reference_analysis`, idempotente), migration ff0107 (e2e et prod, sauvegarde `backups/20261207_pre_ff0107`), route photo de référence, interface (panneau de correspondance, libellés). Tests : 10 nouveaux, suite 115/1 inchangée, Vitest 33 | Tests Playwright après la création de la base |
| T-VALIDATION-SIMS | P1 | PENDING | T-VISION, T-REFPROVIDER | | Nouvelles missions : correspondance automatique |
| T-E2E | P1 | PENDING | T-VALIDATION-SIMS | | Parcours métier complet sur 8081 |
| T-WEB-ALL | P2 | VALIDATED | — | Pile 8081 : 42 réussis, 0 échec en un seul passage (14 specs hors vol + `saada-video` avec identifiants), 3 rôles, toutes les pages (`audit-all-pages` desktop/tablette/mobile). Non joués pendant le vol : `executor-offline` (exécuteur arrêté requis), `gallery` (dépend de la mission perdue c880868e, A-16), specs qui lancent un vol | Rejouer `gallery` sur la campagne cf0c7449 terminée |
| A-02 | P2 | PARTIAL | — | Timer systemd utilisateur `appdrone-backup.timer` (03:30, `Persistent`). Script `scripts/appdrone_daily_backup.sh` : pg_dump avec contrôle de la table des matières, pièces jointes archivées seulement si elles ont changé, SHA256SUMS, aucune suppression. Testé 3 fois (`backups/auto/`) | Copie hors WSL : définir `APPDRONE_BACKUP_MIRROR` dans `~/.config/appdrone/backup.env` (emplacement à choisir par l'utilisatrice) |
| A-07 | P2 | PENDING | T-VISION | | Rapport : correspondance ≠ précision scientifique |
| A-08 | P2 | PENDING | — | | `docker save` de l'image du simulateur + archive du volume PX4 (espace à vérifier) |
| A-09 | P3 | PARTIAL | — | AppDrone : node, nginx, python, postgres et alpine figés par digest (Dockerfiles, docker-compose.yml ; `compose config` OK). Prochaine reconstruction : bases tirées à ce digest | Image du simulateur (`ros:humble-ros-base`) : couverte par A-08 (`docker save`) |
| A-10 / A-11 | P3 | PARTIAL | — | `InspectionsPage.tsx` reformaté avec prettier : ligne la plus longue 404 caractères au lieu de 11 575. **ESLint 10** ajouté (`eslint.config.js`, `npm run lint`) avec les règles recommandées JS/TS et hooks React : 341 → **0 erreur** (imports et variables inutilisés retirés, `prefer-const`, blocs vides commentés, `cause` sur l'erreur réseau). 297 avertissements restent visibles : 287 `any` (dette de typage) et 10 `exhaustive-deps`. Vitest 33/33, tsc OK, build OK, 91 tests Playwright listés. Sauvegarde avant modification : scratchpad `lint_before` | Typage des `any`, dépendances des hooks, tests frontend supplémentaires |
| A-12 / A-13 | P3 | PARTIAL | — | Backend (ruff S110/B904/BLE001, 7 déc.) : 0 `try/except/pass`. Les 19 B904 convertissent volontairement une erreur interne en réponse HTTP (FastAPI ne journalise pas la chaîne : aucun gain). Les 3 BLE001 sont voulus : middleware qui journalise avec une référence, vérification de mot de passe qui échoue fermée, photo absente qui devient un échec de tâche | Simulateur (`appdrone_executor.py`, `saada_sorties.py`) : exceptions silencieuses à journaliser **après la campagne** (code réimporté à chaque sortie). A-12 : pas de refactorisation massive |
| A-14 / A-15 | P3 | VALIDATED | — | A-14 : `React.lazy` sur 4 pages lourdes. Bundle principal 1,10 Mo → 399 Ko (123 Ko gzip) ; Three.js en fragment séparé. A-15 : `/catalog` en chargement anticipé (anomalies 718 requêtes SQL → quelques-unes). 0,99 s → 0,44 s, sortie JSON identique (vérifiée champ par champ) | — |
| A-16 | P2 | VALIDATED | — | Indicateur `file_available` sur les pièces jointes. L'interface n'appelle plus les fichiers perdus et affiche « Fichier indisponible (perdu, non recréé) ». Rien n'est recréé. `audit-all-pages` : admin passe de 278 erreurs 404 à 0, 3/3 rôles. Test `test_attachment_availability.py` | — |
| A-17 | P3 | PENDING | — | | Test GPU isolé, rendu logiciel conservé à défaut |
| A-18 | P3 | BLOCKED | — | Changer le mot de passe PostgreSQL exige une maintenance planifiée | À décider |
| A-19 / A-20 | P3 | VALIDATED | — | A-19 : cache de session Playwright dans `login()` (RI-08), sorties des specs dans `test-results/evidence/` (RI-15, 38 chemins), `MPLBACKEND=Agg` dans `tests/conftest.py`, `pytest-cov` ajouté, `sonar_scan.sh` en chemins relatifs. A-20 : sortie `--mock` forcée en `.MOCK.pt`. Non traité : 93 chemins absolus historiques dans des documents/preuves | — |
| T-SONAR | P4 | PENDING | tout | | Dernière étape, si le jeton est disponible |

## Phase finale (MASTER FINAL MISSION, 8 déc. 2026) — état à 15 h

| ID | Statut | Preuve | Prochaine action |
|---|---|---|---|
| F-STALE-ERROR | VALIDATED | Prod : 0 mission `finished` avec erreur sur 30 ; campagne : 4 incidents en historique | — |
| F-EMERGENCY-LABEL | VALIDATED | En vol : `BATTERY_RETURN_LANDED` (B12 s1), abandon ignoré → `MISSION_COMPLETE` (B12 s2) | — |
| F-SORTIE13 | PARTIAL | Cause démontrée ; `live_voxel_escape` + 6 tests ; non déclenché pendant les vols B12 | Plusieurs vols longs pour l'observer en vol |
| F-VAL-APT | VALIDATED | `7ececca4` : 3/3, H à 4,3 cm, 3 `reference_not_found` | — |
| F-VAL-BUILDING | VALIDATED | `cf438240` : 112/112, 2 sorties, 81,3 % de correspondance, 21/21 défauts reconnus | — |
| F-PROVIDER-CASES | VALIDATED | Backend 13 tests de référence + chaîne de 28 étapes + persistance après redémarrage | — |
| F-VIDEO | VALIDATED | FINAL_VIDEO_VALIDATION : Playwright 3/3, 206, ffprobe | — |
| F-WEB | VALIDATED | Audit 8081 et 8080 : 0 problème ; 13 parcours métier + 4 rejoués après le verrouillage | — |
| F-TESTS | VALIDATED | Backend 130 + 1 ; vitest 33 ; simulateur 551 + 1 | — |
| F-GPU | PARTIAL | Rendu logiciel conservé, RAM stable en vol ; fuite GPU WSL inchangée | Retester après une mise à jour de Mesa/WSL |
| F-SECURITY | VALIDATED | FINAL_SECURITY_REPORT ; 2 corrections | — |
| F-BACKUP | PARTIAL | `20261208_final` + restauration testée + copie sur C: | Copie sur un support externe (propriétaire) |
| F-SONAR | PARTIAL | Gates PASSED ; 42 → 31 bugs, 3 → 2 vulnérabilités | `pytest-cov` dans `uas_sim` ; revues à enregistrer par un administrateur Sonar |
| F-DEPLOY | VALIDATED | FINAL_DEPLOYMENT_REPORT ; recette en prod | — |
| F-DOCS | VALIDATED | 14 rapports à jour, dont DEMONSTRATION_GUIDE | — |
| F-PG-PASSWORD (A-18) | BLOCKED | Décision de la propriétaire | Maintenance planifiée |
| F-COMMIT | PENDING | Rien commité | Attendre l'autorisation |
