# Mise à jour d’avancement — 26 novembre 2026, 09:50 UTC

## État vérifié

- Mission `c880868e-7eb0-4d77-8a2b-c7fb931100ed` : `recovery_required`.
- Checkpoint : **516/1 628 points distincts (31,70 %), 1 112 restants**. Les 522 observations ne signifient pas 522 points couverts; 48 observations sont non vérifiées.
- Dernier run : `full_inspection_20261126_090802_43210`. Le lancement depuis AppDrone n’a validé aucune capture. Le contrôleur a échoué avant une inspection avec `NameError: name 'sys' is not defined` dans `navigation.log:180` pendant la demande de mode OFFBOARD. Le nettoyage confirme contact au H et désarmement dans `landing.log:2` et `lifecycle.jsonl`; l’inspection est toutefois `runtime_failed`, export `csv_only`, code 1. Cette fin au sol ne valide pas un vol.
- Prévol : 2 routes retenues sur 31 candidates; les autres routes ont été différées après la limite de recherche A*. Cette limitation et le comportement du budget de sortie restent à analyser séparément.

## Changements et vérifications de cette reprise

- Un import `sys` a été ajouté dans `scripts/navigation/path_follower.py`; le test unitaire ciblé `test_mode_requests_have_no_OFFBOARD_backlog_during_landing` a réussi. Le run réel précédemment lancé a néanmoins encore rencontré `NameError`; il faut vérifier le code réellement chargé au prochain essai avant de déclarer le défaut corrigé.
- Des vérifications de preuve terminale ont été ajoutées à `scripts/appdrone_executor.py` pour une reprise SITL après un échec au sol sans capture; `backend/app/simulator.py` expose cette possibilité à l’état `recovery_required`. La validation ciblée de ces changements et la vérification complète dans le navigateur restent à faire.
- Le test Playwright `saada-outside-h-restart-live.spec.ts` a expiré en attendant une nouvelle preuve de checkpoint. Aucun JPEG d’inspection n’a été produit. Traces conservées dans `frontend/test-results/saada-outside-h-restart-li-78e0b-uis-reprise-depuis-AppDrone/`.

## Pause et suite

Aucun vol ni test ne tourne. L’exécuteur a été arrêté; `uas_sim` reste démarré sans Gazebo/PX4 et AppDrone principal est sain sur les ports 8080/8000. Le checkpoint et les captures antérieurs sont préservés. La prochaine étape est de valider le correctif `sys` et les conditions strictes de récupération sans décollage, puis de vérifier à l’écran **516/1 628** avant un unique essai court.

Aucun résultat ne prouve encore une nouvelle photo, un retour au H après inspection, deux sorties consécutives ni la reprise de la campagne. YOLO n’a pas été modifié.

---

# État courant — mise à jour du 22 novembre 2026, 17:50 (WSL)

> Cette mise à jour remplace les compteurs des sections historiques plus bas. Les runs et preuves anciens restent conservés comme historique.

## Bilan vérifié

