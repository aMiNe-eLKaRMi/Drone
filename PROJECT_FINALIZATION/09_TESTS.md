# 09 — Tests : état réel

Date : 30 nov. 2026. Chaque chiffre provient d'une exécution réelle. Aucun test n'a été supprimé ni ignoré pour masquer un échec. Les assertions modifiées sont listées avec leur justification en §3.

## 1. Résultats de la passe du 30 nov., ~04:45 UTC (historique ; passe finale de la reprise : §6)

| Suite | Commande | Résultat |
|---|---|---|
| Simulateur `tests/` | `pytest tests` (dans `uas_sim`, ROS sourcé) | **404 réussis**, 1 ignoré (*) |
| Paquet ROS `uas_earthen_inspection` | `pytest src/uas_earthen_inspection/test` | **72/72** |
| Équivalence des copies d'attribution (hôte) | `pytest tests/navigation/test_attribution_copies_agree.py` | **1/1** |
| Backend AppDrone | conteneur jetable `residia-api` + code local | **69/69** |
| Frontend unitaire (Vitest 4.1.12) + `tsc` | `npm test` | **11/11**, tsc OK, `npm audit` 0 |
| Navigateur, pile isolée | `application.spec.ts` + `csp-headers.spec.ts` | **5/5** |
| Navigateur, production (lecture seule) | `csp-headers.spec.ts` | **1/1** |
| **Spec A, vol réel L13/L14** (rendu logiciel) | `saada-chain-codes.spec.ts` | **Réussie 2 fois** (1 sortie, H à 0,023 m puis 0,016 m) |
| **Spec B, détection YOLO réelle → revue → PDF client → intervention** | `saada-yolo-review-chain.spec.ts` | **Réussie** |
| Essai Gazebo long (31 min, au sol) | `gz_memory_experiment2.sh` | **0 Mo/min** |

(*) `test_attribution_copies_agree.py` est ignoré dans le conteneur parce qu'AppDrone n'y est pas monté. Il est exécuté sur l'hôte (ligne 3).

## 2. Tests ajoutés pendant la finalisation

| Test | Objet |
|---|---|
| `test_executor_single_instance.py` (4) | Exécuteur unique, bail, reprise après la mort du processus |
| `test_default_listen_address_is_loopback` | ISS-09 |
| `test_unmeasured_metrics_are_refused.py` (2) | ISS-04 |
| `test_firmware_default_leaves_height_reference…` | ISS-12, sur le vrai `rcS` de PX4 |
| `test_optical_pixel_round_trip_lands_on_the_wall` | ISS-06, repère optique |
| `test_surface_normal_keeps_the_dominant_plane_of_a_two_surface_patch` | ISS-06, normale |
| `test_unit_sector_covered_over_two_sorties_completes_both_inspections` | ISS-26 |
| `test_attribution_copies_agree.py` | ISS-20 |
| `test_ground_floor_fallback_frames_the_most_height` | ISS-19 |
| `test_sensor_profile.py` (3) | ISS-07 |
| `test_openapi_schema_is_not_published_in_production` | ISS-16 |
| `labels.test.ts` (4), `api.test.ts` (3), `naming.test.ts` (4) | ISS-17 |
| `e2e/csp-headers.spec.ts` | ISS-27 |
| `test_surface_normal_uses_a_wider_window_when_the_centre_is_occluded` | ISS-31 |
| `test_explicit_software_request_*` (3) | ISS-30 |
| `test_resource_preflight.py` (6) | ISS-28 |
| `test_client_pdf_shows_the_human_review_of_a_yolo_detection_and_hides_candidates` | ISS-33 |
| `e2e/saada-yolo-review-chain.spec.ts` | ISS-22 (spec B) |

## 3. Assertions modifiées (avec justification)

| Test | Avant | Après | Raison |
|---|---|---|---|
| `test_revisit_pipeline.py` (fixture) | Rotation de caméra FLU | Rotation optique réelle. Valeurs attendues **inchangées**. | La fixture modélisait un repère que le simulateur ne produit pas (ISS-06). |
| `test_inspection_lifecycle.py` | Quaternion FLU | `(-.5,.5,-.5,.5)`, repère optique regardant +x | Même raison |
| `test_apartment_surfaces.py::test_ground_floor_sector_is_never_declared_complete` | « aucune façade du rez-de-chaussée ≥ 0,99 » | Le logement reste incomplet, et la couverture déclarée doit égaler celle des empreintes planifiées. | Le correctif ISS-19 cadre réellement FAC1 dès 0,02 m. L'ancienne prémisse est devenue fausse, la règle de sécurité ne change pas. |
| `saada-chain-codes.spec.ts` | `runs.length == 1` | ≥ 1 run ; mission `finished` ; **chaque** run posé sur le H (< 0,5 m) et désarmé | Une mission en plusieurs sorties est légitime (retour sur réserve). L'exigence est renforcée, pas affaiblie. |
| `test_camera_model.py` | Pas de flux `/depth/image_heartbeat` | Flux fourni, et son absence doit faire échouer | Le flux est devenu obligatoire. Le test vérifie maintenant les deux cas. |
| `test_campaign_progress.py::test_corrupted_jpeg…` | Run réel « le plus récent » | Run de référence épinglé (vol L13/L14 validé), puis le plus récent **ayant un plan non vide** | Mon choix précédent n'était pas déterministe : un vol d'essai sans points (EKF2) a fait échouer le test sans défaut du code. Assertions inchangées. |

