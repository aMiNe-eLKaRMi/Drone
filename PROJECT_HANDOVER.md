# PROJECT HANDOVER — reprise par un nouvel assistant IA

> **Mise à jour du 1er déc. 2026** : l'état à jour (correction du modèle 3D, déploiement local, profil capteurs, scénarios d'échec, problèmes ISS-34 à ISS-51 et décisions en attente) est dans `PROJECT_FINALIZATION/17_FINAL_ACCEPTANCE_REPORT.md` et `PROJECT_FINALIZATION/CURRENT_PROGRESS.md`. Le texte ci-dessous est conservé tel quel, comme historique.


> Document autonome, état au **29 novembre 2026, 23:00 UTC**. Le rapport détaillé est dans `/home/amine/Project/PROJECT_MASTER_REPORT.md`.
> L'utilisateur écrit en **français** ; réponds en français.

## 1. Contexte en une page

Deux dépôts, sous WSL2 (FedoraLinux-44), Windows et Docker Desktop. Machine : RTX 4060 Laptop, 16 Go RAM.

| Dépôt | Chemin | Contenu |
|---|---|---|
| **AppDrone (Résidia V2)** | `/home/amine/Project/AppDrone` | branche `test`, remote `github.com/ayaabbay/AppDrone`. Gestion immobilière : FastAPI + PostgreSQL 17 + React 19 / Vite / three.js, servie par Nginx sur `127.0.0.1:8080` (API `:8000`). Rôles administrateur, client, technicien. |
| **Autonomous-Drone-Inspection** | `/home/amine/Project/Autonomous-Drone-Inspection` | branche `main`, 1 commit, **la plupart des travaux non commités**. Simulation dans le conteneur Docker `uas_sim` : ROS 2 Humble, PX4 SITL v1.15.2, Gazebo Harmonic 8.15, MAVROS 2.16, YOLO11s (Ultralytics 8.4.183, CUDA). |
| **DataSum** | `/home/amine/Project/DataSum` | 1 628 photos, une par point de la campagne complète. |

Le terrain d'essai est la **Résidence Saada** (`SAADA-PREVIEW-42`) : 16 bâtiments, 64 façades, 56 étages, 224 appartements, des repères d'appartement et un héliport « H » en (54, −44).

Le pont entre les deux dépôts est **`scripts/appdrone_executor.py`**, un service systemd utilisateur `appdrone-executor` sur le port 8765. L'API AppDrone l'appelle avec une signature HMAC (secret `AppDrone/data/simulator_executor.secret`). L'exécuteur lance `scripts/run_full_inspection.sh`, qui pilote `uas_sim` par `docker exec`. Les runs sont écrits dans `Autonomous-Drone-Inspection/rosbags/full_inspection_*`, et les missions dans `rosbags/app_missions/<uuid>/` avec la base `executor.sqlite3`. AppDrone importe les runs en lecture seule.

## 2. Objectifs

L'administrateur choisit une résidence, un bâtiment ou un appartement depuis le navigateur. La chaîne produit ensuite :
1. un plan de vol sûr et scellé ;
2. un vol autonome simulé ;
3. des photos prouvées (pose et empreintes) ;
4. des détections YOLO candidates ;
5. un import dans AppDrone ;
6. une revue humaine, un rapport et des interventions.

L'origine est `AppDrone/projet_description.pdf` : inspection du patrimoine en terre crue par drone, compétition de 2025.

## 3. Règles métier et décisions à respecter

- **Photo valide = preuve.** Elle exige une image et un sidecar avec SHA-256, une pose d'exposition à 0,3 m au plus du point prévu, un JPEG décodable et la bonne clé de couverture. La couverture se compte en **clés distinctes**, jamais en nombre de photos. Une détection YOLO ne valide rien.
- **Clé de couverture** : `[bâtiment, façade, étage, round(sample, 8)]`. Les plans bâtiment et résidence ne doivent **pas** changer : le test `test_building_and_residence_plans_are_unchanged` fige B03 à 84 vues (empreinte `09dede42fc76e823`) et la résidence à 1 628 vues.
- **Appartement = « secteur présumé ».** La source ne fournit ni cloisons, ni surfaces, ni lien fenêtre → logement, et les façades y sont des `common_zones`.
  - Le secteur sert à cadrer et à mesurer la couverture.
  - Il ne sert **jamais** à attribuer une anomalie à un logement ou à son client (`anomaly.apartments = []`, attribution `presumed_sector`).
  - Le rez-de-chaussée n'est jamais complet : le géorepérage garde la caméra à environ 2,95 m.
- **Une inspection d'appartement n'est complète que si** toutes les vues prévues ont une photo dans le secteur **et** si le secteur est à 99 % ou plus dans le champ, en largeur et en hauteur. Sinon elle passe en `in_progress` avec la cause écrite.
- **Revisite YOLO** : seulement si le candidat est sur un mur (0,6 m au plus) et, pour une mission appartement, dans le secteur choisi. Sinon, `UNRESOLVED / OUT_OF_SCOPE` sans vol.
- **Retour au H** :
  - batterie au seuil de `max(15 %, réserve de retour)` ;
  - budget de sortie atteint ;
  - réserve mémoire : `MemAvailable < 3 500 Mo` (ou `MemAvailable + swap < 2 500 Mo`) ;
  - tous les points terminés.

  Le retour n'est confirmé qu'avec un atterrissage au H à 0,5 m au plus **et** un désarmement confirmé.