- Mission de campagne `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, périmètre résidence entière, état `recovery_required`.
- Checkpoint : **368 / 1 628 points distincts photographiés (22,60 %)**; **1 260 restants**, 0 point déclaré indisponible, 0 point en échec et 0 clé complétée non vérifiée. Le fichier de checkpoint contient 374 observations; six sont des photos supplémentaires sur des points déjà couverts. Les 748 références d’images et sidecars existent. Il y a 48 enregistrements séparés dans `unverified_observations`; ils ne sont pas ajoutés à la couverture.
- Couverture : **14 façades complètes**, **1 partielle** (B01/FAC2, 20/24) et 49 sans photo validée. Les bâtiments entièrement couverts selon le plan sont B05, B09 et B13; B01 est partiel.
- Trois sorties les plus récentes : deux sorties réussies de 7 captures avec retours H à 0,03138 m et 0,07209 m; puis une sortie sans photo, interrompue par le watchdog depth à 2,509 s et finie en `AUTO.LAND` hors H à 96,37565 m. Cette dernière reste `recovery_required`.
- L’exécuteur WSL est maintenant arrêté; port 8765 libre. Aucun vol, Gazebo/PX4, recorder, export, Playwright ou build n’est actif. AppDrone et le conteneur shell `uas_sim` restent `Up`. L’espace libre mesuré est 569 Go sous WSL et 79 Go sur C:.

### Couverture par bâtiment et façade

Chaque valeur est points distincts validés / points prévus.

| Bâtiment | FAC1 | FAC2 | FAC3 | FAC4 | Total |
|---|---:|---:|---:|---:|---:|
| B01 | 0/32 | 20/24 | 32/32 | 24/24 | 76/112 |
| B02 | 0/27 | 0/18 | 0/27 | 0/18 | 0/90 |
| B03 | 0/24 | 0/18 | 0/24 | 0/18 | 0/84 |
| B04 | 0/36 | 0/24 | 0/36 | 0/24 | 0/120 |
| B05 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B06 | 0/32 | 0/24 | 0/32 | 0/24 | 0/112 |
| B07 | 0/27 | 0/18 | 0/27 | 0/18 | 0/90 |
| B08 | 0/24 | 0/18 | 0/24 | 0/18 | 0/84 |
| B09 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B10 | 0/32 | 0/24 | 0/32 | 0/24 | 0/112 |
| B11 | 0/32 | 0/28 | 0/32 | 0/28 | 0/120 |
| B12 | 0/32 | 0/24 | 0/32 | 0/24 | 0/112 |
| B13 | 27/27 | 21/21 | 27/27 | 21/21 | 96/96 |
| B14 | 0/24 | 0/18 | 0/24 | 0/18 | 0/84 |
| B15 | 0/32 | 0/28 | 0/32 | 0/28 | 0/120 |
| B16 | 0/27 | 0/21 | 0/27 | 0/21 | 0/96 |

### Dernier blocage

Dans `full_inspection_20261122_170123_37177/navigation.log:298-300`, le premier événement anormal est `Depth cloud stale: received_age=2.509s limit=2.500s`, à 66 % de batterie (seuil nominal 15 %). La dernière mesure avant la coupure est à 0,156 s d’âge avec callback gap 0,236 s (`:292`); le flux ne réapparaît qu’à acquisition 247,0 s (`:318`). Le bag n’a pas enregistré le topic `/points` brut; le point précis de rupture entre publisher Gazebo, bridge et consommateur reste donc inconnu.

Le contrôleur a engagé `RETURN_HOME`, puis à `navigation.log:309-312` une mise à jour de la carte a montré le drone à l’intérieur du volume de clearance d’un obstacle. Il a refusé le trajet et basculé vers le repli `AUTO.LAND`. Le retour au H n’a pas réussi. Le journal historique garde `unconfirmed`; un sidecar append-only confirme ensuite contact physique stable et désarmement, mais **96,37565 m du H**. Le watchdog et le clearance guard restent inchangés.

Une correction de finalisation distingue maintenant le contact au sol d’un atterrissage réussi au H. Les tests de code ciblés ont passé 20/20 dans le conteneur; l’ancien `run_status.json` n’a pas été modifié. Cette correction ne résout pas la perte intermittente du nuage depth ni la sécurité du retour depuis ce cas.

Le bouton de reprise reste bloqué par un faux positif dans le scanner de processus hôte : la commande de sondage Docker se détecte elle-même à cause de la chaîne `path_follower.py`. Ce défaut n’a pas encore été corrigé. Mission `recovery_required`; `stop.request` absent, trois demandes historiques préservées sous `stop_requests/consumed/`; fichiers `campaign.lock` et `checkpoint.progress.lock` présents et vides, à ne pas supprimer manuellement. Premier point du plan interrompu, donc toujours à traiter : B01 / FAC2 / étage E03, fraction 0,58333333.

### Sorties récentes et cadence observée

| Run | Nouvelles photos | Motif / batterie au déclenchement | Résultat H |
|---|---:|---|---|
| `full_inspection_20261122_164007_31532` | 7 | Tous les points choisis terminés; 66 % | H confirmé, 0,03138 m; désarmé |
| `full_inspection_20261122_165105_34992` | 7 | Tous les points choisis terminés; 67 % | H confirmé, 0,07209 m; désarmé |
| `full_inspection_20261122_170123_37177` | 0 | Nuage depth périmé; 66 %, puis clearance conflict | Retour raté; contact stable et désarmé constatés hors H à 96,37565 m |

Les démarrages des deux dernières sorties réussies sont espacés d’environ 658 s puis 618 s, chacune ajoutant 7 points distincts. Cela donne **88 à 94 secondes par point**, avec préparation et transition vers la sortie suivante incluses. Pour 1 260 points restants, l’estimation nominale est **31 à 33 heures** si cette cadence tient; elle ne comprend pas les incidents et reprises. Elle repose sur seulement deux intervalles et doit être traitée comme une fourchette indicative.

Le planificateur actif réserve 600 s pour le vol et environ 141–147 s pour le retour; `max_points=null` et le mode test est désactivé. Les sorties ont néanmoins été de 7 points, car le budget de planification sélectionne un sous-ensemble et la fin des points sélectionnés déclenche le retour, à 66–67 % — pas le seuil batterie. Ces runs ne justifient pas de modifier le seuil 15 % ou d’augmenter le budget. Temps de correction restant : estimation de planification **2–4 h** pour corriger le scanner, tracer le maillon depth manquant et valider une nouvelle sortie; confiance faible, car l’origine du trou de capteur n’est pas isolée.

## Prochaines étapes en priorité

1. Corriger et tester le faux positif du scanner de processus, redémarrer l’exécuteur, puis vérifier la procédure de reprise sans décollage.
2. Reprendre explicitement la mission avec le sidecar de contact, préserver l’ancien retour échoué et le checkpoint à 368.
3. Ajouter une instrumentation ciblée Gazebo natif → bridge → `/points` → callback, puis vérifier la fraîcheur et la navigation sans changer les limites.
4. Reprendre depuis le point stable `B01/FAC2/E03/0.58333333`; confirmer la première photo durable dans le checkpoint, puis au moins deux retours au H avant de poursuivre les sorties.
5. Suivre les points distincts et la couverture façade par façade jusqu’à la fin; YOLO et son fine-tuning restent reportés.

---

# Mise à jour vérifiée — 27 novembre 2026, 19:27 UTC

Cette section remplace les anciens compteurs et états affichés plus bas. Les historiques sont conservés, mais ne doivent pas servir de compteur courant.

## Campagne

- Mission : `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, campagne Saada complète, actuellement `failed` côté AppDrone après le dernier lancement qui n’a pas décollé. Aucun processus de mission actif.
- Checkpoint : **812/1 628 points distincts photographiés (49,88 %), 816 restants**. Il contient **820 observations** : 8 observations supplémentaires ne sont pas de nouveaux points. Toutes les références d’images et de sidecars existent. Aucun point indisponible ou échec individuel n’est inscrit dans le checkpoint.
- Couverture bâtiment : B01 112/112, B02 90/90, B03 84/84, B04 120/120, B05 112/112, B06 0/112, B07 0/90, B08 84/84, B09 84/84, B10 0/112, B11 0/120, B12 30/112, B13 96/96, B14 0/84, B15 0/120, B16 0/96. Au total, 33 façades complètes, une partielle (B12/FAC1 : 6/32), et 30 sans capture.

## Résultats récents

| Run | Résultat établi |
|---|---|
| `full_inspection_20261127_134353_28992` | 55 photos valides; retour au H confirmé à 0,0150 m; désarmement et export confirmés; checkpoint 700→755. |
| `full_inspection_20261127_140126_44731` | 57 nouvelles photos; demande de retour à environ 65 %; recherche de retour arrêtée après 992 nœuds; repli `AUTO.LAND`; contact au sol et désarmement, mais hors H à 63,2846 m. Historique conservé comme retour échoué. Checkpoint 755→812. |
| `full_inspection_20261127_191852_22654` | Pas de vol : 56/56 routes photo validées, aucune vue indisponible, mais `return_route: null`; le prévol a arrêté le lancement avant navigation. 0 capture et aucun changement du checkpoint. `run_status.json` dit `startup_failed`, `navigation_launch_not_started`, `csv_only`. |

