# Audit global — 28 novembre 2026

Projets : `/home/amine/Project/AppDrone` (React/TypeScript, FastAPI, PostgreSQL) et `/home/amine/Project/Autonomous-Drone-Inspection` (Gazebo, PX4 SITL, ROS 2 Humble, MAVROS).

Légende : **Validé** (preuve obtenue sur le code actuel) · **Corrigé et retesté** (défaut trouvé, corrigé, scénario rejoué) · **Encore en échec** · **Non testé** · **Hors périmètre**.

## 1. État global et périmètre réellement vérifié

- **Campagne `c880868e-7eb0-4d77-8a2b-c7fb931100ed` : 1 628 / 1 628 points distincts ont une photo valide** selon le vérificateur actuel (`capture_evidence.verify_run`). Le checkpoint n’a pas été modifié (empreinte `a8eb8d6d80248558…` identique avant et après l’audit) et la campagne n’a pas été relancée.
  - J’avais annoncé à tort « 1 584 / 1 628 » : 44 photos figuraient dans `rejected_evidence`. Cette liste cumule les verdicts d’anciennes vérifications sans jamais les réévaluer. Le vérificateur actuel les accepte toutes (erreur de pose ≤ 0,204 m, tolérance 0,3 m inchangée) ; l’ancien rejet venait d’un calcul de position caméra corrigé depuis.
- AppDrone testé **dans le navigateur** avec des comptes administrateur, clients (Yasmine, Mehdi, Salma, Omar) et technicien (Amine). Les écritures de test ont été faites sur la pile isolée `residia-e2e` (base séparée, ports 8081/8001). Les emails partent vers une capture locale Mailpit ; aucun message réel n’a été envoyé.
- 2 vols de vérification simulés à SPEED=1 depuis le navigateur, chacun avec une mission et un checkpoint de test séparés (voir §6).
- **Le projet n’est pas entièrement terminé** : il reste des limites sans correction complète (§8).

## 2. Architecture et versions exécutées

| Élément | État vérifié |
|---|---|
| Branches | AppDrone `test` (HEAD `ba671b9`, modifications locales conservées) ; simulateur `main` (HEAD `56d7f5e`, modifications locales conservées) |
| Code chargé = code audité | API : SHA-256 identiques entre `backend/app/*.py` et `/app/app/*.py` du conteneur. Web : le bundle servi contient les dernières corrections. Exécuteur : redémarré après chaque modification de `appdrone_executor.py`. |
| Services | `residia-web-1` (8080), `residia-api-1` (8000), `residia-db-1`, `uas_source_files`, `uas_sim` (recréé à chaque sortie), service utilisateur `appdrone-executor` (port 8765, `KillMode=process`) |
| Montages Docker | Corrects après le redémarrage de 12:17 (secret exécuteur, rosbags, scripts). Après le redémarrage précédent, ils étaient vides ; un service de vérification au démarrage a été ajouté (§5). |
| GPU | Gazebo : `GL_RENDERER = D3D12 (NVIDIA GeForce RTX 4060 Laptop GPU)` ; YOLO : `cuda:0` (run `full_inspection_20261128_131336_48640`) |
| Python | Hôte 3.14 ; conteneur simulateur 3.10.12 ; API 3.12 |
| Gazebo / PX4 | gz-sim 8 (Harmonic), gz-transport 13.6 ; PX4 avec correctif : attente de l’horloge 120 s au lieu de 10 s |

## 3. Tableau par fonctionnalité

