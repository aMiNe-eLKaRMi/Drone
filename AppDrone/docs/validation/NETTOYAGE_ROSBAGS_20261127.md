# Nettoyage rosbags — 27 nov. 2026

Dossier : `Autonomous-Drone-Inspection/rosbags`. Aucun vol actif pendant l’application (contrôle `uas_sim` : 0 processus PX4/Gazebo/path_follower). Volumes Docker non touchés.

## Règles
- Intouchés : runs du 27 nov. (actif, diagnostics retour/démarrage 140126, 191852, 201543, etc.).
- Supprimés entièrement : aucune référence dans les checkpoints (`app_missions/*/checkpoint.json`), aucune référence de fichier dans la base AppDrone (dump pg), aucune photo (`inspection_frames/*.jpg`, `anomalies/**/*.jpg`), et hors campagne Saada `c880868e` (missions de test abandonnées ou runs sans mission).
- Allégés : tous les autres runs (photos/sidecars/anomalies, journaux, statuts, CSV, vidéos, `bag/metadata.yaml` conservés) : suppression de `bag/*.db3` et de la copie `environment.glb` (cette copie a ensuite été recréée en lien physique, voir ci-dessous).

## Bilan

| Action | Runs | Espace libéré |
|---|---:|---:|
| Dossier supprimé | 36 | 43.3 Go |
| Bag/GLB retirés | 85 | 247.5 Go |
| **Total** | | **290.8 Go** |

WSL : 421 Go utilisés → 150 Go (806 Go libres). Le disque virtuel WSL sur C: ne rétrécit pas automatiquement : C: reste à ~107 Go libres tant que le VHDX n’est pas compacté (`wsl --shutdown` puis `Optimize-VHD`/`diskpart compact vdisk`, à faire par l’utilisateur).

## Vérifications après nettoyage
- Checkpoint campagne : 812/812 points, preuves image+sidecar valides (fonction exécuteur `_checkpoint_proofs_valid`).
- 21 fichiers référencés par la base AppDrone (anomalies, rapport de prévol) : 0 manquant.
- 232 fichiers référencés par d’anciens checkpoints de missions de test (runs du 12 au 15 nov.) étaient déjà absents avant cette session ; aucun ne provient d’un dossier supprimé ici.

## Dossiers supprimés