## Corrections et vérifications de cette reprise

- La configuration backend pointe vers l’exécuteur WSL sur `http://host.docker.internal:8765` (`backend/app/config.py:24` et `backend/app/simulator.py:131–173`). Le canal utilise une signature HMAC lue depuis un fichier secret; le secret n’est pas reproduit ici. La connectivité avait été vérifiée depuis le conteneur API avant l’arrêt de l’exécuteur.
- Le marqueur d’arrêt historique appartenait à la mission et son problème de permission a été corrigé afin que le flux explicite de reprise puisse l’archiver. À présent aucun `stop.request` n’est présent; l’exécuteur est arrêté et le port 8765 libre.
- La correction de cohérence de marge de retour est présente dans `scripts/navigation/preflight_city_coverage.py` et `scripts/navigation/safety/ros_guard.py`; 24 tests ciblés ont réussi dans le conteneur candidat avant la pause. La vérification de chargement Docker a confirmé ces fichiers dans `uas_sim`.
- La tentative navigateur de reprise a atteint l’étape de lancement, mais pas un vol : mission terminée `failed`, run 191852 arrêté au prévol. Le dernier `saada-outside-h-restart-live.spec.ts` n’a donc pas démontré photo durable ou atterrissage.

## Blocage et suite

Le bloqueur est l’absence de trajet conservateur de retour au H dans le prévol du run 191852. Le résumé de prévol ne conserve pas la cause détaillée de la recherche, donc il faut instrumenter son résultat (budget/raison/dernier nœud) avant une nouvelle tentative. Le retour raté du run 140126 est un incident distinct : le conflit de dégagement dynamique suivi de `search deadline after 992 nodes` a forcé un atterrissage hors H. La priorité à la reprise est d’exposer le motif exact de refus de trajet, corriger seulement la cause démontrée, refaire le prévol sans armement, puis valider un vol court avant de continuer la campagne. Ne pas augmenter les limites de sécurité pour contourner ces échecs.

L’avancement de couverture ci-dessus (49,88 %) n’est pas l’avancement global de l’application. Les rôles, droits, rapports, interventions et attribution fine des appartements nécessitent encore une validation dédiée. Les prédictions YOLO restent hors périmètre jusqu’à la validation de la navigation et des captures.

---

# État courant prioritaire — 27 novembre 2026, 19:27 UTC