| Fonctionnalité | Scénario | Résultat | Preuve | Limite |
|---|---|---|---|---|
| Connexion / déconnexion | formulaire, 5 comptes ; ancien jeton refusé après déconnexion (401) | Validé | `session-security.spec.ts`, `application.spec.ts` | — |
| Expiration de session | session expirée en base isolée → retour à la connexion et message « Votre session a expiré » | Validé | `session-security.spec.ts` | expiration réelle de `session_hours` non attendue |
| Limitation des essais | 11 échecs → « Trop de tentatives. Réessayez dans 15 minutes. » | Validé | `session-security.spec.ts` | les suites doivent être espacées (10 connexions/15 min/compte) |
| Utilisateurs | création, modification, désactivation (connexion refusée par le serveur), réactivation | Validé | `accounts-apartments.spec.ts` | — |
| Email d’activation | invitation → message capturé localement (statut `sent`) | Validé | Mailpit local, `email_deliveries` | pas d’envoi réel testé (SMTP de production vide) |
| Isolation des clients | accès direct aux fiches, PDF de rapports et photos Saada d’autres clients | Validé (aucune fuite) | `access_matrix.py`, photo Saada client 403 / admin 200 | — |
| Plusieurs appartements | 2 appartements dans 2 bâtiments ; le client voit exactement ces 2 ; dissociation effective | Validé | `accounts-apartments.spec.ts` | — |
| Résidences / bâtiments / zones / appartements | 18 pages admin sans erreur ; CRUD résidence ; formulaire vide refusé ; double clic = 1 enregistrement | Validé | `application.spec.ts`, `forms-notifications.spec.ts` | — |
| Modèle 3D | chargement, rotation, zoom (images différentes), vue initiale | Validé | `ui-states.spec.ts`, `3d-vue-initiale.png` | marqueur du drone petit au zoom initial |
| Télémétrie dans la vue 3D | position réelle, dernière position connue (120 s), en attente de télémétrie | Validé | `ui-states.spec.ts` (réponse API simulée côté navigateur) ; vols réels (§6) | — |
| Planification résidence / bâtiment / appartement | calcul du plan ; avis « Appartement à confirmer » et portée réelle (étage entier) | Validé | `saada-ui-flows.spec.ts`, `saada-targeted-mission.spec.ts` | — |
| Lancement et vols concurrents | double clic = 1 requête ; 2ᵉ mission mise en file, jamais en vol simultané | Validé | campagne précédente et vols de test | la 2ᵉ mission est mise en file, pas refusée |
| Arrêt coopératif | bouton + confirmation → retour, atterrissage sur H, aucune sortie suivante | Validé | mission `3fea4d0f…` | — |
| Récupération (hors H, échec de démarrage, avant armement) | actions visibles et vérifications serveur | Validé (campagne du 27–28 nov.) | `saada-campaign-sorties.spec.ts` | non rejoué pendant cet audit |
| Galerie | 60 vignettes, chargement à la demande (4 photos au premier affichage), « Afficher plus », ouverture d’une photo | Validé | `gallery.spec.ts` | — |
| Historique / statuts | libellés « Arrêtée par l’opérateur », « Annulée avant décollage » | Corrigé et retesté | capture de l’historique | — |
| Anomalies | candidats YOLO, photo, mission/run, inspection source, « Appartement à confirmer » | Validé | `anomalies-probe.spec.ts` | aucune attribution à un logement n’est démontrée (pas de limites de logement) |
| Rapports, rendez-vous, interventions, notifications, journal | parcours `application` et `business-v2`, notifications 29 → 0 | Validé | specs correspondants | les rapports ne sont pas envoyés par email (aucune fonction d’envoi) |
| Petit écran | 375 px : aucun débordement horizontal sur 5 pages, menu mobile | Validé | `ui-states.spec.ts` | — |
| Clavier | connexion et navigation au clavier | Validé | `ui-states.spec.ts` | contraste et lecteur d’écran non testés |
| Service indisponible | API des rapports coupée côté navigateur → page affichée, pas d’écran blanc | Validé | `ui-states.spec.ts` | message d’erreur explicite non vérifié |
| Exécuteur hors ligne | message « hors ligne » et calcul du plan désactivé | Validé | `executor-offline.spec.ts` | — |
| YOLO | n’empêche ni la capture ni la validation (1 détection brute dans la mission de test) | Validé | run `131336` | qualité des prédictions hors périmètre |

## 4. Problèmes trouvés pendant cet audit

