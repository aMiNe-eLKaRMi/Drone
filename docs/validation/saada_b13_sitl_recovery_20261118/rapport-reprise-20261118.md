# Reprise B13 — état après échec de retour

Date : 2026-11-18. Mission : `451c830f-8ec5-4102-868f-0fdc50ad7fc7` (B13).

## État sûr au moment de la vérification

- L’exécuteur WSL répond à une requête `/health` authentifiée. Il indique toujours cette mission en `recovery_required`.
- Le contrôle en lecture seule `/recovery/sitl-loss/check` indique `recoverable=false`. Il ne faut pas confirmer une perte de session : le dernier run a un résultat terminal connu `outside_H`, ce n’est pas un run dont l’atterrissage est inconnu.
- Le run `full_inspection_20261118_181809_17540` a fini son export. `landing.log` confirme « Landed and disarmed (shutdown verified) », mais le résultat de vol est un échec de retour : position finale `[34.1599, -32.8212, -0.0010]`, centre H `[54, -44, 0.025]`, écart horizontal `22.7727 m` (limite `0.5 m`).
- `uas_sim` est encore démarré comme conteneur, mais `docker exec uas_sim ps` ne montre que l’entrypoint bash, le daemon ROS 2 et la commande `ps`. Aucun processus Gazebo, PX4, navigation ni enregistrement n’y tourne. Le contrôle de récupération confirme l’absence du lanceur, des processus hôte et SITL, et du verrou de campagne; aucune autre mission concurrente n’est signalée.
- Le code de navigation monté dans `uas_sim` est identique au fichier hôte : SHA-256 `5a596c2fdb6d87d51ae36fe4bc61c4157a3a1079ae5d43aff78f207826cb80a6` pour `scripts/navigation/path_follower.py`.
- Aucun nouveau vol n’a été lancé pendant cette reprise.

## Résultats archivés

| Run | Résultat | Preuves |
|---|---|---|
| `full_inspection_20261118_175823_10731` | 4 nouvelles captures; prévol 24/24. Arrêt sur `Depth cloud stale: received_age=2.502s limit=2.500s`. Retour et désarmement confirmés au H, erreur `0.0057077 m`. Export réussi. | `rosbags/full_inspection_20261118_175823_10731/run_status.json`, `navigation.log`, `landing.log`, `lifecycle.jsonl` |
| `full_inspection_20261118_181809_17540` | 3 nouvelles captures; prévol 24/24. Arrêt sur `frame_sync_invalid: physical:no_acquisition_interpolation_bracket`. Atterrissage d’urgence ailleurs, à `22.7727 m` du H; désarmement et export confirmés. | `rosbags/full_inspection_20261118_181809_17540/navigation.log` lignes 411–417 et 437–439, `landing.log`, `run_status.json`, `lifecycle.jsonl` |

Le checkpoint courant `rosbags/app_missions/451c830f-8ec5-4102-868f-0fdc50ad7fc7/checkpoint.json` déclare 24 clés terminées sur 96 et conserve les observations et les références aux images. Vérification locale en lecture seule : 25 images/sidecars ont des empreintes cohérentes, pour 24 clés de couverture uniques; ces clés se répartissent entre les 17 preuves initiales, les 4 images du premier run repris et les 3 images du second. Les deux exports sont `succeeded`. Le run initial `full_inspection_20261117_175650_58759` reste marqué avec atterrissage non confirmé; aucune preuve terminale n’a été ajoutée à ce run.

Le contrôle SITL de récupération affiche « 0/96 preuves vérifiées; 24 clés déclarées; asset=conforme ». Ce compteur n’invalide pas les 24 entrées du checkpoint : `scripts/appdrone_executor.py` impose encore les critères spécifiques à l’ancien cas 17/96 (`completed == 17`, 17 preuves et `validation == accepted_camera_sidecar_and_sha256`). Le checkpoint courant contient 24 entrées et emploie les validations du mécanisme de campagne actuel. Les contrôles `recovery_decision_matches_run`, `interruption_marker_preserves_unknown_landing` et `checkpoint_17_of_96_verified` échouent également parce que ce run a une fin connue et n’est pas le run initial perdu. Cette route est inapplicable et ne doit pas être confirmée.

## Cause du dernier arrêt et mesure appliquée

