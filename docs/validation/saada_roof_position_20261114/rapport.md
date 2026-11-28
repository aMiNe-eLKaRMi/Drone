# Saada : artefacts du parapet et suivi de position

Date : 14 novembre 2026. Les changements locaux des deux projets ont été conservés. Aucun nouveau vol n’a été lancé après l’essai documenté ci-dessous.

## Conclusions

### Triangles noirs

La cause est confirmée : les sous-maillages `Details_preview_B###` du parapet réutilisaient des matériaux `Enduit_*` dont les UV échantillonnaient une zone noire/inoccupée de l’atlas `Details`. L’artefact persistait avec les ombres désactivées : les ombres ne sont donc pas sa cause. La correction modifie uniquement ces matériaux de détail, en leur donnant une couleur PBR unie correspondant à l’enduit. Les références de matériaux des façades partagées ne sont pas modifiées.

La transformation est dans `Autonomous-Drone-Inspection/scripts/simulation/prepare_glb.py`, fonction `fix_parapet_enduit_materials` (lignes 16–51). Le lanceur utilise une nouvelle clé de cache `quality_v5`, afin de ne pas réutiliser ou écraser le GLB préparé avec l’ancienne règle. Le GLB source Saada n’a pas été modifié (SHA-256 `c7aaf2cc245ae1badfede8e2df5a8a2178e384de613ee2cdaf2b360ac975ae4a`). Le fichier web optimisé a été régénéré depuis ce modèle et servi dans AppDrone.

Comparaison statique contrôlée, ombres désactivées dans les deux rendus :

- Gazebo avant : [gazebo_rgb_avant.png](gazebo_rgb_avant.png)
- Gazebo après : [gazebo_rgb_apres.png](gazebo_rgb_apres.png)
- Référence fournie : [avant_reference_triangles-noirs.png](avant_reference_triangles-noirs.png) et [avant_reference_angle.png](avant_reference_angle.png)
- AppDrone après correction : [app_vue_3d_apres.png](app_vue_3d_apres.png), [app_vue_3d_mobile_apres.png](app_vue_3d_mobile_apres.png)

L’A/B Gazebo est un rendu de diagnostic avec caméra fixe, pas une capture de la caméra montée sur le drone. Le vol ci-dessous a produit une vraie image d’inspection, mais son cadrage montre une façade au niveau du sol et ne constitue pas une preuve d’image caméra du parapet. On ne prétend donc pas avoir vérifié cet artefact dans une photo aérienne de la caméra d’inspection/YOLO.

### Position dans AppDrone

Le code d’affichage conserve le dernier `position_world` fini reçu et n’invente pas de trajectoire ni de retour au H. Sans mission, pendant l’attente de la première mesure et après péremption, les libellés sont respectivement « Aucune mission en cours », « En attente de télémétrie » et « Dernière position connue à … ». La position et les temps sont affichés dans `frontend/src/pages/SaadaModelViewer.tsx` (notamment lignes 180–218) ; `SaadaPage.tsx` transmet l’état actif de mission.

Pendant le vol réel ci-dessous, le point rouge et les coordonnées réelles ont été observés dans le DOM/AppDrone. Les captures après vol conservent le dernier point effectivement reçu et son état « dernière position connue ». Les images conservées sont [saada-vue-3d-ordinateur.png](flight/saada-vue-3d-ordinateur.png) et [saada-vue-3d-apres-actualisation.png](flight/saada-vue-3d-apres-actualisation.png). La capture de préparation est [01-preparation-vol-reel.png](flight/01-preparation-vol-reel.png).

La panne pendant ce vol est localisée au contrôle de fraîcheur de la pose PX4 dans le synchroniseur : `frame_sync.py`, `current()` (lignes 182–197) émet `px4:no_fresh_acquisition` si aucune mesure PX4 n’est à la fois assez récente en temps simulé et reçue dans le délai monotone permis. Le pont le journalise dans `tf_bridge_node.py`; le contrôleur de vol invalide alors la conversion et déclenche le repli de sécurité. Les preuves ne permettent pas d’attribuer le blocage à un composant précis (ordonnanceur, traitement, transport ou pression de ressources). Aucune tolérance de fraîcheur n’a été relâchée.

## Vol simulé réellement exécuté