| Gravité | Problème | Cause | Correction | Nouveau résultat |
|---|---|---|---|---|
| Élevée | Rapport « 1 584 / 1 628 » erroné | `rejected_evidence` accumule les verdicts sans réévaluation | revalidation : verdict courant + historique séparé (`saada_sorties.py`) ; DataSum réadmet les photos acceptées par le vérificateur actuel | 1 628 / 1 628 (vérifié sur une copie du checkpoint) |
| Élevée | Contenu privé écrit dans les journaux d’erreur | `logger.exception` ajoute le message de l’exception | journalisation du type et des cadres de pile uniquement (`main.py`) | test de confidentialité réussi |
| Moyenne | Erreurs de l’exécuteur absentes des journaux quand les migrations tournent dans le même processus | `fileConfig` d’Alembic désactive les loggers existants | `disable_existing_loggers=False` (`alembic/env.py`) | test réussi |
| Moyenne | Provenance de la reprise hors H absente de la réponse API | clé `resume` filtrée par `_compact_executor` | clé conservée | test réussi |
| Moyenne | Facade absente pour une revisite si le plan archivé est incomplet | référence prise uniquement dans le plan | reprise de la façade et de l’étage de la capture initiale du même point (appartement toujours `to_confirm`) | test réussi |
| Moyenne | Mission arrêtée après une sortie marquée « avant la première sortie » | `launch_queued` ne regardait pas les runs existants | `operator_stop_after_sortie` + libellé « Arrêtée par l’opérateur » | historique correct |
| Moyenne | Import Saada impossible avec Python 3.10 | `hashlib.file_digest` (Python ≥ 3.11) | lecture par blocs (`import_saada.py`) | 2 tests réussis |
| Moyenne | Montages vides après redémarrage | Docker Desktop démarre les conteneurs avant WSL | `scripts/ensure_docker_mounts.sh` + service `appdrone-docker-mounts` | chemin nominal vérifié ; chemin de recréation non observé depuis |
| Faible | 4 tests simulateur périmés | simulacres incomplets après des évolutions du code (`diagnostic_no_arm`, `_app_stop_file`, persistance des photos, échantillonnage mémoire) | simulacres complétés, aucune assertion retirée (une ajoutée) | réussis |
| Connu, non résolu | Croissance mémoire Gazebo | fuite dans le rendu de la caméra RGB-D (gz-sim 8 / Ogre2 sur D3D12 WSL) | retour anticipé à 2,5 Go de réserve ; nouvelle session par sortie | voir §8 |

Mesures de la cause mémoire (au sol, sans PX4 ni vol, `gz_memory_experiment.log`) :

| Étape | Croissance |
|---|---|
| Monde seul | 0 MB/min |
| Drone et caméra, sans abonné | 0 MB/min |
| Abonnés couleur et profondeur (lents ou rapides) | ≈ 345 MB/min |
| Couleur seule | 344 MB/min |
| Profondeur seule | 166 MB/min |
| File d’envoi réduite (`GZ_TRANSPORT_SNDHWM=10`) | 344 MB/min (aucun effet) |

**Conclusion** : la croissance vient du rendu actif de la caméra, pas d’un arriéré de messages ni de la capture du nuage de points.

## 5. Tests réussis, échoués et non exécutés

**Tests unitaires et API**
- Simulateur : navigation 298 réussis, 2 ignorés ; analyse 31/31 ; simulation 31/31. Les 6 échecs anciens sont corrigés.
- Backend : 53/53 lorsque le fichier réel de métadonnées Saada est fourni au conteneur de test. Les 5 échecs anciens étaient 4 défauts réels et 1 dépendance d’environnement.

**Navigateur (Playwright)**
- Pile isolée : `application` 4/4, `business-v2` 3/3, `accounts-apartments` 2/2, `forms-notifications` 2/2, `session-security` 3/3, sondes de rôles 2/2.
- Application réelle : `ui-states` 7/7, `gallery` 1/1, `anomalies-probe` 1/1, `executor-offline` 1/1, plans par appartement 1/1, missions ciblées 2/2.
- Échecs observés puis expliqués : limitation des connexions lors d’exécutions groupées (protection attendue ; espacer les suites) ; ajustements de délais et de sélecteurs dans mes nouveaux tests.

**Non exécutés**
- campagne complète relancée (interdit) ;
- expiration réelle de session après `session_hours` ;
- redémarrage avec montages vides observé après l’ajout du service ;
- envoi SMTP réel ;
- accessibilité au lecteur d’écran ;
- coupure réseau réelle pendant un vol (non provoquée par sécurité).

## 6. Essais navigateur et vols