- **États de l'exécuteur :**
  - une sortie terminée sur le H passe en `queued` (sortie suivante automatique, nouvelle session SITL, batterie à 100 %), ou en `finished` si le checkpoint est complet ;
  - un repli de sécurité posé **sur le H** et désarmé est traité de la même façon, s'il y a eu progression ;
  - un atterrissage **hors H** donne `recovery_required` : l'administrateur doit confirmer explicitement dans l'interface (« Reprendre dans une nouvelle session SITL au H »).
- **Vidéo** : `analysis/flight_video.mp4` + `analysis/video_status.json` (`recording` / `finalizing` / `available` / `failed` + cause). Elle n'est jamais annoncée sans un fichier vérifié par ffprobe. Elle est réservée à l'administrateur.
- **Nomenclature** : Bâtiment A…P (B01→A…), appartements A1… (numéro = étage × 4 + index). La référence technique stable (`SAADA-PREVIEW-42-B03-E01-A01`) ne change jamais ; le code court sert uniquement à l'affichage.

## 4. Contraintes impératives de l'utilisateur (à respecter sans exception)

1. Ne supprimer, ne réinitialiser ni ne formater aucune donnée : runs, photos, sidecars, checkpoints, volumes Docker, bases. Ne jamais lancer `docker compose down -v`.
2. Ne pas toucher au checkpoint de la campagne terminée `rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json` (sha256 `a8eb8d6d80248558…`) et ne pas relancer cette campagne. **DataSum ne doit pas être modifié.**
3. Utiliser des missions de test séparées ; ne pas modifier l'historique des missions sans en vérifier les conséquences.
4. N'assouplir aucune règle de sécurité de vol pour obtenir un résultat ; une protection n'est pas une correction.
5. Une réponse HTTP 200 ne prouve jamais qu'un vol a réussi : vérifier le statut terminal, la distance au H et le désarmement.
6. Écritures de test : uniquement dans la **pile isolée** `residia-e2e` (ports 8081/8001, avec Mailpit). N'envoyer aucun e-mail à un vrai client.
7. Espacer les suites de tests (limite de connexions). Ne vider `login_attempts` que dans la base **isolée**.
8. Préserver les modifications locales non commitées. Ne pas commiter ni pousser sans l'accord de l'utilisateur. Ne pas transmettre son e-mail à un service externe.
9. Ne jamais lancer de tests navigateur lourds ni de calcul de plan **pendant un vol** : cela a provoqué un atterrissage hors H le 27 novembre.
10. Ne rien déclarer « validé » ou « 100 % fonctionnel » sans preuve réelle.

## 5. Approches déjà testées et erreurs à ne pas reproduire

- **Rendu Gazebo logiciel (llvmpipe)** : il supprime la fuite (0 Mo/min contre 346 Mo/min en GPU), mais la barrière `[GAZEBO_GPU_RENDERER]` refuse le vol. Elle n'a pas été assouplie : c'est une décision en attente de l'utilisateur.
- **Le contrôle « repère = centroïde de sa cellule » est circulaire** : une grille régulière le passe toujours. Il ne prouve pas les limites d'un logement.
- **Les surfaces doivent suivre la translation de repère du run** (`preflight_city_coverage.translate_apartment_surfaces`). Sans elle, aucune pose réelle ne tombe sur un mur.
- **Ne pas lire `battery_end` après l'atterrissage** : PX4 remet la batterie à 100 % une fois désarmé au sol.
- **Comptes de photos ≠ points couverts** (des doublons existent).
- **44 preuves avaient été rejetées à tort** (double rotation optique). Le vérificateur est corrigé et les rejets sont historisés, jamais retirés.
- **Après un redémarrage de Windows**, les montages Docker sont vides et AppDrone affiche « exécuteur hors ligne ». Lancer `AppDrone/scripts/ensure_docker_mounts.sh`, ou recréer `api` et `simulator-files`.
- **Le profil compose `container-executor` doit rester désactivé** : avec le service systemd, cela ferait deux exécuteurs sur le même état.
- **Le script `scripts/run_6condition_sweep.py` produit des métriques codées en dur.** Ne jamais les présenter comme des résultats.

## 6. Résultats validés (avec preuves)

- **Campagne résidence `c880868e`** : 1 628/1 628 vues prouvées le 28 nov. (`docs/validation/AUDIT_GLOBAL_20261128.md`).
- **29 nov., vols navigateur à SPEED=1** :

  | Mission | Résultat | Atterrissage H |
  |---|---|---|
  | C2+C6, deux vols | — | 0,085 m puis 0,005 m |
  | C5 | 4/4 | 0,045 m |
  | C6 | 4/4 | 0,055 m |
  | C1 | 3/3, incomplet comme attendu | 0,066 m |
  | B10, reprise après récupération | 112/112 | 0,033 m |
  | B12 | 2 sorties automatiques (54 + 58), dont un retour sur la réserve mémoire | 0,025 / 0,030 m |

  Vidéos `available`. Preuves dans `AppDrone/docs/validation/dernieres_simulations_20261129/`.
