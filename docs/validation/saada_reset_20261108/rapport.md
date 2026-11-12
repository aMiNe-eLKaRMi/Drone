# Analyse et correction du reset PX4 — Saada, 8 novembre 2026

## Conclusion

L’arrêt `estimator_reset_during_armed_epoch` du run `183941_56171` était un faux positif du détecteur de discontinuité d’attitude. PX4 avait bien effectué un petit reset de cap annoncé, mais le contrôleur exigeait une discontinuité d’attitude brute inférieure à 0,03 rad. La rotation physique normale entre deux échantillons et le reset combinés dépassaient cette limite. Le détecteur ne compensait pas le mouvement attendu à partir des vitesses angulaires.

Le classificateur a été corrigé : il prédit l’attitude continue à partir des vitesses gyro, isole la correction de cap annoncée, vérifie la continuité d’inclinaison, de position et de vitesse, puis ne corrige que le biais de cap. Il ne change pas la transformation de position ENU. Un reset de position ambigu ou une mesure invalide conserve le repli fermé existant.

Le vol court a ensuite franchi ce reset et réalisé deux captures. Il n’a **pas** satisfait le critère de réussite : à 171,252 s, le contrôle de validité a observé un résidu de transformation de 0,752789 m, au-delà de la limite existante de 0,75 m, et a déclenché le repli LAND. L’atterrissage sur H est confirmé à 0,0796 m horizontal, mais la mission est en échec. Aucune campagne complète ni deuxième sortie n’a été lancée.

## 1. Condition exacte de l’arrêt initial

Dans le run demandé `rosbags/full_inspection_20261108_183941_56171/`, l’odométrie MAVLink avec timestamp d’acquisition 74,480 s a été reçue pendant OFFBOARD et armé. Le compteur agrégé est passé de 11 à 12. L’intervalle entre paquets traités était de 0,096 s. Le pas de position après compensation de vitesse était 0,018489 m et le saut de vitesse 0,023337 m/s, tous deux dans les tolérances. L’écart d’attitude brut était 0,039945 rad, supérieur à la limite de 0,03 rad de l’ancien détecteur. C’est exactement la clause `attitude_jump<=.03` dans `source_snapshot/scripts/navigation/frame_sync.py:216-218`; son faux verdict mémorisait l’erreur dans `FrameSynchronizer.estimator_reset()` (`:87-93`). Le callback `source_snapshot/scripts/navigation/path_follower.py:306-315` appelait alors `estimator_reset(...retain_fixed_reference=False)`. À 74,544 s de simulation (message de diagnostic reçu dans le sac à 74,556 s), `NavigationSetpointPublisher` a transmis l’invalidation au contrôle et LAND a été engagé.

Le rejeu des paquets MAVLink bruts retrouve le premier compteur 12 à l’acquisition 74,416 s, réception de sac 74,432 s, après 0,032 s depuis le paquet précédent, avec attitude brute 0,040245 rad. Il ne s’agit donc pas d’un paquet réordonné. Les horodatages PX4/MAVLink et les temps de réception sont distincts et sont conservés dans les nouvelles données de diagnostic.

Dans le ULog `rosbags/full_inspection_20261108_183941_56171/px4/18_40_48.ulg`, au temps PX4 74,424 s, `heading_reset_counter` passe de 1 à 2 et `delta_heading` vaut −0,0403767 rad (−2,313°). Les compteurs XY, Z, VXY et VZ ne changent pas à cet événement. Les flags montrent l’alignement magnétique en vol qui devient actif; le code EKF2 de cette version (`src/modules/ekf2/EKF/mag_control.cpp`, `checkHaglYawResetReq` / `resetMagStates`) demande cet alignement en vol après dépassement de 1,5 m de hauteur au-dessus du terrain. C’est un reset réel de cap annoncé par l’estimateur, pas un reset d’origine de position.

## 2. Traitement du reset et preuves du nouveau vol

Le nouveau détecteur de `scripts/navigation/frame_sync.py` ignore les paquets dont l’acquisition est dupliquée ou désordonnée, prédit le quaternion à partir de la moyenne des vitesses angulaires précédentes et actuelles, puis compare la mesure à cette prédiction. Pour le vol court, il a classé le changement à 73,828 s comme `announced_heading_alignment` : compteur 1→2, intervalle 0,032 s, pas de position 0,005879 m, saut vitesse 0,005655 m/s, variation d’inclinaison 0,0000133 rad et correction cap ENU +0,0116975 rad. La correction PX4 correspondante est −0,0117051 rad en NED. La transformation XYZ/yaw géométrique est restée inchangée; seul `heading_correction_rad` est passé de 0,00183761 à 0,01353510 rad. Le ULog du run `185917_61442` confirme exactement le compteur et la correction. L’écart d’environ 0,00043° est compatible avec l’intégration gyro discrète et la quantification des messages.

Le détecteur de cap ne masque pas tous les changements : les positions gardent les limites de fraîcheur, d’ordre et d’écart d’acquisition, le résidu spatial reste limité à 0,75 m et l’erreur de cap résiduelle à 0,35 rad. Tout reset non classé comme petit reset de cap annoncé invalide la transformation avec la cause détaillée.

## 3. Initialisation au sol

Avant l’armement, le nœud attend jusqu’à 45 s un historique d’au moins 2 s avec mesures physiques et PX4 appariées, données fraîches, mouvement physique inférieur à 0,03 m et dispersion de translation inférieure à 0,15 m (dispersion cap limitée à 0,03 rad). Il verrouille la médiane de la transformation; en l’absence de fenêtre stable, il refuse l’armement. Le mode navigation vérité ne lance plus l’armement forcé `px4-commander arm -f`. Les seuils de vol, captures et géofence ne sont pas relâchés.