| Essai | Mission | Run | Photos | Retour / atterrissage | Désarmement | Export / AppDrone |
|---|---|---|---|---|---|---|
| Mission ciblée B08-E02-A03 | `8b800c0f-b027-4e1b-8d51-96c1d58918d0` | `full_inspection_20261128_131336_48640` | 28/28 | tous les points photographiés ; **H à 0,017 m** | oui | `csv_only` ; 1 inspection importée, 28 photos ; photo ouverte dans la galerie |
| Arrêt en vol B14-E01-A02 | `3fea4d0f-5399-45b1-b83d-11a5e60a1ae6` | `full_inspection_20261128_132915_53732` | 2 | stop reçu (`OPERATOR_STOP`) ; **H à 0,058 m** ; aucune sortie suivante | oui | `csv_only` ; photo visible |

- **Approche au-dessus du H (correction précédente)** : confirmée en vol réel. Le drone était 0,163 m sous la hauteur d’approche (hors de l’ancienne tolérance de 0,15 m) et la descente a commencé en 4,1 s.
- **Cibles et compteurs** : les 28 points appartiennent tous à l’étage B08-E02 (portée annoncée) ; checkpoint de test = photos du run = 28 ; import rattaché au bon run.

## 7. Fichiers modifiés pendant cet audit

**AppDrone**
- `backend/app/main.py`, `backend/app/simulator.py`, `backend/alembic/env.py`
- `frontend/src/pages/InspectionsPage.tsx`
- `scripts/ensure_docker_mounts.sh`
- nouveaux tests `frontend/e2e/` : `saada-targeted-mission`, `ui-states`, `gallery`, `session-security`

**Simulateur**
- `scripts/appdrone_executor.py`, `scripts/navigation/saada_sorties.py`, `scripts/simulation/import_saada.py`, `scripts/analysis/build_datasum.py`
- tests `tests/navigation/test_launch_parameters.py`, `test_exterior_mission.py`, `tests/analysis/test_monitor_resources.py`

**Système**
- `~/.config/systemd/user/appdrone-docker-mounts.service` (nouveau, activé)

## 8. Problèmes restants et prochaines actions

1. **Fuite mémoire du rendu caméra Gazebo** (≈ 345 MB/min en vol). Elle est contenue par le retour anticipé (réserve de 2,5 Go) et une session Gazebo neuve par sortie, mais cela raccourcit les sorties longues. Prochaine action : essayer une version plus récente de gz-sim/gz-rendering ou un autre moteur de rendu, sur une pile de test.
2. **Montages vides au démarrage** : correctif installé, mais son chemin de recréation n’a pas encore été observé lors d’un vrai redémarrage. Prochaine action : vérifier `journalctl --user -u appdrone-docker-mounts` au prochain redémarrage.
3. **Attribution aux appartements** : impossible à démontrer avec les données actuelles (marqueurs sans limites de logement). Elle reste « Appartement à confirmer ».
4. **Rapports par email** : la fonction n’existe pas ; seules les invitations sont envoyées.
5. **Seconde mission lancée pendant un vol** : elle est mise en file, pas refusée. Aucun vol simultané n’a été observé.
6. **Test backend des métadonnées réelles** : il dépend du fichier monté ; il faudrait l’ajouter aux fixtures de test.

## 9. Commandes de démarrage et état final

- AppDrone : `cd /home/amine/Project/AppDrone && docker compose up -d` (l’exécuteur conteneur reste désactivé par le profil `container-executor`).
- Si l’exécuteur apparaît hors ligne après un redémarrage : `bash /home/amine/Project/AppDrone/scripts/ensure_docker_mounts.sh`.
- Exécuteur : `systemctl --user status appdrone-executor` (démarré automatiquement).
- Pile isolée de test : `docker compose -p residia-e2e --env-file <copie de .env avec WEB_PORT=8081, API_PORT=8001, FRONTEND_URL=http://localhost:8081, SMTP_HOST=mailpit> -f docker-compose.yml -f docker-compose.test.yml up -d --no-deps api web`.

État final :
- `residia-web-1`, `residia-api-1`, `residia-db-1`, `uas_source_files` et `uas_sim` actifs ; exécuteur actif ; service de montage activé.
- Aucun vol, PX4, Gazebo ni contrôleur actif. Pile isolée et Mailpit arrêtés.
- Espace libre : WSL 786 Go, C: 107 Go.
- Checkpoint de la campagne inchangé ; `DataSum` : 1 628 photos (179 Mo).
