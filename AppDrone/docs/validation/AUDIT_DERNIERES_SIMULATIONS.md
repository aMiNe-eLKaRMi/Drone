# Audit des dernières simulations — 29 novembre 2026

Projets :
- `AppDrone` (React, FastAPI, PostgreSQL) ;
- `Autonomous-Drone-Inspection` (Gazebo, PX4 SITL, ROS 2, exécuteur).

Toutes les missions ont été lancées depuis le navigateur, à SPEED=1 (`UAS_SIM_SPEED='1'`, fixé par l'exécuteur).

Preuves : `docs/validation/dernieres_simulations_20261129/`.

Légende des statuts :
- **VALIDÉ** : prouvé sur le code actuel.
- **CORRIGÉ ET RETESTÉ** : défaut trouvé, corrigé, puis scénario rejoué.
- **ÉCHEC**.
- **NON TESTÉ**.
- **LIMITE** : non résolu, avec sa cause.

## 1. Missions utilisateur et runs analysés

Les runs utilisateur ont été copiés par liens physiques avant toute analyse, dans `rosbags/preserved_user_runs_20261129/`. Ils sont donc préservés même en cas de nouvelle suppression.

| Mission | Heure (UTC) | Cible | Run(s) | Résultat observé |
|---|---|---|---|---|
| `2624a0d0` | 15:04 | appartement B8 (B02-E01-A04) | `…150450_20750` | 4 points + **3 revisites hors cible**, H à 0,016 m |
| `42701050` | 15:16 | Bâtiment J (B10) | `…151623_23712` | 23/112 points, arrêt `frame_sync_invalid: px4:no_fresh_acquisition`, **posé à 38,4 m du H**, désarmé, `recovery_required` |
| `ef43407b` | 13:56 | A1 (B01-E00-A01) | — | plan seulement (montrait tout l'étage, corrigé le 29 nov.) |
| `a5548cd2` | 13:15 | Bâtiment I (B09) | `…131922_1089` | terminé ; dossier de run supprimé à 13:55 (voir § 9) |

Les missions de test de Claude sont séparées :
- 14:27–14:51 : plans, puis vols C2+C6 `ea041bdd` et `b007607e` ;
- 16:08–17:24 : vols C5 `bfd6a46c`, C6 `f67796d6`, C1 `8a9837c4`, Bâtiment L `0b11b898`, et plans de contrôle.

## 2. Problème 1 — photos hors cible pour une inspection d'appartement

### Causes démontrées

1. **Revisites hors cible**, prouvées par les images.
   - Le run `150450` (B8) contient 3 captures `revisit_*` du candidat YOLO `ANOM_001`. Ces images (`avant_revisites_B8_hors_cible.jpg`) montrent la rue et d'autres bâtiments.
   - La position du candidat était à 2,7 m de hauteur, environ 2 m devant le mur, pas sur la façade.
   - La revisite a donc dirigé le drone vers un point en l'air. Ces images ont été importées dans l'inspection du logement.
2. **Les « cellules » ne prouvaient pas les limites du logement.**
   - Le contrôle « repère = centroïde de sa cellule » est circulaire : une grille régulière de repères le satisfait toujours.
   - La source Résidia ne fournit ni cloisons, ni contour, ni surface (`area_m2 = null`), ni lien fenêtre/balcon → logement.
   - Les fenêtres de chaque bâtiment forment un seul maillage `Details_*`, et les façades sont déclarées comme `common_zones`.
   - **Ce qui manque** pour une attribution fiable : un plan d'étage (limites des lots) ou une table « ouverture/surface de façade → logement » dans la source.

### Corrections

- **Source des photos hors cible** :
  - avant de voler vers un candidat, la revisite exige qu'il soit sur un mur (≤ 0,6 m d'une façade) ;
  - dans une mission d'appartement, il doit aussi être dans le secteur du logement choisi ;
  - sinon, le candidat est clos `UNRESOLVED / OUT_OF_SCOPE` sans vol (`apartment_surfaces.revisit_scope_refusal`, `managed_inspection._revisit_refusal`, `AnomalyRegistry.refuse`).
- **Attribution honnête** :
  - la cellule devient un **secteur présumé** (`basis = presumed_sector_nearest_marker`), documenté comme tel ;
  - il sert à cadrer et à mesurer la couverture, jamais à attribuer un défaut au logement ou à son client ;
  - une anomalie localisée dans un secteur reste « Secteur présumé de X · appartement à confirmer », avec `apartments = []` ;
  - photos : « Secteur présumé de C6 · image à 92 % dans le secteur · calculé sur la pose réelle ».
- **Couverture** :
  - les vues vont jusqu'aux bords du secteur ;
  - la distance est choisie pour couvrir toute la hauteur de l'étage ;
  - résultat : 100 % × 100 % pour les étages, contre 88–92 % × 77–100 % auparavant.
- **Pas de faux « complet »** :
  - l'import calcule, par logement, si toutes les vues prévues ont une photo dans le secteur et si le secteur est entièrement dans le champ ;
  - sinon l'inspection passe `in_progress` (sans date de fin) ;
  - la conclusion donne les causes, par exemple « vues partagées 0/2 sur FAC1 ; FAC1 : secteur dans le champ à 100 % en largeur × 56 % en hauteur ».

### Essais en vol (navigateur, SPEED=1)

| Logement | Mission | Points | Revisites | Rattachement mesuré (pose réelle) | Statut AppDrone | Atterrissage H |
|---|---|---:|---:|---|---|---|
| C5 (B03-E01-A01, angle, FAC1 + FAC4) | `bfd6a46c` | 4/4 | 0 | 88–93 % du secteur C5, le reste en bande de dalle ou mitoyenne | `completed`, secteur présumé complet | 0,045 m, désarmé |
| C6 (voisin de C5, FAC1 + FAC2) | `f67796d6` | 4/4 | 0 | 84–93 % du secteur C6 | `completed`, secteur présumé complet | 0,055 m, désarmé |
| C1 (rez-de-chaussée) | `8a9837c4` | 3/3 | 0 | ~42 % C1 / ~40 % C5 + entrée 8 % : **à confirmer** | **`in_progress`, incomplet (56–57 % de la hauteur)** | 0,066 m, désarmé |

Vérification visuelle :
- `photos_c5.jpg` et `photos_c6.jpg` : un seul étage par image, entre deux nez de dalle, sans vue de rue.
- `photos_c1.jpg` : deux étages et la porte d'entrée. Le refus d'attribution correspond à l'image.
- C5 et C6 sont voisins sur la façade 1 : leurs vues sont disjointes (test navigateur `saada-apartment-scope`).

## 3. Problème 2 — inspection du bâtiment non terminée

### Cause démontrée

Séquence observée dans les runs `151623` et `154313` :
1. Gazebo grossit d'environ 330 Mo/min sur le chemin de rendu GPU. Ce taux est identique sur tous les runs du jour.
2. La RAM disponible de la VM WSL baisse (12,6 → 2,2 Go en 18 min).
3. Le noyau swappe (`pswpout` ~6 000 pages/10 s), puis effectue de la récupération mémoire directe (`pgsteal_direct`).
4. Le flux PX4/MAVROS se fige (`timesync RTT 408 ms`, trou de 2,0 s), donc `frame_sync_invalid`.
5. La sécurité de navigation déclenche un atterrissage immédiat.

- Dans le run `151623`, l'arrêt s'est produit à 38 m du H, après une montée de la pression E/S de 0 à 21 %. Cette pression était nulle sur les runs réussis.
- La batterie n'est pas en cause : 98 % au moment de l'arrêt.
- La garde mémoire existante ne s'est pas déclenchée : elle comptait le swap libre comme marge (`MemAvailable + SwapFree < 2,5 Go`).

### Corrections

- **Garde mémoire resserrée.** Le retour coopératif au H se déclenche dès que `MemAvailable < 3 500 Mo`. L'ancienne règle est conservée. Le swap commence vers 3,4 Go disponibles. Aucune sécurité n'est assouplie.
- **Sortie terminée et bâtiment terminé sont distingués.**
  - Une sortie terminée par un repli de sécurité mais posée **sur le H** et désarmée devient :
    - `finished` si le checkpoint prouve toutes les vues ;
    - `queued` (sortie suivante) si elle a fait progresser le checkpoint.
  - Sans progrès : pas d'enchaînement (pas de boucle).
  - Hors H : la récupération reste explicite.
- **Instrumentation.** `monitor_resources.py` enregistre désormais les E/S par disque et par processus, ainsi que les compteurs de swap et de récupération mémoire. C'est ce qui a permis d'identifier la cause du second incident.
- **Batterie dans le bilan.** `battery_end` est la dernière valeur mesurée armé, et non la remise à 100 % de PX4 au sol. Avant : « 100 → 100 » alors que le minimum réel était de 33 %.

### Essais en vol (navigateur)

**Bâtiment J (`42701050`)** :
- récupération explicite hors H depuis l'interface, puis nouvelle session SITL au H ;
- sortie 2 (`154313`) : les 89 points restants, soit **112/112** ;
- repli de sécurité à 0,58 m au-dessus du H (trou PX4 de 2 s), posé **sur le H à 0,033 m**, désarmé ;
- l'état historique `failed` n'a pas été réécrit : avec la nouvelle règle, ce cas serait `finished`.

**Bâtiment L (`0b11b898`), lancé et suivi entièrement depuis le navigateur, sans intervention :**

| Sortie | Points | Fin | Batterie min. | H | Vidéo |
|---|---:|---|---:|---|---|
| 1 `164256` | 54 | `host_memory_reserve: 3386 MB RAM available < 3500 MB` (retour coopératif) | 33 % (> 15 % nominal) | 0,025 m, désarmé | disponible |
| 2 `170049` (enchaînée automatiquement, nouvelle session, batterie rechargée à 100 %) | 58 | toutes les vues photographiées | — | 0,030 m, désarmé | disponible |

Résultat : checkpoint **112/112**, mission `finished`. La progression entre sorties est dans `reprise_0b11b898.jsonl` : 0 → 54 → 112.

## 4. Problème 3 — vidéo

### Cause démontrée

- **Aucune vidéo n'était produite.** `UAS_RECORD_RAW_CAMERA=0` par défaut ; le flux RGB brut avait été retiré du bag pour limiter la charge. L'export était donc `csv_only`, sans MP4.
- **AppDrone n'avait aucune fonction vidéo** : ni route, ni lecteur. Il n'y avait donc pas de problème d'import ou de droits.

### Corrections

- **Enregistreur léger `flight_video_recorder.py`** :
  - 640×360, à la cadence caméra, encodage H.264 pendant le vol, priorité basse (`nice 10`) ;
  - MP4 fragmenté pendant l'enregistrement, donc lisible même après une interruption ;
  - à l'arrêt : remux `+faststart`, puis décodage complet par `ffprobe`.
- **Statut explicite `analysis/video_status.json`** :
  - valeurs : `recording` → `finalizing` → `available` (images et durée vérifiées) ou `failed` (avec la cause) ;
  - `video_status_check.py` transforme tout état non terminal en `failed` avec sa cause ;
  - un `available` sans fichier lisible devient lui aussi `failed`.
- **Arrêt de l'enregistreur** : attente bornée séparée, pour que l'échéance du bag n'en dépende jamais.
- **Exécuteur** : expose `video` par run (`not_recorded` pour les runs antérieurs).
- **AppDrone** :
  - route `GET /saada/missions/{id}/runs/{run}/video` (administrateur ; 409 avec la cause si la vidéo n'est pas disponible ; `?download=true` pour le téléchargement) ;
  - panneau « Vidéos des vols » : Enregistrement en cours / Export en cours / Vidéo disponible / Échec + cause / Aucune vidéo.

### Défaut trouvé pendant la validation

- **Défaut :** au premier vol équipé (`154313`, 2 874 images encodées), la finalisation a planté. Cause : collision de nom d'argument `write_status(path=…)`.
- **Correction :** l'argument a été renommé, avec un test.
- **Récupération :** le fichier, déjà finalisé, a été re-vérifié explicitement (`--reverify-failed`, décodage ffprobe : 2 874 images, 718,5 s). La correction est tracée dans le statut (`corrected_from`).
- **Vols suivants :** C5, C6 et C1 ont produit une vidéo `available` du premier coup (1 451, 1 075 et 1 183 images).

### Navigateur (`saada-video.spec.ts`, 3/3)

- La vidéo de C5 se lit dans la page : durée 362,75 s, 640×360, aucune erreur du lecteur.
- Le téléchargement fonctionne (`attachment`).
- Un client reçoit 403.
- Le run B8 antérieur affiche « Aucune vidéo pour ce run ».
- Capture : `video-bfd6a46c.png`.

## 5. Scénarios avant/après

| Scénario | Avant | Après |
|---|---|---|
| Appartement B8 : photos hors cible | 3 vues de rue importées | 0 revisite hors façade ou hors secteur (C5, C6, C1) — **CORRIGÉ ET RETESTÉ** |
| Attribution d'une photo | « Appartement C6 · vérifié » | « Secteur présumé de C6 · image à 92 % dans le secteur » — **CORRIGÉ** |
| Défaut → client sur une simple cellule | attribué | candidat « à confirmer », non lié au client — **CORRIGÉ ET RETESTÉ** (test backend) |
| Rez-de-chaussée | « terminée » | `in_progress`, 56 % de hauteur, cause affichée — **CORRIGÉ ET RETESTÉ** (vol C1) |
| Couverture d'un secteur d'étage | 88–92 % × 77–100 % | 100 % × 100 % — **CORRIGÉ ET RETESTÉ** (C5, C6) |
| Bâtiment complet | arrêt à 23/112, posé à 38 m du H | B10 : 112/112 après reprise ; B12 : 112/112 en 2 sorties automatiques — **CORRIGÉ ET RETESTÉ** |
| Garde mémoire | jamais déclenchée (swap compté) | retour coopératif à 3 386 Mo, posé au H — **CORRIGÉ ET RETESTÉ** |
| Sortie avec repli posée sur le H | mission `failed` | `finished` ou `queued` selon le checkpoint — **CORRIGÉ** (5 tests) ; non rejoué en vol |
| Vidéo | inexistante | MP4 lisible et téléchargeable, état explicite — **CORRIGÉ ET RETESTÉ** |
| Bilan batterie | 100 → 100 | dernière valeur armé — **CORRIGÉ** (pas encore observé en vol) |

## 6. Vols et distances d'atterrissage au H (29 novembre, après corrections)

| Mission | Run | Points | Fin | H |
|---|---|---:|---|---|
| B10 reprise | `154313_29508` | 89 | repli à 0,58 m au-dessus du H | 0,033 m |
| C5 | `160836_39890` | 4 | toutes les vues | 0,045 m |
| C6 | `162150_43570` | 4 | toutes les vues | 0,055 m |
| C1 | `163045_46030` | 3 | toutes les vues | 0,066 m |
| B12 sortie 1 | `164256_49656` | 54 | réserve mémoire | 0,025 m |
| B12 sortie 2 | `170049_55596` | 58 | toutes les vues | 0,030 m |

Désarmement confirmé sur les 6 vols ; aucun atterrissage hors H après les corrections.

## 7. Matrice fonctionnelle (navigateur sur la pile isolée 8081 + Mailpit ; API directes)

| Domaine | Suite / preuve | Résultat |
|---|---|---|
| Connexion, déconnexion, sessions, verrouillage, changement de mot de passe | `session-security`, `ux-tour` | VALIDÉ (11/11) |
| Utilisateurs et rôles, création, désactivation refusée côté serveur, réactivation | `accounts-apartments` | VALIDÉ après correction du test (3/3 répétés) |
| Plusieurs appartements par client, isolation entre clients | `accounts-apartments`, `application`, `role-inspections-probe`, `access_matrix.py` | VALIDÉ |
| Résidence, bâtiments, étages, appartements, nomenclature | `application`, `api_nomenclature_probe.py` (17/17) | VALIDÉ |
| Rapports PDF, rendez-vous, interventions, notifications (e-mails capturés par Mailpit) | `application`, `business-v2`, `forms-notifications` | VALIDÉ |
| Anomalies existantes | `anomalies-probe` | VALIDÉ |
| Sélection des cibles, calcul du plan, portée par appartement, bâtiment, résidence | `saada-apartment-scope` (4/4) | VALIDÉ |
| Lancement, suivi, retour au H, recharge, reprise | vols § 6, `saada-building-resume` | VALIDÉ |
| Arrêt coopératif depuis l'interface | vol D5 du 28 nov. (`AUDIT_UX_FONCTIONNEL_SIMULATION.md`) | VALIDÉ le 28 nov., non rejoué |
| Vidéo, galerie, modèle 3D | `saada-video` (3/3), captures du mission view | VALIDÉ |
| Exécuteur indisponible | `executor-offline`, avec le service réellement arrêté | VALIDÉ |
| Redémarrage des services | redémarrage de la pile isolée : compteurs identiques (35 utilisateurs, 289 appartements, 26 inspections, 36 pièces jointes, 18 anomalies, 14 rapports) ; redémarrage réel de la machine à 21:56 : données intactes | VALIDÉ |
| Accès directs aux API et aux fichiers (photos, vidéo, traversée de chemin) | `access_matrix.py`, tests backend (vidéo : 403 client, 404 autre mission, 422 chemin) | VALIDÉ (6 « FLAG » = faux positifs, voir ci-dessous) |
| Double clic au lancement, vol concurrent refusé | `saada-ui-flows` du 28 nov. | VALIDÉ le 28 nov., non rejoué |

Note sur les 6 « FLAG » du probe d'accès :
- le probe signale tout 200 obtenu par un non-administrateur ;
- vérification du contenu : arbre Saada vide pour les clients, structure sans `client_ids` pour le technicien, centre d'actions limité à chaque utilisateur ;
- aucune fuite.

Tests corrigés (assertions conservées ou renforcées, aucune supprimée) :
- `accounts-apartments` : attente de la réponse du POST avant de recharger ; recherche de « Nora » et d'« Omar Alami » au lieu de supposer la page 1 (19 clients, dont 15 créés par les tests).
- `application` : recherche de l'inspection, plus contrôle d'isolation via l'API **sur toutes les pages**.
- `executor-offline` : libellé « Bâtiment A ».
- Cause commune : le volume de données de test accumulé depuis le 26 nov. dépasse 12 éléments par page.

Dernière passe complète (pile isolée, lots espacés) :

| Lot | Résultat |
|---|---|
| `application` + `business-v2` | 7/7 |
| `accounts-apartments` + `forms-notifications` | 1 échec (pagination des clients), corrigé puis rejoué : 4/4 trois fois de suite |
| `session-security` + `ux-tour` | 11/11 |
| `role-inspections-probe`, `client-crash-probe`, `page-titles-probe`, `anomalies-probe` | 6/6 |
| `saada-apartment-scope` (plans appartement, bâtiment, résidence) | 3/3 |
| `executor-offline` (service arrêté pour l'essai) | 1/1 |
| `saada-video` | 3/3 |
| `api_nomenclature_probe.py` | 17/17 |

Suites unitaires :

| Suite | Résultat |
|---|---|
| Backend AppDrone | 66/66 |
| Simulateur (surfaces, couverture, vidéo, mémoire, preflight, renderer) | 62/62 |
| Exécuteur | 27/27 |
| Paquet ROS `uas_earthen_inspection` | 50 réussis ; 19 échecs **préexistants** (22 sans mes modifications, dont 3 corrigés) |

## 8. Limites restantes

1. **Attribution à un logement.** Les données ne permettent pas d'attribuer de façon certaine une surface, une photo ou un défaut à un logement (voir § 2). Il faut un plan d'étage ou une table ouverture → logement dans la source Résidia.
2. **Rez-de-chaussée.** Le géorepérage garde la caméra à environ 2,95 m. La moitié basse du rez-de-chaussée n'est jamais photographiée, donc ces inspections restent « incomplètes ».
3. **Fuite mémoire de Gazebo (rendu GPU D3D12, ~330 Mo/min).** Elle n'est **pas corrigée**. La garde mémoire est une protection : elle raccourcit les sorties et la reprise automatique les enchaîne. La correction de fond (rendu logiciel bloqué par une barrière de sécurité, ou nouveau pilote WSL/Mesa) reste une décision à prendre.
4. **Origine de la pression E/S du run `151623`.** Elle n'est pas identifiable a posteriori, faute de mesure par processus. L'instrumentation ajoutée la capturera la prochaine fois.
5. **Localisation des détections YOLO.** Une position dans les airs n'est plus revisitée ni attribuée. La qualité de localisation elle-même reste hors périmètre.
6. **Revisites dans un secteur présumé.** Une revisite d'un candidat dans le secteur choisi peut encore cadrer des parties voisines ; elle est étiquetée comme telle.
7. **Statut historique.** La mission B10 `42701050` reste `failed`, alors que sa couverture est complète et qu'elle s'est posée sur le H. Le statut historique n'a pas été réécrit.
8. **Non rejoués aujourd'hui.** L'arrêt coopératif et le double clic ont été validés le 28 novembre.

## 9. Données, préservation et état final

**Suppression constatée.** Le 29 nov. à 13:55, avant cette session, une suppression récursive sous le compte `amine` a vidé la plupart des dossiers `rosbags/full_inspection_*` (voir `INSPECTION_CIBLEE_APPARTEMENT.md` § 7). Rien n'a été supprimé depuis.

**Préservation :**
- runs utilisateur préservés par liens physiques ;
- checkpoint `c880868e` inchangé (sha256 `a8eb8d6d80248558`) ;
- DataSum intact ;
- uploads AppDrone : 2 801 fichiers, cohérents avec les 2 801 pièces jointes.

**Interruption.** Vers 18:00, la machine a été arrêtée : conteneurs tués, code 137. Elle a redémarré à 21:56. Les conteneurs ont été relancés à la reprise ; aucune donnée n'a été perdue.

**Services en fin d'audit :**
- AppDrone production : `residia-db`, `api`, `web` sains, sur les images reconstruites ;
- `uas_sim` démarré ;
- exécuteur actif sur le nouveau code ;
- pile isolée et Mailpit arrêtées, données conservées ;
- aucun vol en cours.
