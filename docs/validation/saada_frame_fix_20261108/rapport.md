# Correction temporelle Saada — 8 novembre 2026

## Statut

**Correction temporelle vérifiée ; stabilité en vol non validée. La campagne complète et la deuxième sortie n’ont pas été lancées.**

Correction appliquée et essais simulés exécutés. La validation de vol et l'autorisation technique de la campagne sont conditionnées aux résultats ci-dessous ; les tests unitaires et le rejeu ne constituent pas une validation en vol.

Les modifications présentes au début de l'intervention sont sauvegardées dans `baseline/` : copies des sept fichiers modifiés, patch et SHA-256. Les modifications utilisateur de `safety/obstacles.py` et `tests/navigation/test_safety.py` sont restées identiques octet pour octet. Les autres fichiers ont été modifiés de manière ciblée pour remplacer la conversion défectueuse et ses anciennes assertions. Aucun stash, reset, nettoyage Git, suppression de captures ou modification des profils/limites de vol n'a été effectué.

## Politique retenue

- La pose Gazebo native `Pose_V` est lue par `gazebo_pose_bridge.py`. Son **stamp d'acquisition englobant** est copié dans la pose ROS ; acquisition, réception monotone, réception simulée et publication sont enregistrées séparément. Un stamp nul ou désordonné est rejeté. Il n'est plus remplacé par l'heure de réception.
- Le binaire PX4 est vérifié en lockstep avant le démarrage : `GZBridge.cpp` est compilé avec `ENABLE_LOCKSTEP_SCHEDULER`, et son code alimente HRT depuis l'horloge Gazebo. MAVROS utilise donc `PASSTHROUGH` dans ce runtime SITL. Cette correspondance n'est pas généralisable à un autopilote matériel.
- Les poses physiques et PX4 passent par des buffers d'acquisition : âge maximal 0,5 s, décalage de paire maximal 0,1 s, réception limitée par le watchdog de pose existant. Les poses désordonnées, absentes, non finies ou quaternion invalide ne renouvellent pas la validité. Une avance bornée du stamp sur le callback `/clock` est explicitement mesurée et tolérée dans la même borne de 0,1 s, sans réhorodatage.
- La transformation rigide est calibrée au sol, avant armement, puis **figée pour toute la période armée**. La même politique s'applique au décollage, au suivi, à la récupération et au retour. Le mouvement du drone n'adapte plus la translation. La branche de recalage vivant et le recalage supplémentaire du retour ont été retirés de l'adaptateur.
- L'alignement initial du profil utilise aussi les temps d'acquisition communs, et non plus la proximité des callbacks de réception.
- `/clock` possède un groupe de callbacks indépendant dans le contrôleur. La construction d'une carte obstacle a son propre groupe ; son résultat est installé dans la boucle de contrôle. Les limites, filtrages et contrôles de collision existants sont conservés.
- En cas de transformation indisponible ou incohérente, le repli existant est invoqué avec la cause exacte. Un retour utilisant une transformation invalidée n'est pas tenté.

Axes : la navigation et MAVROS sont en ENU, Z positif vers le haut. Le calcul est `R(yaw_delta) * cible_odom + translation`, et le cap envoyé est `cap_odom + yaw_delta`. La conversion ENU→NED reste celle de MAVROS ; les comparaisons au ULog utilisent `(y,x,-z)` et les quaternions appropriés.

## Réinitialisations de l'estimateur

La télémétrie MAVLink ODOMETRY est observée sur `/uas1/mavlink_source`. Les compteurs et temps natifs sont lus selon le schéma common installé ; les paquets désordonnés ne peuvent annuler une notification de reset.

Un reset ambigu, un intervalle manquant, un saut de position ou une grande variation d'attitude provoque un repli ; aucune nouvelle translation n'est estimée pour le masquer. Un petit alignement de cap explicitement annoncé peut conserver la référence, uniquement avec deux paquets NED ordonnés espacés d'au plus 0,1 s, compteur incrémenté d'une unité, saut de position après compensation de vitesse ≤ 0,02 m, saut de vitesse ≤ 0,1 m/s et variation d'attitude ≤ 0,03 rad. Ce sont des bornes de continuité des mesures, pas des limites de vol relâchées. La transformation ne change pas dans ce cas.