- `full_inspection_20261115_181916_7066` — no checkpoint/DB ref, no photo; mission=c0326e1c status=startup_failed — 0.31 Go
- `full_inspection_20261115_182614_8744` — no checkpoint/DB ref, no photo; mission=6f9d6b0f status=startup_failed — 0.31 Go
- `full_inspection_20261115_183230_10331` — no checkpoint/DB ref, no photo; mission=0f619e0a status=startup_failed — 0.31 Go
- `full_inspection_20261115_184001_12181` — no checkpoint/DB ref, no photo; mission=4c61a2ee status=startup_failed — 0.31 Go
- `full_inspection_20261115_185920_15098` — no checkpoint/DB ref, no photo; mission=d3343e93 status=navigation_failed — 2.14 Go
- `full_inspection_20261116_191459_16756` — no checkpoint/DB ref, no photo; mission=1899a520 status=navigation_failed — 3.92 Go
- `full_inspection_20261116_203447_49180` — no checkpoint/DB ref, no photo; mission=278ab956 status=navigation_failed — 2.57 Go
- `full_inspection_20261116_205046_54438` — no checkpoint/DB ref, no photo; mission=f7fa1710 status=navigation_failed — 1.71 Go
- `full_inspection_20261117_145318_1748` — no checkpoint/DB ref, no photo; mission=8a33e177 status=navigation_failed — 2.52 Go
- `full_inspection_20261118_174532_6435` — no checkpoint/DB ref, no photo; mission=451c830f status=startup_failed — 0.31 Go
- `full_inspection_20261118_190106_30370` — no checkpoint/DB ref, no photo; mission=451c830f status=navigation_failed — 2.65 Go
- `full_inspection_20261118_202900_63644` — no checkpoint/DB ref, no photo; mission=451c830f status=startup_failed — 12.60 Go
- `full_inspection_20261118_205345_74387` — no checkpoint/DB ref, no photo; mission=451c830f status=startup_failed — 1.59 Go
- `full_inspection_20261118_210311_79588` — no checkpoint/DB ref, no photo; mission=451c830f status=startup_failed — 0.94 Go
- `full_inspection_20261118_213805_87643` — no checkpoint/DB ref, no photo; mission=451c830f status=startup_failed — 1.02 Go
- `full_inspection_20261118_214332_92469` — no checkpoint/DB ref, no photo; mission=451c830f status=startup_failed — 0.91 Go
- `full_inspection_20261118_215010_97936` — no checkpoint/DB ref, no photo; mission=451c830f status=startup_failed — 0.95 Go
- `full_inspection_20261120_175251_70071` — no checkpoint/DB ref, no photo; mission=none status=None — 0.31 Go
- `full_inspection_20261125_131902_39905` — no checkpoint/DB ref, no photo; mission=none status=runtime_failed — 0.50 Go
- `full_inspection_20261125_133057_41927` — no checkpoint/DB ref, no photo; mission=none status=runtime_failed — 0.50 Go
- `full_inspection_20261125_134216_43552` — no checkpoint/DB ref, no photo; mission=none status=runtime_failed — 0.51 Go
- `full_inspection_20261125_135043_44967` — no checkpoint/DB ref, no photo; mission=none status=runtime_failed — 0.49 Go
- `full_inspection_20261125_140337_46318` — no checkpoint/DB ref, no photo; mission=none status=diagnostic_only — 0.41 Go
- `full_inspection_20261125_141147_47706` — no checkpoint/DB ref, no photo; mission=none status=diagnostic_only — 0.41 Go
- `full_inspection_20261125_141658_48520` — no checkpoint/DB ref, no photo; mission=none status=startup_failed — 0.31 Go
- `full_inspection_20261125_142118_49473` — no checkpoint/DB ref, no photo; mission=none status=diagnostic_only — 0.44 Go
- `full_inspection_20261125_143007_50890` — no checkpoint/DB ref, no photo; mission=none status=diagnostic_only — 0.45 Go
- `full_inspection_20261125_143918_51953` — no checkpoint/DB ref, no photo; mission=none status=diagnostic_only — 0.46 Go
- `full_inspection_20261125_144826_53093` — no checkpoint/DB ref, no photo; mission=none status=operator_stop — 0.42 Go
- `full_inspection_20261125_145937_54276` — no checkpoint/DB ref, no photo; mission=none status=diagnostic_only — 0.45 Go
- `full_inspection_20261125_152343_66584` — no checkpoint/DB ref, no photo; mission=none status=runtime_failed — 0.41 Go
- `full_inspection_20261125_152826_67400` — no checkpoint/DB ref, no photo; mission=none status=diagnostic_only — 0.43 Go
- `full_inspection_20261125_153959_69253` — no checkpoint/DB ref, no photo; mission=none status=diagnostic_only — 0.43 Go
- `full_inspection_20261125_161452_92401` — no checkpoint/DB ref, no photo; mission=none status=diagnostic_only — 0.45 Go
- `full_inspection_20261125_163946_106703` — no checkpoint/DB ref, no photo; mission=none status=runtime_failed — 0.42 Go
- `full_inspection_20261125_164501_108359` — no checkpoint/DB ref, no photo; mission=none status=diagnostic_only — 0.43 Go

## Correction après incident (20:29–20:55)

La revalidation du checkpoint au début de chaque sortie hache `environment.glb` de chaque run de preuve. Son retrait a fait passer le checkpoint de 812 à 143 points vérifiés au début du run `full_inspection_20261127_202921_51949` (aucune photo ni sidecar n’avait été supprimé). Réparation :

- `environment.glb` recréé dans les 85 runs allégés comme **lien physique** vers `gazebo_simulation/worlds/environments/residence_saada.glb` (aucun espace supplémentaire), après contrôle que chacun de ces runs avait enregistré l’empreinte `c7aaf2cc…` de ce même GLB ;
- checkpoint restauré depuis la sauvegarde automatique prise au début de la sortie (`revalidation_backups/checkpoint_ade66f0a….json`, 812 points), puis revalidé en `--audit-only` : **812 points vérifiés, 934 observations** ; la version dégradée est conservée sous `checkpoint.degraded_256_20261127_2054.json` ;
- les 113 points photographiés par le run 202921 étaient déjà parmi les 812 (sortie sans progrès, sans perte).

Espace libéré effectif : ~251 Go de bags + 36 dossiers ; les GLB ne coûtent plus qu’une copie partagée.
