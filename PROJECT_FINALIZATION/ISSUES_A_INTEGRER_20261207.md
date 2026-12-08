- **Couloir de descente du H déclenché au contact du sol (sortie 3 de cf0c7449, 22:02)**
  - Ce qui s'est passé : `home_descent_corridor_unsafe` a été levé pendant la descente finale. La hauteur réelle (repère monde) n'était que de 3 à 7 cm ; la valeur odom de 2,12 m est un décalage d'origine, pas une hauteur.
  - Réponse de la sécurité : bascule en AUTO.LAND ; atterrissage sur le H à 1,4 cm ; désarmement vérifié.
  - Effet sur la campagne : la reprise est restée autorisée (retour `returned`, H ≤ 0,5 m, progression faite) ; la sortie 4 a démarré automatiquement.
  - Cause probable : `flight_gates.home_corridor_safe` voit des voxels du sol ou de la plateforme dans le couloir près du contact.
  - Ce qu'il reste à faire : analyser après la campagne, **sans désactiver le contrôle**. L'interface affiche l'erreur de la sortie 3 comme si elle était bloquante, alors qu'elle ne l'est pas.
- **Classe corrosion (3) : aucun cas confirmé au point d'étape de 23:05 (492 points)**
  - Deux corrections tracées dans le journal :
    - `B05_FAC2_E03` : corrosion → fissure ;
    - `B13_FAC3_E02` : corrosion → fissure, certitude basse.
  - Raison : comparaison côte à côte en pleine résolution avec les fissures de référence.
  - Si aucun cas n'apparaît d'ici la fin de la campagne, la simulation de validation « chaque classe » ne pourra pas couvrir la corrosion. Ce sera signalé tel quel, sans fabriquer de cas.

## API bloquée au démarrage par les droits du fichier de référence (CORRIGÉ, 7 déc. 23:45)
- Symptôme : après redémarrage de la machine, `residia-api-1` et `residia-e2e-api-1` en boucle de redémarrage (`PermissionError` sur `/simulator/reference/image_defects.json`).
- Cause : `atomic_write` (outil de référence) créait les JSON en mode 600 via `mkstemp` ; la propriété `model` du fournisseur ne rattrapait pas l'erreur au démarrage.
- Correctif : `os.chmod(tmp, 0o644)` avant `os.replace` ; `model` renvoie `@absent` si le fichier est illisible ou invalide. Tests : `test_unreadable_or_invalid_reference_never_blocks_startup`, `test_atomic_write_keeps_files_readable_by_the_api_container`.
- Les deux API ont été reconstruites (`--no-deps`) ; état sain vérifié (200 sur 8000 et 8001).

## Sortie 7 : réinitialisation de l'estimateur PX4 pendant la descente finale (7-8 déc., 00:20)
- Run `full_inspection_20261207_235309_14380`, 86/145 points, retour batterie (30,0 % ≤ réserve 30,7 %).
- Pendant la descente au-dessus du H (~4,2 m, à < 5 cm du centre horizontalement), `ESTIMATOR_RESET` (MAVLink_ODOMETRY, compteur 12 → 13) → `frame_sync_invalid: estimator_reset_during_armed_epoch:position_continuity` → repli d'urgence AUTO.LAND (comportement prévu, aucune sécurité contournée).
- Résultat : posé sur le H à 10,9 cm, contact et désarmement vérifiés ; libellé `ABORT_LANDED / EMERGENCY`.
- À analyser : pourquoi l'EKF de PX4 se réinitialise près du sol (probablement le même phénomène que le couloir de la sortie 3). Ne pas désactiver le contrôle.


## Sortie 13 (8 déc. 2026, 02:56) : atterrissage d'urgence hors du H après mise à jour de la carte

- Run `full_inspection_20261208_024401_295080`, 60/156 points. En NAVIGATING à 6,7 m, la carte d'obstacles est révisée (révision 1803) et la position courante entre dans la marge de dégagement (`CLEARANCE_CONFLICT`, contexte `route_changed_current_position`).
- L'échappée est refusée (`ENVELOPE_ESCAPE_REFUSED`, motif `no_static_conflict` : aucun obstacle statique ne justifie le conflit). Repli prévu : `GEOFENCE_FAILSAFE` → AUTO.LAND sur place.
- Atterrissage au sol à (11,55 ; 24,14) dans le monde, 80,3 m du H ; contact et désarmement confirmés. Aucune sécurité désactivée.
- Reprise : contrôle en lecture seule `outside-h-restart-check` (10/10 conformes, point de reprise 1 230/1 628 intact), puis `resume-after-outside-h` (nouvelle session SITL sur le H).
- À examiner après la campagne, **sans désactiver le garde-fou** : pourquoi une révision de carte sans conflit statique met la position courante en conflit (probable obstacle transitoire ou faux positif de profondeur) et pourquoi l'échappée n'est pas tentée dans ce cas. Remonter le motif dans REMAINING_ISSUES.