Le reset réel du troisième essai a été rejoué : 11→12, intervalle 0,040 s, saut de position compensé 0,005919 m, vitesse 0,006085 m/s, attitude 0,013675 rad. Le ULog identifie un reset de cap de −0,013899 rad (−0,796°), sans reset XY/Z. `reset_policy_replay.log` conserve cette vérification. Les resets importants restent couverts par les tests de repli.

## Mesures avant/après et rejeu

Référence : `rosbags/full_inspection_20261108_162903_30737/`.

Le rejeu `scripts/analysis/replay_frame_policy.py` ouvre le bag en lecture seule. Sur la fenêtre sélectionnée, l'ancienne consigne passe de Z PX4 **2,231798 à −1,974082 m**, soit **−4,205880 m en 4,364 s**. L'écart par rapport aux 4,17 m du diagnostic vient des échantillons exacts retenus aux bornes.

Avec la référence rigide archivée, la même cible donne un Z constant **1,927831 m**, variation **0 m**. C'est un contre-factuel de conversion : aucune nouvelle trajectoire dynamique n'a été simulée par ce rejeu. Les **16 075 poses Gazebo brutes ont un stamp nul** ; aucune paire d'acquisition historique ne peut être certifiée rétroactivement. `replay.json` l'indique explicitement.

Après correction de l'horloge, cinq poses MAVROS des instants 60 à 80 s du premier essai ont été retrouvées exactement dans le ULog : erreur XYZ **0 m**, erreur de stamp **0 s**. Avant correction, le diagnostic trouvait jusqu'à environ **5,4 s** entre les mêmes valeurs PX4 et leurs temps ROS. Voir `clock_match_after.json` et `clock_probe_1.log` (mode PASSTHROUGH effectivement lu).

Les deux premiers vols ont confirmé une variation nulle de la consigne pour chaque cible fixe :

| Essai | Conversions armées auditées | Décalage de paire maximal | Âge d'acquisition maximal utilisé | Variation maximale pour cible fixe |
|---|---:|---:|---:|---:|
| 1 | 422 | 0,016 s | 0,040 s | 0 m |
| 2 | 1169 | 0,056 s | 0,432 s | 0 m |

Ces mesures ne rendent pas ces vols acceptables : ils ont échoué aux critères de mission.

## Essais réellement exécutés et premiers événements anormaux

Tous les essais ont été lancés via le véritable `scripts/run_full_inspection.sh`, `HEADLESS=1 MISSION_PROFILE=short SAADA_TEST_MODE=1 SORTIE_MAX_POINTS=2 SPEED=1`. Aucun changement des limites de vol n'a servi à faire passer un essai.

1. **`full_inspection_20261108_171644_38465`**, journal `flight_short_1.log` : zéro capture ; repli sur `physical:no_fresh_acquisition` ; atterrissage et désarmement confirmés, erreur H **0,155260 m**. La première divergence en stationnaire est une erreur physique croissante malgré la consigne locale fixe : la translation verticale observée passe d'environ 0,843 à 0,401 m, sans reset Z. Le ULog montre aussi une vitesse verticale estimée différente de la vérité physique. Cette estimation résiduelle n'a pas été compensée en déplaçant la consigne. Les alertes initiales d'acquisition avant armement sont enregistrées comme indisponibilité, pas prises pour un crash.
2. **`full_inspection_20261108_172540_41324`**, `flight_short_2.log` : stationnaire validé, première photo conservée (`inspection_frames/initial_0000_1.jpg` et son JSON), mais pas de point terminé/validé. Repli à **124,692 s ROS**, dernières acquisitions acceptées 124,152 et 124,140 s ; âges de réception 0,615 et 0,621 s. Les flux continuaient dans le bag (écarts Gazebo ≤ 0,244 s et PX4 ≤ 0,120 s dans cette fenêtre). Le contrôleur n'avait donc plus accepté de mesures alors que les producteurs en fournissaient. La source Humble `TimeSource` place `/clock` dans le groupe par défaut, partagé avec la carte lourde. Cette cause de blocage a été reproduite par test ROS, puis les groupes ont été séparés. LAND près du bâtiment : erreur H **4,876780 m** ; vol refusé.
3. **`full_inspection_20261108_174230_44618`**, `flight_short_3.log` : arrêt conservateur sur compteur ODOMETRY 11→12 à **72,272 s PX4**, puis atterrissage à **0,165299 m** du H, zéro capture. Le ULog révèle le petit reset de cap sans saut de position décrit plus haut. La politique a été précisée à partir de ces mesures ; ni saut de repère inconnu ni rebase vivant n'ont été autorisés.