À `navigation.log:411`, le synchroniseur échoue avec `physical:no_acquisition_interpolation_bracket`; à `:412–415`, le repli geofence arrête la mission et engage `AUTO.LAND_DESCENT`. Le point d’atterrissage estimé est déjà à `22.8656 m` du H. Les lignes `:417` et `:439` enregistrent le mode `AUTO.LAND` puis le résultat final `outside_H` à `22.7727 m`.

L’analyse du bag de ce run montre que Gazebo avait pourtant publié les poses physiques couvrant le temps d’acquisition PX4; le diagnostic du consommateur ne trouvait pas le bracket dans son historique reçu. La souscription de `/gazebo/dynamic_pose` dans `scripts/navigation/path_follower.py` a donc été élargie de profondeur 5 à 20. Les seuils d’âge, de skew et les garde-fous restent inchangés. `scripts/navigation/frame_sync.py` enrichit aussi l’erreur de bracket avec l’horodatage cible et la plage des échantillons disponibles. Ce correctif n’a pas encore été validé en vol : le run 181809 précédait ces changements.

Test exécuté sans lancer de simulation :

```text
docker exec uas_sim bash -lc 'cd /home/uas/inspection && python3 -m pytest -q tests/navigation/test_frame_sync.py'
20 passed, 2 warnings in 0.06s
```

Vérification combinée ultérieure : `python3 -m pytest -q tests/navigation/test_frame_sync.py tests/navigation/test_campaign_checkpoint.py` → `22 passed, 2 warnings in 0.13s`.

Les avertissements indiquent seulement que pytest ne peut pas écrire son cache sous le montage en lecture seule. Le build frontend a abouti; `residia-web-1` et `residia-api-1` sont healthy.

## Test navigateur

Le test `saada-b13-resume-safe-landing.spec.ts` a cliqué dans l’interface sur la reprise après retour H confirmé. Cette action a créé le run `full_inspection_20261118_181809_17540` sous le même ID de mission. Le test s’arrête ensuite sur l’état réel `recovery_required`, conformément au garde-fou « aucune reprise automatique sans vérification ». L’inspection B13 n’est donc pas terminée et la couverture complète de la résidence n’a pas été lancée.

Preuves Playwright :

- `frontend/test-results/saada-b13-resume-safe-land-0e4a6-é-et-terminer-la-couverture/error-context.md`
- `frontend/test-results/saada-b13-resume-safe-land-0e4a6-é-et-terminer-la-couverture/trace.zip`
- `frontend/test-results/saada-b13-resume-safe-land-0e4a6-é-et-terminer-la-couverture/test-failed-1.png`

Erreur exacte : `Récupération requise: recovery_required; aucune reprise automatique sans vérification.` Le test ne crée pas de run supplémentaire après l’atterrissage hors H.

## Changements et état Git

Changements déjà présents dans les worktrees et conservés :

- Simulateur `scripts/navigation/path_follower.py`, `scripts/navigation/frame_sync.py`, `tests/navigation/test_frame_sync.py`.
- AppDrone `backend/app/simulator.py`, `frontend/src/pages/InspectionsPage.tsx`, `frontend/e2e/saada-b13-resume-safe-landing.spec.ts`.
- `scripts/navigation/saada_sorties.py` continue les sorties uniquement après un retour au H vérifié et un progrès photo valide.

Les deux dépôts ont des modifications locales non commitées; rien n’a été nettoyé. Le worktree AppDrone est sur `test`, le simulateur sur `main`.

## Blocage et prochaine étape

La mission reste incomplète à 24/96. Le retour de la dernière sortie a échoué hors H; le code refuse correctement l’enchaînement automatique. Ne pas utiliser la procédure « perte de session SITL » pour effacer cet échec. Avant une autre tentative, il faut concevoir et faire confirmer une récupération administrative SITL distincte : conserver le run comme `navigation_failed/outside_H`, vérifier l’arrêt des processus et l’état terminal désarmé, puis exiger une action explicite qui démarre une nouvelle instance au H avec le prévol normal et le checkpoint existant. Cette voie n’est pas implémentée ni validée ici; aucun nouveau décollage n’a été fait. Après validation ciblée du correctif de synchronisation et d’un retour H, reprendre B13 avant de planifier la résidence entière.