Les anciens compteurs et statuts ci-dessous sont historiques. Le checkpoint vérifié est **812/1 628 points distincts (49,88 %), 816 restants**, avec 820 observations et aucun fichier référencé manquant. Le dernier run `full_inspection_20261127_191852_22654` a échoué au prévol, sans décollage ni photo, car aucune route de retour n’a été validée. Mission AppDrone : `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, échec du dernier lancement; aucun processus de vol actif. Voir la section détaillée « Mise à jour vérifiée — 27 novembre 2026, 19:27 UTC » plus bas et `RAPPORT_GLOBAL_PROJET.md`.

# Rapport d’avancement — campagne Saada

État vérifié le 21 novembre 2026, après mise en pause coopérative.

## Synthèse historique — état du 21 novembre (remplacé par la mise à jour courante ci-dessus)

Les valeurs et étapes ci-dessous décrivent l’état du 21 novembre et sont conservées comme historique. Ne pas utiliser les actions de reprise de cette section; l’état actuel est 368/1 628 et la prochaine action est donnée dans la synthèse du 22 novembre.

- Mission : c880868e-7eb0-4d77-8a2b-c7fb931100ed — Toute la résidence.
- Checkpoint dédié : Autonomous-Drone-Inspection/rosbags/app_missions/c880868e-7eb0-4d77-8a2b-c7fb931100ed/checkpoint.json.
- Couverture vérifiée : **347 / 1 628 points distincts (21,31 %)**.
- Restants : **1 281**. Cibles indisponibles : **0**. Points non résolus : **0**.
- Le checkpoint contient **353 photos distinctes** pour 347 points : six photos supplémentaires sont des prises additionnelles sur des points déjà couverts, pas six points de plus.
- Tous les chemins image et sidecar des 353 observations existent : 706 références contrôlées, aucune manquante.
- État AppDrone : recovery_required. Il faut vérifier et traiter la récupération SITL avant tout nouveau décollage.
- Le dernier run a été exporté, le drone est désarmé. La demande cooperative d’arrêt est conservée et le superviseur n’a pas lancé de sortie suivante.

## État par bâtiment et façade

Chaque cellule indique points avec photo valide / points prévus. Aucun point indisponible ni échec non résolu n’est présent au checkpoint.

| Bâtiment | Façade 1 | Façade 2 | Façade 3 | Façade 4 | Total |
|---|---:|---:|---:|---:|---:|
| B01 | 0/32 | 0/24 | 31/32 | 24/24 | 55/112 |
| B02 | 0/27 | 0/18 | 0/27 | 0/18 | 0/90 |
| B03 | 0/24 | 0/18 | 0/24 | 0/18 | 0/84 |
| B04 | 0/36 | 0/24 | 0/36 | 0/24 | 0/120 |
| B05 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B06 | 0/32 | 0/24 | 0/32 | 0/24 | 0/112 |
| B07 | 0/27 | 0/18 | 0/27 | 0/18 | 0/90 |
| B08 | 0/24 | 0/18 | 0/24 | 0/18 | 0/84 |
| B09 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B10 | 0/32 | 0/24 | 0/32 | 0/24 | 0/112 |
| B11 | 0/32 | 0/28 | 0/32 | 0/28 | 0/120 |
| B12 | 0/32 | 0/24 | 0/32 | 0/24 | 0/112 |
| B13 | 27/27 | 21/21 | 27/27 | 21/21 | 96/96 |
| B14 | 0/24 | 0/18 | 0/24 | 0/18 | 0/84 |
| B15 | 0/32 | 0/28 | 0/32 | 0/28 | 0/120 |
| B16 | 0/27 | 0/21 | 0/27 | 0/21 | 0/96 |

Au total, 13 façades sont complètes, une est partielle (B01/FAC3, 31/32) et 50 n’ont encore aucune capture validée. Les bâtiments B05, B09 et B13 sont complets. B01 est partiel. Les 12 autres bâtiments n’ont pas encore de couverture.

Le run B13 historique full_inspection_20261118_175823_10731 (96/96) est déjà compris dans ces 347 points; il n’est pas recompté séparément.

## Sorties depuis le dernier checkpoint à 316

| Run | Photos valides ajoutées | Motif du retour | Batterie au déclenchement | Résultat au H |
|---|---:|---|---:|---|
| full_inspection_20261121_174032_74936 | 10 | Tous les points planifiés de la sortie terminés | 66 %, seuil configuré 15 % | landed_on_H, 0,0183 m, désarmé |
| full_inspection_20261121_174935_83439 | 10 | Tous les points planifiés de la sortie terminés | 67 %, seuil 15 % | landed_on_H, 0,0215 m, désarmé |
| full_inspection_20261121_175820_91445 | 9 | Tous les points planifiés de la sortie terminés | 67 %, seuil 15 % | landed_on_H, 0,0193 m, désarmé |
| full_inspection_20261121_180855_101579 | 2 | Arrêt demandé par l’administrateur à WP_0003 | 67 %, seuil 15 % | outside_H, 0,5756 m, désarmé; retour non réussi |

Le run 34 avait un plan de 7 points, une estimation de 389,8 s et aucune limite de test de points. Les deux photos ont été écrites dans le checkpoint pendant le vol. Le test de fraîcheur caméra reste actif; les 2 captures du run 34 ont été importées par l’API après l’export, avec safe_landing=false.

La campagne a enregistré 33 sorties au total : 27 résultats landed_on_H, 5 outside_H et un unconfirmed. Ce compte inclut des sorties sans capture et un arrêt au sol; il ne signifie pas 33 sorties de couverture réussies.

## Dernier événement et blocage

L’administrateur a cliqué dans AppDrone sur « Arrêter et revenir au H ». La demande a été acceptée par l’API et enregistrée dans stop.request pour la mission ci-dessus. Le contrôleur a confirmé la demande et la phase RETURN_HOME. Les preuves sont dans :

- full_inspection_20261121_180855_101579/navigation.log:323-326 : demande reçue, batterie 67 %, seuil 15 %, transition RETURN_HOME.
- navigation.log:446-448 : retour devenu impossible dans le budget du point actif; erreur exacte return_home_route_unavailable: operator_requested_return_to_H; navigation_failure=waypoint_timeout: position not reached within budget, puis passage en EMERGENCY.
- navigation.log:449-472 : AUTO.LAND, désarmement au sol et LANDING_RESULT outside_H à 0,575552 m du centre du H.
- landing.log:1 : « Landed and disarmed (shutdown verified) ».
- recorder.log:53-55 et export.log : écriture du cache final, recorder arrêté, exports CSV terminés.
- run_status.json et mission_summary.json : mission MISSION_INCOMPLETE, stop_reason landing_outside_H, export csv_only, 2 photos, batterie de fin 53 %.

Le contrôleur a essayé le retour, puis le délai d’atteinte d’un waypoint de retour a expiré. Le repli AUTO.LAND a évité de laisser le drone armé, mais a posé 0,5756 m à côté du H, au-delà de la limite de 0,5 m. Le déclencheur n’était ni la batterie ni la fin de la couverture. La cause exacte de l’expiration du waypoint (géométrie du trajet, déplacement réel, estimation et budget de poursuite) reste à établir à partir des commandes et de la pose mesurée; ne pas modifier de seuil avant cette analyse.

Le checkpoint garde last_return.confirmed=false et cause=landing_outside_H. L’exécuteur a marqué la mission recovery_required. Il ne faut ni supprimer le verrou ni relancer directement le lanceur. La procédure administrateur de récupération SITL doit confirmer que l’ancienne instance est absente, puis démarrer une nouvelle session au H avec le prévol normal.

## Ce qui fonctionne et ce qui reste à vérifier

### Observé en vol et dans AppDrone

- La reprise du checkpoint a gardé le même ID de mission et a repris des clés stables non photographiées.
- Trois sorties consécutives ont pris 29 photos de points distincts puis sont revenues au H; erreurs de retour : 0,0183 m, 0,0215 m et 0,0193 m.
- La sortie suivante s’est enchaînée automatiquement sous le même ID. Les 2 images de cette sortie ont été validées avant la demande d’arrêt.
- Le contrôleur a reçu la demande d’arrêt; la sortie suivante n’a pas été lancée après l’export.
- Capture navigateur 14-run32-import-galerie-appdrone.png : les 10 photos du run 32 sont visibles dans la galerie.
- Capture navigateur 15-run33-suivi-live-appdrone.png : l’administrateur voit 345/1 628 photos validées et la phase Retour au H pendant le vol.
- Capture 17-campagne-pause-resultat-run34.png : après rechargement, l’écran affiche « Inventaire Saada indisponible ». Le GET de l’API de mission a répondu 200 et a importé 2 photos, mais la cause de l’écran vide n’a pas été isolée. À la reprise, contrôler le contenu de la réponse /api/saada/tree et l’état de la galerie.

### Corrections déjà livrées et preuve

- scripts/navigation/path_follower.py réduit la file du flux de pose dynamique Gazebo afin d’éviter de suivre des poses mises en attente. Les limites de fraîcheur et de synchronisation sont conservées. Les tests ciblés navigation ont donné 26 réussites.
- backend/app/simulator.py considère l’export csv_only comme terminal lorsqu’il est effectivement clos; les photos ne dépendent pas de la vidéo continue.
- scripts/appdrone_executor.py autorise la reprise après atterrissage hors H seulement avec les vérifications SITL explicites et les preuves de terminal requises. Tests ciblés : 12 réussites.
- scripts/analysis/validate_inspection_run.py valide la couverture d’une sortie à partir de ses clés sélectionnées et respecte record_raw_camera=false. Tests ciblés : 3 réussites.
- Le profil des nouveaux runs reste inspection/fluide, 1280×720, cadence 4 Hz, mêmes champs optiques, raw camera désactivée. Le checkpoint conserve la migration documentée de 8 vers 4 Hz et la sauvegarde d’origine. Les profils des runs 31 à 34 concordent avec le profil courant.
- Aucun seuil de sécurité, poids YOLO, modèle YOLO ou seuil de prédiction n’a été changé. Le fine-tuning reste pour plus tard.

Les sorties 31 à 33 ne montrent plus l’erreur de bracket PX4 qui avait conduit à l’atterrissage à 77 m du H au run 29. Elles ont utilisé la transformation synchronisée sans réinitialiser la cible physique. Le run 34 a toutefois révélé un nouveau défaut de retour après demande coopérative; les correctifs de synchronisation ne prouvent donc pas le retour fiable dans tous les cas.

Une vérification Playwright de surveillance a été interrompue avant son assertion finale, car elle attendait une ancienne capture déjà archivée. Elle n’a lancé aucune mission. Le test n’est pas déclaré réussi. Les trois tests de code cités plus haut ont réellement réussi.

## Limite de 600 secondes et batterie

Le lancement actuel avait SAADA_TEST_MODE=0, SORTIE_MAX_POINTS vide et aucune limite de sorties. La limite 600 s est un budget du planificateur : il estime les trajets collision-vérifiés, ajoute une marge de préparation et réserve un retour. Elle a sélectionné 7 points au run 34 (estimation 389,8 s); ce n’est pas elle qui a engagé le retour. Le contrôleur a reçu une demande d’arrêt à 67 % de batterie.

Les runs complets récents ont eux aussi terminé leurs points de sortie à 66–67 %, bien au-dessus de 15 %. Le budget de 600 s agit donc comme une limite de découpage des sorties et la campagne fait un retour avant le seuil de batterie quand les points sélectionnés sont terminés. Les données disponibles ne justifient pas d’augmenter ce budget : il manque une comparaison fiable entre énergie consommée, durée réelle, réserve du trajet de retour et estimation de navigation. Garder le seuil 15 % et les garde-fous inchangés jusqu’à cette mesure.

## Cadence et durée restante

Pour estimer la cadence complète, j’ai comparé les débuts des runs réussis 31, 32 et 33 :

- run 31 à run 32 : 543 s pour 10 nouvelles captures;
- run 32 à run 33 : 525 s pour 10;
- run 33 à run 34 : 635 s pour 9.

Ces intervalles incluent la préparation de la session suivante et reflètent donc le fonctionnement réel avec le retour, la fermeture/export puis le redémarrage SITL et la remise à niveau simulée. La fourchette observée est de **52,5 à 70,6 secondes par point**. Pour 1 281 points restants, cela donne environ **18,7 à 25,1 heures**, à condition que les nouvelles sorties gardent le même rythme et qu’aucun blocage n’allonge la campagne. Ce n’est pas un engagement de durée.

Le temps de correction du retour hors H ne peut pas être mesuré avant d’avoir isolé l’expiration du waypoint. Prévoir à titre de planification **2 à 4 heures** pour analyser les commandes, reproduire une sortie courte, corriger et confirmer le retour; cette fourchette ne couvre pas une campagne complète et peut augmenter si l’échec n’est pas reproductible.

## Prochaines étapes

1. Garder la mission en recovery_required et le stop.request présent. Vérifier, à la reprise, qu’aucun processus Gazebo/PX4 ou lanceur n’existe; passer par la vérification de récupération SITL de l’administrateur. Ne pas forcer le retour ancien comme réussi.
2. Diagnostiquer le waypoint de retour du run 34 autour de navigation.log:327-448 : cible demandée, pose, erreur, durée et événements d’obstacle jusqu’à waypoint_timeout. Reproduire d’abord sur un court essai de retour, en conservant tous les seuils.
3. Corriger seulement après cause démontrée, puis valider un vol court avec capture et retour à moins de 0,5 m du H.
4. Rendre fiable le rafraîchissement de l’inventaire Saada dans AppDrone et vérifier visuellement l’import des deux photos du run 34 après récupération.
5. Cette instruction historique de reprise au checkpoint 347/1 628 est remplacée par la vérification au 22 novembre : checkpoint 368/1 628; corriger le scanner de processus, vérifier la récupération hors H, puis reprendre au prochain point non photographié. Ne déclarer la résidence complète qu’à 1 628/1 628 ou avec les indisponibilités explicites.

L’espace libre relevé après compression du disque virtuel est de 571 Go. Les runs enregistrent les flux nécessaires au diagnostic; le profil record_raw_camera=false évite le flux vidéo continu tout en conservant les images de capture, sidecars, ULog, journaux et checkpoint.


## État vérifié — 27 novembre 2026

### Couverture et vols

La mission complète `c880868e-7eb0-4d77-8a2b-c7fb931100ed` a **812 points distincts photographiés sur 1 628 (49,88 %)**, avec **816 points restants**. Le checkpoint contient 820 observations; toutes les images et sidecars référencés existent et leurs empreintes sont conformes. Le nombre de photos ne remplace pas le nombre de points uniques.

Le run `full_inspection_20261127_134353_28992` a ajouté 55 points, terminé son lot, puis confirmé atterrissage/désarmement à **0,015003 m du H**; export `csv_only` terminé. Une sortie suivante a démarré automatiquement sous le même ID et a repris une clé non photographiée. Le run `full_inspection_20261127_140126_44731` a ajouté 57 photos valides, puis l’arrêt coopératif a déclenché le retour à **65 %**. La recherche d’une trajectoire de retour a échoué (`search deadline after 992 nodes`), le contrôleur a basculé en `AUTO.LAND`, et le contact/désarmement ont été confirmés à **63,284582 m du H**. L’export est terminé, mais ce retour est un échec; la mission est `recovery_required`. La campagne entière n’est pas terminée.

### Corrections et validations

- Deux échecs d’installation avant décollage ont été rendus réessayables uniquement avec les vérifications de démarrage sûr; le test ciblé de reprise a réussi 12/12.
- L’accès en écriture des runs/configs pour UID 1000 et la détection GPU depuis le conteneur simulateur sont corrigés. Dans le run 134353, Gazebo a réellement sélectionné D3D12 sur RTX 4060 et YOLO `cuda:0`.
- Playwright a réussi le parcours administrateur de reprise jusqu’à la première nouvelle photo durable; capture : `docs/validation/saada_campaign_20261127_resume/05-reprise-premiere-photo-validee.png`. Cela valide le démarrage navigateur, le statut et la persistance de la photo, pas l’affichage complet d’un vol en direct. Le retour réussi du run 134353 est prouvé par les journaux, mais pas suivi jusqu’à son écran d’import par cette assertion E2E.
- Le stop coopératif service-à-service a été accepté et persisté. Il a interrompu la campagne comme demandé, mais le retour a échoué sur la recherche géométrique. Aucun seuil de sécurité n’a été réduit.

### Blocage et suite

Le premier point à corriger est l’expiration du planificateur de retour à 992 nœuds, observée dans `rosbags/full_inspection_20261127_140126_44731/navigation.log:3018`. L’atterrissage hors H est conservé comme échec, non comme retour. L’exécuteur est arrêté; `stop.request` reste présent; `uas_sim` est inactif sans PX4/Gazebo/contrôleur, tandis que l’API, le frontend et la base restent actifs. À la reprise : vérifier ces conditions, diagnostiquer le corridor de retour et le délai de recherche, corriger sans affaiblir les garde-fous, puis refaire un retour court avant d’autoriser la prochaine sortie. Le fine-tuning YOLO demeure hors périmètre actuel. Détails et commandes dans `docs/validation/PAUSE_SAADA.md`.

## État vérifié — 28 novembre 2026 : campagne Saada complète

Cette section remplace les compteurs et états opérationnels antérieurs.

### Résultat

Mission `c880868e-7eb0-4d77-8a2b-c7fb931100ed` : **1 628 / 1 628 points photo validés (100 %)**, 0 restant, 0 échec, 0 vue déclarée indisponible ; 1 750 observations (preuves image + sidecar vérifiées par empreinte, fonction exécuteur `_checkpoint_proofs_valid` : 1628/1628). 16 bâtiments, 64 façades complètes. État `finished` côté exécuteur et AppDrone.

| Bâtiment | FAC1 | FAC2 | FAC3 | FAC4 | Total |
|---|---|---|---|---|---|
| B01 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B02 | 27/27 | 18/18 | 27/27 | 18/18 | 90/90 |
| B03 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B04 | 36/36 | 24/24 | 36/36 | 24/24 | 120/120 |
| B05 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B06 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B07 | 27/27 | 18/18 | 27/27 | 18/18 | 90/90 |
| B08 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B09 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B10 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B11 | 32/32 | 28/28 | 32/32 | 28/28 | 120/120 |
| B12 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B13 | 27/27 | 21/21 | 27/27 | 21/21 | 96/96 |
| B14 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B15 | 32/32 | 28/28 | 32/32 | 28/28 | 120/120 |
| B16 | 27/27 | 21/21 | 27/27 | 21/21 | 96/96 |

### Sorties 27–28 novembre (après corrections)

| Run | Nouveaux points | Cumul | Premier point repris | Motif du retour / batterie | Atterrissage / désarmement |
|---|---:|---|---|---|---|
| 202921_51949 | 0 (113 déjà validés, checkpoint dégradé) | 812 | — | `frame_sync_invalid` à 24 % (surcharge hôte causée par mes tests) | hors H 32,8 m / oui |
| 205752_107339 | 123 | 935 | B12/FAC1/E00/0.8125 | batterie 27,0 % ≤ 27,1 % | H 0,038 m / oui |
| 212207_117825 | 72 | 1 007 | B16/FAC2/E02 → B11/FAC3/E00 | batterie 25,0 % ≤ 25,6 % | H 0,025 m / oui |
| 214901_127954 | 43 | 1 050 | B11/FAC3/E00/0.9375 | sortie de plancher non récupérée (dérive hauteur PX4) | hors H 68,7 m / oui |
| 220649_158553 | 124 | 1 174 | B11/FAC1/E00/0.0625 | batterie 22,0 % ≤ 22,6 % (plancher récupéré en 3 s) | H 0,028 m / oui |
| 223143_169175 | 106 | 1 280 | B07/FAC1/E00/0.0556 | batterie 23,0 % ≤ 26,0 % | H 0,020 m / oui |
| 225612_179001 | 86 | 1 366 | B06/FAC1/E00/0.0625 | batterie 26,0 % ≤ 26,0 % | H 0,024 m / oui |
| 231953, 232149, 232333 | 0 | 1 366 | — | PX4 « gz_bridge timed out waiting for clock » ×3 (reprise auto 2/2 puis arrêt) | jamais armé, au sol sur H |
| 232932_221489 | 131 | 1 497 | — | batterie 24,0 % ; `frame_sync_invalid` au retour (swap épuisé) | hors H 25,2 m / oui |
| 20261128_011237_39618 | 131 | **1 628** | B10/FAC1/E00/0.0625 | tous les points terminés (batterie 26 %) | H 0,064 m / oui |

La recharge simulée et la reprise automatique au premier point sans photo valide ont été observées entre toutes les sorties réussies consécutives (205752→212207, 220649→223143→225612). Chaque photo est écrite dans le checkpoint pendant le vol (compteur vérifié en vol).

### Causes établies et corrections

1. **Recherche du retour (prévol 191852)** : plafond de 25 000 nœuds atteint avec frontière ouverte (pas épuisée). `safety/trajectory.py` : résultat structuré (found/exhausted/node_cap/deadline), budget de retour borné (200 000 nœuds), même planificateur au prévol et en vol. Rejeu : route trouvée (46 310 nœuds, 4 s, 7 segments contrôlés).
2. **Retour en vol (140126, 63 m)** : A* trop lent sur la carte vivante → repli historique contrôlé à la marge nominale → drone 1 mm dans l’enveloppe d’un toit → AUTO.LAND. `safety/obstacles.py` : élagage exact des voxels inclus dans un volume statique (décisions identiques testées, A* ~5× plus rapide) ; repli à marge de retour d’abord ; sortie d’enveloppe peu profonde vérifiée (`safety/recovery.py`).
3. **Plancher geofence** (214901) : l’estimation de hauteur PX4 (GPS) dérive de ±1,3 m ; l’évasion verticale visait seulement +0,55 m. Cible portée à plancher +1 m (mêmes contrôles) ; récupérée en 3 s ensuite.
4. **PX4 « timed out waiting for clock »** : gz_bridge n’attend que 10 s l’horloge après le spawn de la caméra de profondeur. Correctif idempotent (`patch_px4_workqueue_diagnostics.py`) : 120 s ; plus aucun échec ensuite. Une sortie non armée prouvée au sol est relancée automatiquement (≤ 2).
5. **Mémoire hôte** : le serveur Gazebo croît d’environ 300–430 MB/min (déjà présent le 26 nov.) ; en fin de sorties longues le swap s’épuisait pendant le retour (32,8 m et 25,2 m hors H). Retour anticipé quand mémoire disponible + swap < 2,5 Go (`host_memory_reserve`, compté comme retour planifié). La cause interne de la croissance Gazebo n’est pas identifiée (capture nuage de points et GPS écartées par mesure).
6. **Statuts** : run jamais armé → `return_result=not_attempted` ; retour planifié (batterie, budget, mémoire, points terminés) avec atterrissage H ≤ 0,5 m et désarmement → `succeeded` ; motif de prévol exact.
7. **Exécuteur** : faux négatifs de vivacité (lecture /proc vide) → mission relabellisée pendant un vol ; vivacité robuste + réadoption. Service systemd `appdrone-executor` : ajout `KillMode=process` (un redémarrage ne tue plus une campagne).
8. **Découpage** : estimation ×1,9 trop haute ; sorties ~155 points, arrêtées par la réserve batterie (22–27 %) ; réserve de retour live depuis la position.

### Incidents causés pendant la session (réparés)

- Le nettoyage a retiré `environment.glb`, que la revalidation hache : checkpoint réduit à 143 au début du run 202921. GLB recréés en liens physiques (85 runs, empreinte enregistrée vérifiée), checkpoint 812 restauré depuis sauvegarde automatique ; aucune photo perdue.
- Tests navigateur/backend lancés pendant un vol : surcharge (Chrome headless ~400 % CPU) et atterrissage hors H (202921). L’observateur Playwright interroge désormais l’API page fermée.

### Après redémarrage de la machine (28 nov.)

Docker Desktop a démarré les conteneurs avant que les dossiers WSL soient disponibles : montages vides (secret exécuteur, rosbags) → AppDrone « exécuteur hors ligne ». Correction : `cd AppDrone && docker compose up -d --no-deps --force-recreate api simulator-files`. Ce cas se reproduira à chaque redémarrage tant qu’une étape de démarrage ne recrée pas ces conteneurs.

Preuves : `docs/validation/saada_campaign_20261127_soir/` (journaux Playwright, captures, `sorties.jsonl`), `NOTE_TRAVAIL_20261127.md`, `NETTOYAGE_ROSBAGS_20261127.md`.

## Audit de l’application — 28 novembre 2026

Essais navigateur Playwright (formulaires et boutons visibles), sur la pile isolée `residia-e2e` (ports 8081/8001, base séparée, `FRONTEND_URL` isolé) pour les écritures, et sur l’application réelle (8080) pour les parcours Saada. `SMTP_HOST` est vide : aucun courriel réel n’est envoyé (les envois sont enregistrés `SMTP_NOT_CONFIGURED`). Preuves : `docs/validation/saada_app_audit_20261128/` et `saada_campaign_20261127_soir/`.

| Fonctionnalité | Test effectué | Résultat | Erreur corrigée | Preuve | Limite restante |
|---|---|---|---|---|---|
| Connexion / déconnexion / session | Formulaire visible, 4 comptes (admin, 2 clients, technicien), déconnexion | OK | Specs : boutons de rôle supprimés → formulaire | `application.spec.ts`, `business-v2.spec.ts` | Limite 10 connexions/15 min par compte : lancer les suites par lots |
| Espace client et technicien | Connexion client/technicien desktop et mobile | OK après correction | **Écran blanc après connexion (React #130)** : entrée de menu `reopens` sans icône (`Layout.tsx`) | `client-crash-probe.spec.ts` | — |
| Utilisateurs | Création technicien, modification, désactivation, connexion refusée côté serveur, réactivation | OK | — | `accounts-apartments.spec.ts` | — |
| Achat → activation → signalement photo → intervention → clôture | Parcours complet navigateur | OK | Environnement : liens d’activation pointaient vers 8080 | `application.spec.ts` | — |
| Résidences / bâtiments / zones / appartements | 18 pages admin sans erreur ; création/modification/suppression d’une résidence ; formulaire vide refusé ; double clic = 1 enregistrement | OK | — | `page-titles-probe`, `forms-notifications.spec.ts` | — |
| Client multi-appartements | Association de 2 appartements Saada (B02, B05) ; le client voit exactement ces 2 ; dissociation effective | OK | — | `accounts-apartments.spec.ts` | — |
| Droits côté serveur | Matrice API : admin, 2 clients, technicien, anonyme ; accès direct aux fiches, PDF de rapports, photos Saada | Aucune fuite | — | `e2e/access_matrix.py` | `/saada/tree` et `/action-center` filtrés par rôle (vérifié) |
| Inspections (listes par rôle) | `/app/inspections` client et technicien | OK après correction | **Client/technicien recevaient la page Saada admin vide** ; inspections manuelles admin déplacées vers « Inspections terrain » | `role-inspections-probe.spec.ts` | — |
| Planification Saada (résidence, bâtiment, appartement) | Sélection, calcul du plan, avis de portée réelle « Appartement à confirmer » | OK après correction | **Plan appartement B03-E01 en échec** : pas de connecteur de départ à la marge de retour (couloir étroit) → recherche élargie (≤ 8 cellules) et repli à la marge d’inspection | `saada-ui-flows.spec.ts` (`01-plan-appartements.png`) | — |
| Lancement / double clic / vols concurrents | Double clic : 1 seule requête ; 2e mission mise en file, jamais en vol simultané, annulable avant décollage | OK | Libellé « Annulée avant décollage » (au lieu de « Mission terminée ») | `saada-ui-flows.spec.ts` | Le 2e lancement est accepté en file (pas refusé) |
| Arrêt demandé | Bouton visible + confirmation ; retour au H 0,039 m, désarmé, 9 photos conservées | OK | Approche H bloquée en centrage par la dérive verticale PX4 → critère de stabilité accepte un drone centré légèrement bas | `saada-stop-active.spec.ts` (`02`, `03`) | Validé en test unitaire, à revoir au prochain vol |
| Exécuteur indisponible | Service arrêté : message « hors ligne », calcul de plan désactivé | OK | Après redémarrage machine : montages Docker vides → recréer `api` et `simulator-files` | `executor-offline.spec.ts` (`04`) | Recréation manuelle tant qu’aucune étape de démarrage ne le fait |
| Vue 3D / télémétrie | Position réelle et âge de la mesure pendant un vol | OK | — | `02-vol-suivi-3d.png` | Marqueur drone petit au zoom initial |
| Historique / progression / galerie / photo | 1 750 photos de campagne | OK après correction | **Galerie chargeait toutes les photos → `ERR_INSUFFICIENT_RESOURCES`, panneau de reprise absent** : chargement à la visibilité + pagination par 60 | `saada-outside-h-probe.spec.ts` | — |
| Reprise après atterrissage hors H / échec de démarrage | Actions visibles et vérifications serveur | OK | Bouton « Réessayer après échec avant armement » ; statuts « Aucun décollage » | `saada-campaign-sorties.spec.ts` | — |
| Anomalies | Affichage des candidats YOLO, photo, mission/run, lien inspection, attribution | OK | — | `anomalies-probe.spec.ts` (`05`) | Toutes « Appartement à confirmer » (pas de limites de logement) ; qualité YOLO hors périmètre |
| Rapports | Prévisualisation/publication PDF au client concerné, téléchargement | OK | — | `application.spec.ts` | Pas d’envoi de rapport par email dans l’application (rien à rediriger vers un destinataire de test) |
| Rendez-vous / techniciens / interventions | Rendez-vous confirmé, note privée, reprise client motivée, technicien zone commune | OK | — | `business-v2.spec.ts` | — |
| Notifications / journal | Liste, « Tout marquer comme lu » (29 → 0) ; journal sans erreur | OK | — | `forms-notifications.spec.ts` | — |
| Tests unitaires/API | Backend 48/53, simulateur navigation 293/298, analyse 31/32 | 5+5+1 échecs **antérieurs** (vérifiés sans mes changements) | — | — | Ces échecs anciens restent à traiter |

Le fine-tuning et la qualité YOLO restent hors périmètre ; une détection non résolue ne bloque plus la validation d’une sortie (run 011237 : 131/131 points, candidat non résolu).

## Correction — 28 novembre 2026 : 44 points sans preuve valide

L’affirmation « 1 628 / 1 628 points avec preuves valides » des sections précédentes est inexacte. Le checkpoint compte bien 1 628 clés dans `completed`, mais pour **44 points** la seule observation est listée dans `rejected_evidence` du même checkpoint :

- 36 points du run `full_inspection_20261125_165239_118789` : « exposure left the validated waypoint tolerance » (0,51 à 0,78 m) ;
- 8 points du run `full_inspection_20261120_190044_58549` : « stable coverage key mismatch ».

Répartition : B01/FAC1 E00–E03 (32), B01/FAC2 E03 (4), B05/FAC3 E00 (8). La vérification utilisée (`_checkpoint_proofs_valid`) contrôle l’existence et l’empreinte des fichiers, pas leur rejet ; elle ne détecte donc pas ce cas.

**Couverture réelle avec preuve valide : 1 584 / 1 628.** Le checkpoint n’a pas été modifié. Action nécessaire : retirer ces 44 clés de `completed` par une revalidation corrigée, puis les rephotographier par une sortie ciblée.

Les 1 584 photos valides sont regroupées dans `/home/amine/Project/DataSum` (une par point, `index.csv`, `metadata/`, `README.md` ; script : `Autonomous-Drone-Inspection/scripts/analysis/build_datasum.py`).

## Rectification — 28 novembre 2026 (audit) : 1 628 / 1 628 points avec preuve valide

La section « Correction : 44 points sans preuve valide » ci-dessus est **inexacte** et est remplacée par celle-ci. Les 44 photos listées dans `rejected_evidence` y ont été inscrites par d’anciennes vérifications : `commit()` ajoute les rejets de chaque sortie sans jamais les réévaluer. Le vérificateur actuel (`capture_evidence.verify_run`, tolérance de pose 0,3 m inchangée) les accepte toutes (36/36 et 8/8) ; leur erreur de pose est ≤ 0,204 m (médiane 0,094 m). L’ancien rejet venait du calcul de la position attendue, qui appliquait deux fois la rotation optique de la caméra.

- Couverture avec preuve valide selon le vérificateur actuel : **1 628 / 1 628**.
- Le checkpoint n’a pas été modifié (empreinte `a8eb8d6d…` inchangée).
- Correction du code : la revalidation remplace désormais `rejected_evidence` par le verdict courant et conserve les anciens dans `rejected_evidence_history` (vérifié sur une copie : 1 628 points, 0 rejet courant, 44 en historique, rien retiré).
- `DataSum` contient 1 628 photos ; les 44 sont signalées dans la colonne `checkpoint_history` de `index.csv`.

Détails : `AUDIT_GLOBAL_20261128.md`.