4. **`full_inspection_20261108_175934_47035`**, `flight_short_4.log` : le petit reset de cap est traité sans changer la transformation. Aucun repli sur fraîcheur de paire n’est enregistré en vol. Le stationnaire ne satisfait pas la porte existante : à `1794160919.882`, vitesse physique 0,080 m/s mais distance 0,307 m ; à `1794160921.980`, vitesse 0,036 m/s et erreur 0,333 m, puis l’erreur augmente. À **101,044 s ROS**, `1794160940.369` mural, le résidu de transformation franchit 0,750242 m ; les deux acquisitions datent de **101,028 s**, soit un âge de seulement **16 ms**. L’atterrissage d’urgence est confirmé à **0,139385 m** du H, zéro capture. Ce n’est donc plus une preuve de retard ou de poursuite du setpoint : c’est une divergence résiduelle des mesures de position/estimation, avec consigne fixe.

Mesures du quatrième essai : **668 conversions armées**, décalage maximal de paire **16 ms**, âge maximal utilisé **44 ms**, variation de consigne pour cible fixe **0 m**, plus grand intervalle de publication **152 ms simulées / 156,3 ms murales**. La construction de carte a pris jusqu’à **300,5 ms** sans bloquer la publication durant cette durée. SPEED demandé 1, moyenne mesurée **0,999**. Voir `short_4_frames.json`.

### Diagnostic poursuivi après le quatrième échec

La consigne verticale vaut toujours **4,403293 m PX4**, pour une cible physique de **4,306186 m odom**. La translation verticale gelée est **0,097107 m** ; la translation observée sur acquisitions contemporaines atteint **0,793721 m** vers 100 s. La position physique publiée baisse, tandis que l’estimation locale reste proche de la consigne. À 100 s dans le ULog NED : `vz_est=-0,198808 m/s`, contre `vz_groundtruth=+0,038638 m/s`. Les compteurs XY=3 et Z=2 restent inchangés : **pas de reset de position pendant cette divergence**.

Les paramètres effectifs, extraits des messages P du ULog, sont conservés dans `short_4_px4_parameters.json` : **EKF2_HGT_REF=1 (GPS)**, BARO_CTRL=1, GPS_CTRL=7. La définition locale `module.yaml` confirme que l’estimation converge vers la source de hauteur choisie et que ce paramètre nécessite un redémarrage ; les extraits sont dans `height_parameter_definition.log` et `height_reference_runtime.log`.

Sur les échantillons 80 et 100 s, le baromètre suit au contraire la variation physique : altitude barométrique 4,446176→3,854605 m, hauteur physique 4,202951→3,615262 m, soit un décalage baro/physique d’environ **0,243→0,239 m**. Le biais barométrique estimé passe de **+0,277621 à −0,166021 m**. Le GPS conserve une incertitude verticale déclarée de 1,78 m. Ces mesures étayent une dérive de la solution verticale liée à la fusion/référence de hauteur, distincte de la conversion corrigée. Elles ne suffisent pas à attribuer chaque composante du biais de vitesse à un capteur unique. Les innovations, biais et sources sont conservés dans `short_4_estimator.json` et `short_4_height_sources.json` ; aucune modification de réglage EKF n’a été faite pour masquer cet échec.