- Mission AppDrone : `70de9377-15f7-45f6-a996-9577c3bfabc0`.
- Run : `Autonomous-Drone-Inspection/rosbags/full_inspection_20261114_153554_21879/`.
- Carte Saada, GUI visible (`HEADLESS=0`), facteur demandé `SPEED=1`, périmètre de diagnostic limité à un point. Le plan a retenu `WP_0001`, proche de H parmi les routes sûres acceptées.
- Le prévol a passé, le drone s’est armé et a décollé, puis a atteint le waypoint. La vraie capture est `inspection_frames/initial_0000_1.jpg`, avec son sidecar JSON accepté. Le bilan indique `frames_valid_for_yolo: 0` : aucune anomalie YOLO confirmée, ce qui n’annule pas l’acquisition de la photo.
- La dernière position live observée était proche de `[49.05, -49.16, 2.58]` en coordonnées monde, avec acquisition ROS simulée autour de `99.54 s`. H est `[54, -44, 0.025]`.
- Premier événement anormal armé : `navigation.log`, ligne 270, horodatage ROS `1794670758.922933149` : `[FRAME_TF_INVALID] px4:no_fresh_acquisition`. Ligne 272 (`1794670759.013375760`) : `[FRAME_INVALID] frame_sync_invalid: px4:no_fresh_acquisition`. Lignes 273–274 : repli geofence et arrêt de la mission.
- Le diagnostic de bag distingue acquisition récente et réception bloquée : à sim `109.228 s`, acquisition PX4 `109.120 s` (âge simulé `0.108 s`), mais âge depuis réception monotone `2.324 s`, au-delà de la limite de `2.0 s`. La pose physique Gazebo était reçue depuis environ `0.011 s`. Les messages PX4 reprennent ensuite dans le bag ; cela est compatible avec une pause de callback/ordonnancement, sans en établir l’origine.
- Le contrôleur a engagé une descente de repli et s’est désarmé. Résultat final : `outside_H`, erreur horizontale `7.012996 m` pour une limite de `0.5 m`, mission `MISSION_INCOMPLETE`, motif initial conservé `frame_sync_invalid: px4:no_fresh_acquisition`. L’export a réussi. Sources : `run_status.json`, `mission_summary.json`, `anomalies/inspection_report.md`, `landing.log`.

Cet essai ne valide **pas** un retour réussi au H et ne valide **pas** un vol complet réussi. La demande d’arrêt coopératif a été envoyée après l’apparition du repli automatique, et ne prouve donc pas le scénario de bouton d’arrêt en vol.

## Vérifications effectuées

- `python3 -m unittest tests.simulation.test_prepare_glb_parapet_material` : réussi (1 test). Le test protège la correction des matériaux des détails et vérifie que les références partagées restent inchangées.
- Construction du frontend web AppDrone dans Docker : réussie avant ce rapport ; le bundle utilise le modèle web corrigé. Un avertissement existant sur la taille d’un chunk Vite a été émis.
- Playwright de la vue 3D : rendu/chargement du modèle et état de dernière position après actualisation visibles. Un essai live a atteint la vérification de la position mais son assertion Playwright avait un sélecteur trop strict ; elle a été corrigée ensuite. Aucun nouveau vol n’a été lancé pour répéter cette assertion. Une autre assertion de glisser-déplacer a échoué dans la répétition post-vol ; une exécution antérieure sur mission planifiée avait réussi rotation, zoom et affichage mobile. Les traces Playwright ont été remplacées par les relances et ne sont pas présentées comme preuves conservées.

## Fichiers touchés pour cette correction

Dans `Autonomous-Drone-Inspection` : `scripts/simulation/prepare_glb.py`, `scripts/run_full_inspection.sh`, `scripts/navigation/path_follower.py`, `scripts/navigation/city_coverage.py`, `scripts/navigation/preflight_city_coverage.py`, `scripts/navigation/saada_sorties.py`, tests navigation/simulation, documentation de l’exécuteur et `scripts/appdrone_executor.py` (travail d’intégration déjà présent dans l’arbre local).

Dans `AppDrone` : `frontend/src/pages/SaadaModelViewer.tsx`, `frontend/src/pages/SaadaPage.tsx`, scénarios E2E Saada, dépendances/configuration frontend, bundle web `frontend/public/assets/`, et ce dossier de preuves. Les autres modifications locales déjà présentes dans les deux dépôts ont été laissées en place.

## Étape suivante

Avant un autre vol, instrumenter la réception et l’exécution des callbacks PX4 (compteurs/fréquence et temps monotone à l’entrée callback, à la mise en tampon et à la lecture), ainsi que la charge CPU/mémoire par conteneur. Reproduire le dépassement du délai avec le drone désarmé sous les mêmes conditions GUI, sans relâcher le contrôle de fraîcheur. Ensuite seulement répéter un vol court avec suivi live conservé et vérifier un retour effectif à moins de `0.5 m` de H, ainsi qu’une image de la caméra d’inspection cadrant le parapet.
