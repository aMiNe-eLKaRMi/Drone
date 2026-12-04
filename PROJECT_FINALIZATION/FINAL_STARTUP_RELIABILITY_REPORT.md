# FINAL_STARTUP_RELIABILITY_REPORT — fiabilité du démarrage du simulateur sans IA embarquée (4 déc. 2026)

Preuves : `evidence/ros_startup/` (un dossier par série, `cycles.jsonl`, `summary.json`, un journal par cycle). Les runs cités ici (série de 12 et vol de validation) ont été déplacés le 4 décembre au soir dans `/home/amine/Drone_fichiers_locaux/runs_preuves/`. Les runs des séries plus anciennes ont été supprimés à la demande de l'utilisateur ; leurs résumés restent dans `evidence/ros_startup/`.

## 1. Méthode

- **Cycle au sol** : `scripts/analysis/startup_cycles.sh`. Le lanceur réel `run_full_inspection.sh` démarre en mode `SAADA_GROUND_DIAGNOSTIC=1` (contrôle de communication complet, **jamais d'armement**). La simulation est ensuite arrêtée, puis on vérifie que l'hôte est propre (plus de PX4 ni de Gazebo).
- **Garde-fous actifs, non modifiés** :
  - l'exécuteur AppDrone est arrêté pendant la série et relancé à la fin, même en cas d'erreur (`trap`) ;
  - seuil d'espace libre sur C: ;
  - contrôle des ressources avant vol (`resource_preflight.py` : 10 500 Mo de mémoire disponible, 15 Go sur C:, 2 000 Mo de GPU).
- **Le code de sortie du script n'est pas le critère.** Le verdict de chaque cycle est vérifié dans les fichiers du run :
  - « COMMUNICATION PREFLIGHT PASSED » dans `navigation.log` ;
  - « Capture validation ready » dans `perception.log` ;
  - `stop_reason = ground_sensor_diagnostic_complete` ;
  - étapes horodatées (`stages.jsonl`) ;
  - hôte propre après le cycle.

## 2. Chronologie et causes

| Série | Image | Résultat | Cause établie |
|---|---|---|---|
| `series_12_capture_only` | `capture_only_20261204` (reconstruite depuis zéro) | 0/3, arrêtée au cycle 4 (C: 58 Go < 60) | Le conteneur est prêt en ≈ 37 s et les images RGB arrivent, mais le lanceur reste bloqué ≈ 530 s sur « attente de la position PX4 » (PX4 : `no gyro selected`, `Preflight Fail: ekf2 missing data`). La reconstruction depuis zéro avait installé **462 paquets système de versions différentes** (dont un Gazebo plus récent), alors que le volume partagé `px4_build` est compilé contre `latest` : les capteurs simulés n'atteignent plus PX4. **Le retrait de YOLO n'est pas en cause.** Image supprimée ; listes de paquets conservées (`pk_latest.txt`, `pk_new.txt`). |
| `series_12_no_onboard_ai` | `no_onboard_ai_20261204` | 2 refus de démarrage (2 s), série arrêtée | **Refus du contrôle de ressources** : 10 064 Mo de mémoire disponible, pour 10 500 Mo exigés. SonarQube occupait 1,7 Go. Le garde-fou n'a pas été abaissé : SonarQube a été arrêté (`docker stop`, volumes conservés), ce qui ramène la mémoire disponible à 11 680 Mo. |
| `series_12_no_onboard_ai_b` | `no_onboard_ai_20261204` | **11/12 ; 11/11 après correction** | Cycle 1 : `ros2 launch` ne trouve pas `capture_validation_node.py`. Le fichier, réécrit pendant cette session, avait perdu son bit exécutable (644), or l'installation colcon `--symlink-install` l'exige. Correction : `chmod 755`, plus le test `test_installed_programs.py`, qui échoue si le bit est retiré. Ce défaut était masqué dans la première série, qui s'arrêtait avant cette étape. |

L'image `no_onboard_ai_20261204` est dérivée de `latest` : désinstallation de torch, torchvision, triton, ultralytics, des wheels CUDA et de polars, puis aplatissement (7,38 Go contre 18,6 Go). Ses **1 817 paquets système ont exactement les mêmes versions que `latest`** (comparaison triée en `LC_ALL=C`).

## 3. Résultats par cycle (`series_12_no_onboard_ai_b`)

| Cycle | Verdict | Durée totale (s) | Attente du contrôle avant vol (s) | Validation des captures prête | Arrêt | Hôte propre |
|---|---|---|---|---|---|---|
| 1 | non atteint | 786 | — | non (nœud introuvable) | `navigation_launch_not_started` | oui |
| 2 | réussi | 171 | 5,98 | oui | diagnostic au sol terminé | oui |
| 3 | réussi | 156 | 5,16 | oui | idem | oui |
| 4 | réussi | 147 | 5,62 | oui | idem | oui |
| 5 | réussi | 145 | 5,35 | oui | idem | oui |
| 6 | réussi | 144 | 5,34 | oui | idem | oui |
| 7 | réussi | 143 | 5,19 | oui | idem | oui |
| 8 | réussi | 143 | 6,01 | oui | idem | oui |
| 9 | réussi | 147 | 6,88 | oui | idem | oui |
| 10 | réussi | 144 | 5,27 | oui | idem | oui |
| 11 | réussi | 144 | 5,61 | oui | idem | oui |
| 12 | réussi | 150 | 5,20 | oui | idem | oui |

Pour chaque cycle réussi, PX4, MAVROS (`/uas1/state`, `/uas1/local_position/pose`), la caméra RGB et la profondeur ont tous été validés par le contrôle de communication, qui exige l'ensemble des flux. La liste `first_blocked` de `cycles.jsonl` correspond à l'instantané pris au tout début, avant le préchauffage des flux. Le déblocage intervient en 5 à 7 s.

## 4. Comparaison avec l'ancienne image (avec YOLO)

Médianes, en secondes depuis `container_ready` :

| Étape | Ancienne image (`series_12_udp`, 12/12, 4 déc. 04:19) | Nouvelle image (11 cycles) |
|---|---|---|
| Ressources prêtes | 5,5 | 4,3 |
| RGB prête | 37,0 | 36,1 |
| Alignement | 55,2 | 54,3 |
| Détecteur YOLO prêt / validation des captures prête | 72,0 | **69,1** |
| Navigation lancée | 73,8 | 71,1 |
| Export CSV | 108,8 | 108,6 |
| Durée totale du cycle | 146 | 145 |
| Attente du contrôle avant vol | 5,48 | 5,35 |

Ressources (médiane des pics par cycle, `resources_comparison.json`) :

| Mesure | Ancienne | Nouvelle |
|---|---|---|
| Mémoire du conteneur `uas_sim` (pic) | 6 505 Mo | **5 639 Mo** (−866 Mo) |
| Mémoire GPU utilisée (pic) | 133 Mo | **32 Mo** |
| Mémoire disponible sur l'hôte (minimum) | 5 816 Mo | 6 459 Mo |
| Charge sur 1 min (pic) | 7,7 | 11,7 |

**Lecture de la charge** : l'ancienne série a tourné de nuit sur un hôte au repos. La nouvelle a tourné en même temps que des tests, des analyses de code et le banc d'essai Groq. Cet écart n'est donc pas imputable à l'image.

## 5. Code de sortie du lanceur

Le lanceur renvoie 1 à la fin d'un diagnostic au sol, avec l'ancienne comme avec la nouvelle image (run `full_inspection_20261204_021759_72567`, de la veille). Ce 1 vient de `validate_inspection_run.py`, qui juge tout run comme une inspection : `inspection_work_complete=false`, ce qui est attendu puisqu'on n'arme jamais. Aucune erreur n'est signalée : atterri et désarmé, export valide. `run_status.json` indique bien `exit_code: 0`.

Proposition (non appliquée pendant les mesures) : en mode `SAADA_GROUND_DIAGNOSTIC`, ne pas faire dépendre le code de sortie du critère d'inspection.

## 6. Vol réel en simulation (nouvelle image)

Preuves : `evidence/ros_startup/flight_no_onboard_ai/`. Run : `full_inspection_20261204_163527_252393`. Mission de test des cycles (cible SAADA-PREVIEW-42-B12-E03-A01, 3 points), point de reprise dédié (`rosbags/flight_validation_no_onboard_ai_20261204/`). L'état de la mission de test est sauvegardé puis restauré ; l'exécuteur est relancé.

| Tentative | Résultat | Cause |
|---|---|---|
| 1 | refus avant décollage | identifiant de mission neuf : le plan est scellé à la mission d'origine. Refus correct. |
| 2 | refus avant décollage | `Campaign identity mismatch` : le point de reprise de la mission de test est un simple stub de diagnostic, sans identité de campagne. Refus correct. |
| 3 | **vol effectué** | voir ci-dessous |

Tentative 3 :
- contrôle de communication validé, armement, **3 points photographiés sur 3**, retour à H ;
- **atterrissage physique confirmé** (`landed_on_H`), avec une erreur horizontale de 0,050 m et un désarmement vérifié.

**Mais** le statut de mission est `navigation_failed`. À 0,113 m d'altitude, à 5,4 cm du centre visé, la vérification du couloir de descente (`flight_gates.home_corridor_safe`) a déclenché le repli d'urgence `home_descent_corridor_unsafe`. L'atterrissage de sécurité s'est ensuite terminé normalement.

- C'est la première occurrence de ce motif dans tout l'historique des runs (89 vols et diagnostics récents sans ce motif).
- `flight_gates.py` n'a pas été modifié depuis le 30 novembre. La seule modification de `ros_guard.py` aujourd'hui est la suppression d'un `import numpy` en double.
- **Hypothèse, non vérifiée** : l'exemption du support de H dépend du décalage vertical Gazebo→odom mesuré à chaque lancement (0,081 m ici, 0,124 m sur le vol de référence du 1er décembre). À quelques centimètres du contact, la plaque H a pu être prise pour un obstacle.
- **Statut : vol non validé de bout en bout.** Il faut un second vol pour savoir si c'est reproductible. Le travail est en pause à la demande de l'utilisateur.

## 7. Série continue de 50 démarrages

**Non lancée : décision de l'utilisateur nécessaire.** Le script exige 60 Go libres sur C:, qui héberge les disques virtuels de WSL et de Docker, et il n'en reste que 58. Le seuil n'a pas été abaissé. Le cache de construction Docker (34,5 Go, dont 20,8 récupérables) pourrait libérer de la place, mais aucune purge n'est faite sans accord.

Référence avec l'ancienne image : `series_50_gzip`, 41/41 réussis, médiane de 143 s.