## 4. Second arrêt du vol court

Run : `rosbags/full_inspection_20261108_185917_61442/`, sortie simulée courte `SPEED=1`.

- Temps simulation moyen : 0,99934 × demandé.
- Échantillons de conversion armés : 2031; décalage maximal des paires : 0,028 s; âge acquisition maximal : 0,056 s.
- Écart maximal avant invalidation : 0,743677 m.
- À 171,252 s, le dernier couple disponible a des âges d’acquisition de −0,008 s (Gazebo physique, légère anticipation) et +0,020 s (PX4), frais de réception respectivement 0,011 et 0,036 s. La paire reste synchronisée dans la limite de 0,1 s.
- Résidu de translation mesuré : 0,752789 m; erreur de cap : 0,016779 rad. Cause enregistrée : `frame_discontinuity_or_drift:translation=0.752789 yaw=0.016779`.
- Le compteur de reset est resté à 12; le ULog n’a aucun changement de compteur à proximité de 171,252 s. Il confirme donc que cet arrêt n’est pas un nouveau reset PX4. Les données prouvent un écart réel entre poses Gazebo et PX4 au-delà du contrôle conservateur, mais n’établissent pas son déclencheur (dérive de position estimée, glissement de fusion, ou autre désaccord temporel résiduel).
- Deux images existent : `inspection_frames/initial_0000_1.jpg` et `initial_0001_1.jpg`, avec leurs sidecars JSON. La télémétrie de run compte deux résultats de capture et deux inférences.
- LAND a terminé sur H à 0,079623 m horizontal et 0,000487 m vertical du centre. C’est une récupération réussie, pas une mission terminée.

Le `run_status.json` archivé indique `mission=navigation_failed`, `exit_code=1`, mais son `stop_reason` contient le motif initial de retour (`all_inspection_waypoints_and_revisits_completed`) et masque l’échec ultérieur. Le journal et `/navigation/frame_diagnostics` contiennent la cause réelle. La logique a été corrigée pour conserver séparément le motif initial de retour et le premier échec de navigation, et pour interdire l’enchaînement d’une sortie de campagne après un échec même si le retour H est confirmé. L’original archivé n’a pas été réécrit; voir `flight_short_1_status_corrected.json`.

## 5. Fichiers et vérifications

Code de cette étape :

- `scripts/navigation/frame_sync.py` : classification temporelle du reset et correction cap isolée de la géométrie.
- `scripts/navigation/path_follower.py` : diagnostic avant/après reset, fenêtre stable au sol, refus d’armement forcé en navigation vérité.
- `scripts/navigation/navigation_frames.py`, `scripts/navigation/tf_bridge_node.py` : axes ENU communs et conversion du cap séparée de la translation.
- `scripts/navigation/safety/ros_guard.py` : conserve la cause du premier échec de navigation.
- `scripts/analysis/audit_estimator_reset.py` : lecture auditée des compteurs natifs ULog, avec corrections associées uniquement lors d’un changement de compteur.
- `scripts/analysis/write_run_status.py`, `scripts/navigation/saada_sorties.py` : rapport final exact et blocage de la campagne après échec de navigation.
- `tests/navigation/test_reset_heading.py`, `tests/navigation/fixtures/saada_183941_reset.json`, `tests/navigation/test_reset_run_outcome.py` : tests ciblés du reset archivé, reset de cap, changement d’origine non pris en charge, stabilité sol et conservation de l’échec.

Vérifications : `py_compile` et `git diff --check` réussis. Les journaux de tests précédents de cette correction (`tests_final.log`) indiquent 100 réussis, 1 ignoré; ils précèdent le dernier test de compte rendu ajouté. Le lancement ultérieur de `pytest` dans le conteneur n’a pas testé ces fichiers : le conteneur expose un checkout ancien séparé et le chemin local n’y est pas monté. Aucun résultat de test plus récent n’est revendiqué ici.

## 6. Résultat et suite nécessaire

Le critère demandé (décollage stabilisé, deux photos, retour H <0,5 m) a été observé dans un run, mais la mission a déclenché un fallback LAND sur un écart de repère supérieur à la limite avant de pouvoir être acceptée comme sortie complète. La campagne Saada complète et l’enchaînement de deux sorties n’ont pas été exécutés. Je recommande de garder le seuil de 0,75 m et de ne pas relancer la campagne avant d’instrumenter un prochain vol court autour du premier franchissement : résidu signé XYZ échantillon par échantillon, poses interpolées à un timestamp commun, qualité et innovations EKF/GPS/baromètre/magnétomètre, vitesses et biais, flags de fusion, ainsi que les messages `vehicle_local_position` natifs et leurs compteurs/corrections. Cela permettra de trancher entre dérive d’estimation PX4 et incohérence restante de correspondance Gazebo↔PX4 sans neutraliser la sécurité.

Les captures du vol court et les fichiers originaux du run sont conservés. Au contrôle final, `coverage_checkpoint.json` de la campagne `d72376fbab3ef62a` ne correspondait plus au hash initial pris à 18:47. Son horodatage est 23:18 et il contient un run `231336_1549`, postérieur au vol court analysé, avec une cause de frame drift et un atterrissage hors H. Ce checkpoint n’a pas été réécrit par cette investigation; son changement indique qu’un autre processus a poursuivi la campagne après la prise du hash. Je l’ai laissé intact. Le checkpoint `29a4f178bba1796f` reste identique au hash initial. La campagne ne peut pas être considérée comme validée; le nouveau run détecté doit être audité séparément avant toute autre sortie.