## 4. Non exécuté (à faire)

- Scénarios d'échec navigateur **en vol** : exécuteur coupé en cours de mission, perte de SITL. Les tests unitaires et backend de reprise existent ; la version navigateur en vol n'a pas été rejouée.
- Vol du profil capteurs **sur des points d'inspection** (l'essai court n'avait aucun point planifié).

## 5. Reprise du 30 nov. au 1er déc. : tests ajoutés et assertions modifiées

### 5.1 Tests ajoutés

| Test | Objet |
|---|---|
| `e2e/saada-3d-model.spec.ts` (+ `e2e/png.ts`) | ISS-34 : rendu réel du modèle 3D (pixels, 16 étiquettes, textures, interactions, 4 résolutions, page Inspections). **Échoue avec l'ancienne CSP.** |
| `e2e/audit-all-pages.spec.ts` | Audit des 3 rôles × 2 largeurs ; cellules hors écran (ISS-35) |
| `e2e/saada-close-without-flight.spec.ts`, `e2e/saada-sitl-loss-close.spec.ts` | ISS-38 / ISS-47 : récupération via l'interface |
| `e2e/saada-failure-injection.spec.ts` | Doc 15 : panne injectée en vol (drone à plus de 2 m), état affiché exigé |
| Simulateur `test_gazebo_renderer.py` (+5) | ISS-37 (Docker injoignable ≠ mauvais rendu), sondes PX4 et MAVROS sans auto-correspondance (ISS-47) |
| `test_sensor_landing_gate.py` (17) | ISS-29 : règle d'atterrissage capteurs (cas positifs mesurés, tous les cas négatifs), preuve de fin de run, classement d'un refus de prévol (ISS-41), immobilité horizontale/verticale |
| `test_sensor_profile.py` (+1) | ISS-42 : identifiant d'environnement conservé |
| `test_navigation_frames.py` (+1) | ISS-43 : TF issue de l'EKF2 en profil capteurs |
| `test_sitl_loss_recovery.py` (+11) | ISS-38/44/47/49 : clôture sans vol (jamais décollé, contact vérifié, SITL perdue sans progression), arrêt entre sorties, réconciliation conditionnelle |
| `test_executor_renderer.py` (+2) | Profil de navigation de l'exécuteur, désactivé par défaut |
| ROS `test_inspection_lifecycle.py` (+3) | Phase 10 : points de vue alternatifs pour les revisites |
| Backend `test_simulator.py` (+5) | ISS-38, ISS-49 (états affichés), phase 10 (raison de non-revisite), ISS-46 (textes lisibles pour le client) |

### 5.2 Assertions modifiées (justification)

| Test | Changement | Raison |
|---|---|---|
| `e2e/forms-notifications.spec.ts` | La résidence créée est retrouvée **par recherche** au lieu de la page 1 | Tri par nom et 12 éléments par page : avec les données de test accumulées, elle était en page 2. L'assertion « exactement un enregistrement » est inchangée. |
| `e2e/ui-states.spec.ts` | Mission prise dans l'historique de la pile testée si `UI_MISSION_ID` est absent | L'identifiant épinglé n'existait que dans la base de production ; la télémétrie reste simulée par le test. |
| `e2e/saada-building-flight-validation.spec.ts` | **Renforcé** : `finished` et, pour chaque sortie, posé sur le H (< 0,5 m) et désarmé | Il ne vérifiait que l'identifiant de mission |
| `e2e/saada-failure-injection.spec.ts` | **Renforcé** pendant la session : altitude > 2 m avant l'injection ; état terminal ou de récupération exigé | Le 1er essai injectait la panne sur le H, et un passage « vert » reposait sur une mission restée « en cours » |
| `test_sensor_landing_gate.py` | Bornes de hauteur asymétriques et immobilité scindée | Mesures contre la vérité terrain (14 §1–5) ; le cas « au sol » contredit par l'estimateur (+1,4 m) reste refusé |
| `test_sitl_loss_recovery.py` | Clause de clôture restreinte au cas où la confirmation SITL est impossible | Deux tests existants ont détecté que ma 1re version contournait la confirmation explicite |

### 5.3 Tests connus en échec (raison réelle, conservés)

- `e2e/gallery.spec.ts` : la campagne `c880868e` n'a plus de runs sur disque depuis le 29 nov. (ISS-39). Le test n'a été ni modifié ni ignoré.

## 6. Passe finale de la reprise (1er déc., ~02:30)

| Suite | Résultat |
|---|---|
| Simulateur | 444 réussis, 1 ignoré |
| ROS | 75/75 |
| Backend | 73/73 |
| Vitest, tsc, npm audit | 11/11, OK, 0 |
| Navigateur, pile isolée | 36/36 (`evidence/final_browser_suite_8081.txt`) |
| Navigateur, production 8080 | 6/6 |
| Vols | Appartement (stable) **réussi** ; bâtiment multi-sorties **réussi** ; chaîne revue → PDF → intervention **réussie** ; scénarios d'échec : 15 |