À partir de cette comparaison des sources, un cinquième essai a été préparé avec **EKF2_HGT_REF=0 (baromètre)** au démarrage, en conservant tous les gains et limites. `prepare_px4_startup.py` crée un `px4_startup.sh` dans le dossier du run et insère le choix après les valeurs d’airframe, avant l’unique `ekf2 start`. Le firmware/cache original n’est pas modifié. Le cinquième lancement utilise cette copie pour Saada ; les autres cartes gardent leur démarrage existant. Après l’échec de cette comparaison, ce choix n’est **pas conservé par défaut** : il requiert désormais `SAADA_HEIGHT_REFERENCE=barometric` (ou `gps` pour comparaison) ; sans option, le démarrage firmware d’origine reste utilisé. Cette politique est inscrite dans la configuration effective. Le log du cinquième run confirme `EKF2_HGT_REF: curr: 1 -> new: 0` avant l’initialisation. Un simple `param set` en vol n’aurait pas respecté l’exigence de redémarrage. Avant une autre sortie, il faut poursuivre l’analyse de fusion avec les biais de hauteur et de vitesse estimée/vérité physique, puis refaire les deux photos et le retour H. Réintroduire le recalage vivant ou élargir les portes de décollage/capture ne résoudrait pas cette incohérence.

5. **`full_inspection_20261108_182300_50573`**, `flight_short_5.log` : essai comparatif avec référence barométrique appliquée avant EKF. La porte de décollage est franchie, puis la première translation est exécutée. Aucun point n’est photographié/validé. Dès `1794162326.116`, le waypoint a une erreur physique 1,753 m pendant l’approche ; à `1794162328.160`, l’erreur demeure 0,650 m malgré la convergence horizontale, puis atteint 0,910 m à `1794162332.180`, principalement en hauteur. À **87,412 s ROS**, résidu **0,756081 m**, acquisitions physiques/PX4 âgées de **16/32 ms**, puis LAND. Erreur au H **4,964133 m**, résultat refusé. La hauteur physique augmente ici alors que la cible et le Z PX4 restent fixes : **l’essai ne confirme pas que la sélection GPS était la cause unique** et ne justifie pas de garder un nouveau réglage par défaut.

Mesures du cinquième essai : **473 conversions armées**, décalage de paire maximal **28 ms**, âge maximal utilisé **48 ms**, plus grand intervalle de publication **156 ms simulées / 167,2 ms murales**, variation pour chaque cible fixe **0 m**, SPEED moyen **0,998**. Le ULog a été retrouvé exactement dans `build/px4_sitl_default/log/…` : avec un `-s` explicite, PX4 garde un autre répertoire de travail. L’échec initial de copie est conservé dans `px4_archive_initial.log`, puis le journal exact a été récupéré et haché dans `px4_archive.log`. L’archivage sait maintenant gérer les deux répertoires connus, en refusant tout choix de « dernier fichier » historique.

**Conclusion des essais :** le défaut de poursuite de consigne est supprimé et les horloges/paires sont instrumentées et contrôlées, mais la solution de position/vitesse PX4 diverge encore de la pose physique. Le choix de source verticale seul n’a pas suffi. À 86 s dans le cinquième ULog, vitesse verticale NED estimée +0,259304 m/s, vérité physique +0,015295 m/s ; positions Z −4,421443 et −5,402727 m. Les compteurs XY=3/Z=2 restent stables. `short_5_estimator.json` et `short_5_px4_parameters.json` conservent ces éléments et confirment HGT_REF=0. Aucun gain, bruit de capteur ou seuil de vol n’a été ajusté pour faire passer les vols ; le rejet de cohérence est conservé. La prochaine étape utile est un rejeu/diagnostic de l’estimateur à partir des IMU, GPS, baromètre, biais et timestamps natifs des ULogs, avec comparaison au ground truth, avant toute nouvelle modification de fusion. Ajouter directement une aide de position parfaite ou remettre le recalage vivant masquerait cette question plutôt que la résoudre.

Les repli et atterrissages des essais échoués ne sont pas assimilés à des retours de mission réussis. Le premier run a eu un retour dans le rayon H, le second un atterrissage extérieur : ce sont des résultats différents.

## Tests et traces