- **Tests du 29 nov. au soir** :
  - backend 66/66 ;
  - navigation 311 (+2 ignorés) ; analysis 39/39 ; simulation 32/33 (échec dû à un run supprimé) ;
  - exécuteur 27/27 ; paquet ROS 50 réussis et 19 échecs préexistants ;
  - suites navigateur toutes vertes après correction de 3 tests dépendants de la pagination.

## 7. Problèmes ouverts

1. **Code du simulateur non versionné** (critique) : 62 fichiers modifiés et 41 non suivis, dont `appdrone_executor.py` et `apartment_surfaces.py`.
2. **Fuite mémoire Gazebo** d'environ 330 Mo/min (chemin GPU D3D12). Elle est contenue par la garde RAM, pas corrigée.
3. **Gel PX4 précédé de blocages E/S** (run `20261129_151623`) : origine non identifiée. Le monitoring par processus (`monitor_resources.py`) est en place pour la prochaine occurrence.
4. **YOLO non évalué.** Positions des détections souvent hors façade ; jeux de données vides ; données d'entraînement (`unified_defects.yaml`) absentes.
5. **Attribution logement impossible** sans données de partition dans la source Résidia.
6. **`audit_logs` : 1 007 373 lignes**, à archiver ou purger après sauvegarde.
7. **Configuration de développement en service** (`ENVIRONMENT=development`, `DEMO_SEED=true`, SMTP absent). Non prêt pour la production.
8. **Exécuteur exposé sur `0.0.0.0:8765`**, protégé par HMAC et nonces.
9. **Navigation par vérité terrain Gazebo** (`ground_truth_navigation: true`). RTAB-Map n'est pas utilisé, contrairement au PDF.
10. **Documentation contradictoire.** `AppDrone/docs/fonctionnalites_application.md` § 23 dit encore « pas de drone ».
11. **Suppression du 29 nov. à 13:55** : 95 des 97 runs de la campagne ont été effacés. Les photos survivent dans DataSum et AppDrone. Les runs de l'utilisateur du 29 nov. sont préservés par liens physiques dans `rosbags/preserved_user_runs_20261129/`.
12. **Mission B10 `42701050`** : son statut historique est `failed` alors que sa couverture est de 112/112 au H. Non réécrit.

## 8. Phase actuelle et prochaine tâche

**Phase actuelle** : audit terminé, aucun développement en cours. La production AppDrone (`residia-db/api/web`), `uas_sim` et l'exécuteur tournent. La pile isolée est arrêtée. Aucun vol en cours.

**Prochaine tâche proposée** (à faire valider par l'utilisateur avant d'agir) : **versionner le code du simulateur** (commit, éventuellement sur une branche, puis push), puis AppDrone. Ensuite :
- trancher la question du rendu Gazebo ;
- purger `audit_logs` après sauvegarde ;
- évaluer YOLO sur la vérité terrain Blender (150 anomalies simulées, présentes dans `residence_saada.metadata.json` → `anomaly_sources`).

## 9. Aide-mémoire des commandes

```bash
# État
docker ps --format '{{.Names}} {{.Status}}' | grep -E 'residia|uas_sim'
systemctl --user status appdrone-executor
python3 - <<'E'   # missions de l'exécuteur (lecture seule)
import sqlite3;c=sqlite3.connect('file:/home/amine/Project/Autonomous-Drone-Inspection/rosbags/app_missions/executor.sqlite3?mode=ro',uri=True)
print(c.execute("select id,state,datetime(created,'unixepoch') from missions order by created desc limit 5").fetchall())
E
# Vol en cours ?
docker exec uas_sim bash -lc 'pgrep -fa "px4|gz sim" | grep -v pgrep'
# Tests backend : copier backend/{app,tests,alembic} dans un conteneur jetable de l'image residia-api,
# installer pytest==9.2.0 httpx==0.28.1, puis : python -m pytest -q tests
# Tests simulateur (dossier par dossier) :
docker exec uas_sim bash -lc 'source /opt/ros/humble/setup.bash; source /home/uas/ros2_ws/install/setup.bash; cd /home/uas/inspection && python3 -m pytest -q -p no:cacheprovider tests/navigation'
# Redéploiement AppDrone après une modification
cd /home/amine/Project/AppDrone && docker compose build api web && docker compose up -d --no-deps api web
# Redémarrer l'exécuteur : uniquement si aucune mission queued/running/stop_requested
systemctl --user restart appdrone-executor
```

Comptes de démonstration (base de développement uniquement) : `admin@residia.demo`, `yasmine@` et `mehdi@residia.demo` (clients), `amine@residia.demo` (technicien). Mot de passe dans `.env` (`DEMO_PASSWORD`).