- Dernière série après conservation du ULog et retrait du défaut expérimental : **109 réussis, 1 ignoré**, `tests_final_validated.log`. Série avant le quatrième vol : **104 réussis, 1 ignoré**, `tests_reset_policy.log`. Série avant le cinquième : **106 réussis, 1 ignoré**, `tests_height_reference.log`, y compris insertion de la référence avant EKF et refus d’un agencement de démarrage firmware inconnu. Elle couvre retards, désordre, âge d'acquisition, horloge distincte de réception, cible fixe en mouvement, axes/cap, resets significatifs, petit reset de cap, paquet de reset retardé, repli, paramètres de lancement et logique de checkpoint.
- Le test ROS `test_simulation_clock.py` bloque volontairement le groupe par défaut ; l'horloge continue à progresser dans son groupe indépendant.
- Les anciens tests qui attendaient un recalage vivant ou le remplacement d'un stamp nul ont été remplacés par les nouvelles invariantes. Les journaux intermédiaires de tests, y compris leurs échecs de fixtures/assertions devenues obsolètes, sont conservés.
- Chaque nouveau run conserve un `source_snapshot/sha256.json`, les sources exécutées, son `clock_contract.log`, le bag avec `/navigation/frame_diagnostics`, `/navigation/gazebo_pose_timing`, les états, l'IMU, les consignes, les messages de synchronisation et MAVLink, ainsi que le ULog archivé dans `px4/` avant réutilisation du conteneur.
- La copie durable du ULog de référence est `reference_16_30_14.ulg`. Les scripts `audit_frame_diagnostics.py`, `archive_px4_log.py` et `replay_frame_policy.py` permettent de refaire les audits et la conservation.

## Fichiers de code concernés

Chaîne temporelle : `scripts/simulation/gazebo_pose_bridge.py`, `prepare_px4_startup.py`, `run_obstacle_flight.sh`, `docker/launch_obstacle_stack.sh`, `camera_bridge_native.sh`, `align_navigation_frame.py`, `run_mavros.sh`, `docker/mavros_sim_time.yaml`, `scripts/navigation/frame_sync.py`, `simulation_clock.py`, `tf_bridge_node.py`.

Contrôle et intégration : `scripts/navigation/navigation_frames.py`, `path_follower.py`, `safety/ros_guard.py`, `scripts/run_full_inspection.sh`, `scripts/simulation/cleanup_runtime.sh`.

Preuves et tests : les trois scripts d'analyse ci-dessus ; `tests/navigation/test_frame_sync.py`, `test_gazebo_acquisition_bridge.py`, `test_simulation_clock.py`, `test_px4_startup_reference.py`, `test_navigation_frames.py`, `test_takeoff_frame_lock.py`, `test_launch_parameters.py`.

## Campagne et checkpoint

Le menu est toujours construit à partir des GLB triés : **le choix 4 est bien `residence_saada.glb`**. Avec le profil normal `complete`, le point d'entrée délègue à `saada_sorties.py`, qui reprend `coverage_checkpoint.json` et n'enchaîne qu'après un retour H confirmé et de nouvelles observations vérifiées. La logique de checkpoint a été testée sans modifier le checkpoint réel. `checkpoint_before_integration.json` conserve ses empreintes avant toute éventuelle intégration.

La campagne complète et le passage réel à une deuxième sortie doivent rester non validés tant que le vol court n'a pas deux points photographiés et un retour H < 0,5 m. Les tests de cette logique ne remplacent pas cet essai.

## Bilan d’acceptation final

- Chaîne d’acquisition et correspondance HRT/ROS : instrumentées et vérifiées dans les nouveaux enregistrements.
- Cible fixe / transformation fixe : variation de consigne nulle sur les essais audités, sans recalage vivant.
- Tests ciblés : 109 réussis, 1 ignoré ; syntaxe shell et `git diff --check` vérifiées.
- Vol court deux photos + retour H <0,5 m : **non réussi**, cinq essais conservés. Une photo existe dans l’essai 2, mais ne constitue pas deux points validés.
- Menu 4 et reprise : routage statique et logique de checkpoint vérifiés ; lancement réel complet et enchaînement d’une seconde sortie **non exécutés**, puisque le préalable en vol a échoué.
- Checkpoints existants : empreintes identiques à `checkpoint_before_integration.json`. Captures anciennes et nouvelles conservées. Aucun vol ou enregistrement laissé actif à la fin.

Le dernier `SAADA_HEIGHT_REFERENCE=barometric` était un essai comparatif ; le défaut actuel reste `firmware_default`. Il n’y a pas de sélection automatique d’un réglage d’estimateur qui aurait échoué à la validation. `result.json` récapitule les fichiers réellement changés par cette intervention et les cinq résultats.
