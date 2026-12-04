# Nettoyage ciblé de `rosbags`

Date : 21 novembre 2026. Périmètre limité aux éléments sous
`/home/amine/Project/Autonomous-Drone-Inspection/rosbags/full_inspection_*`.

## Inventaire préalable aux suppressions

L’analyse a recensé 66 dossiers `full_inspection_*` occupant 329 850 037 596
octets (307,20 Gio de fichiers). Les références ont été croisées avec les
checkpoints sous `rosbags/app_missions`, l’état SQLite de l’exécuteur, les
missions et pièces jointes AppDrone, et les rapports Markdown des deux projets.

Les 12 runs ci-dessous sont des sorties historiques terminées avec
`mission=succeeded`, `export=succeeded`, `exit_code=0`, `return_result=returned`
et `landing_result=landed_on_H`. Ils ne sont cités dans aucun diagnostic ou
rapport, n’appartiennent pas à la mission en récupération
`c880868e-7eb0-4d77-8a2b-c7fb931100ed`, et leurs photos sont déjà importées dans
AppDrone. Pour chacun, tous les JPEG d’inspection et leurs sidecars JSON sont
présents. Le code d’import AppDrone lit `inspection_frames` et copie les photos
dans son stockage (`AppDrone/backend/app/simulator.py:586-617, 629-643`); il
n’utilise pas les bags ROS ni la vidéo caméra. Aucun lien symbolique n’a été
trouvé dans ces fichiers candidats.

| Run conservé | Captures (JPEG + sidecar) | Fichiers enregistrés avant suppression | Taille exacte |
|---|---:|---|---:|
| `full_inspection_20261115_190745_17811` | 2 | `bag/bag_0.db3` 4 017 078 272; `analysis/camera_color_image_raw.mp4` 7 428 884 | 4 024 507 156 octets |
| `full_inspection_20261117_154445_9406` | 2 | `bag/bag_0.db3` 4 511 735 808; `analysis/camera_color_image_raw.mp4` 6 953 747 | 4 518 689 555 octets |
| `full_inspection_20261117_165526_28657` | 26 | `bag/bag_0.db3` 8 709 701 632; `analysis/camera_color_image_raw.mp4` 36 054 499 | 8 745 756 131 octets |
| `full_inspection_20261117_170517_34545` | 24 | `bag/bag_0.db3` 6 932 443 136; `analysis/camera_color_image_raw.mp4` 29 312 709 | 6 961 755 845 octets |
| `full_inspection_20261117_171322_39394` | 21 | `bag/bag_0.db3` 9 470 025 728; `analysis/camera_color_image_raw.mp4` 37 781 612 | 9 507 807 340 octets |
| `full_inspection_20261117_172248_44742` | 24 | `bag/bag_0.db3` 6 942 298 112; `analysis/camera_color_image_raw.mp4` 34 945 832 | 6 977 243 944 octets |
| `full_inspection_20261117_174647_54690` | 1 | `bag/bag_0.db3` 2 926 440 448; `analysis/camera_color_image_raw.mp4` 5 444 643 | 2 931 885 091 octets |
| `full_inspection_20261118_185149_25255` | 25 | `bag/bag_0.db3` 8 184 979 456; `analysis/camera_color_image_raw.mp4` 30 819 401 | 8 215 798 857 octets |
| `full_inspection_20261118_192057_36216` | 24 | `bag/bag_0.db3` 10 286 710 784; `analysis/camera_color_image_raw.mp4` 36 024 876 | 10 322 735 660 octets |
| `full_inspection_20261118_193236_42635` | 25 | `bag/bag_0.db3` 10 160 640 000; `analysis/camera_color_image_raw.mp4` 55 674 583 | 10 216 314 583 octets |
| `full_inspection_20261120_175915_1324` | 24 | `bag/bag_0.db3` 3 887 554 560; `analysis/camera_color_image_raw.mp4` 21 130 248 | 3 908 684 808 octets |
| `full_inspection_20261120_180712_8752` | 24 | `bag/bag_0.db3` 3 466 547 200; `analysis/camera_color_image_raw.mp4` 17 795 890 | 3 484 343 090 octets |

Total prévu : **79 815 522 060 octets (74,33 Gio)**. Motif : bags et vidéos
de vols réussis exportés/importés, non nécessaires aux checkpoints, aux
preuves photo conservées, à la galerie AppDrone ou à un diagnostic en cours.
Les dossiers des runs et tous leurs autres fichiers restent en place.

Deux autres chemins sans référence ne contiennent aucun fichier utile :

| Chemin | Taille fichier | Motif |
|---|---:|---|
| `full_inspection_20261107_161218_25645/` (dont `Xauthority/` vide) | 0 octet | Répertoire résiduel vide, aucune référence trouvée |
| `full_inspection_20261109_135736_1440/` (dont `Xauthority/` vide) | 0 octet | Répertoire résiduel vide, aucune référence trouvée |

## Éléments conservés par prudence

- `full_inspection_20261120_175251_70071/` : 305 201 649 octets (0,284 Gio),
  sans référence mission/photo trouvée, mais contient les journaux Docker,
  PX4, GPU, caméra, préparation du monde et instantané de configuration. Son
  utilité diagnostique reste possible; le run et sa copie GLB sont conservés.
- Tous les runs de `c880868e-7eb0-4d77-8a2b-c7fb931100ed`, notamment
  `full_inspection_20261121_143235_24241`, restent intacts. La mission est en
  `recovery_required`; le run le plus récent rapporte `outside_H` à 29,689 m.
  Son checkpoint reste à 253/1 628 preuves.
- Tous les runs qui ont un échec, une preuve d’atterrissage incertaine, ou une
  référence à un diagnostic/rapport sont gardés intégralement.

## Résultat après nettoyage

- Suppression des 24 fichiers inventoriés : **79 815 522 060 octets** (74,334
  Gio) de données supprimés. La disponibilité disque mesurée a augmenté de
  **79 814 979 584 octets** (environ 74,333 Gio). Les 12 répertoires de run,
  les `run_status.json`, les journaux,
  les plans, les données PX4 et les autres fichiers sont conservés.
- Suppression des deux répertoires résiduels vides, dont les sous-répertoires
  `Xauthority` eux-mêmes vides. Les suppressions ont été faites avec `rmdir`.
- Checkpoint relu : **253/1 628**; 257 observations et 514 chemins image/sidecar
  vérifiés, aucun manquant.
- Dans les 12 runs concernés : 222 JPEG et 222 sidecars restent présents.
- AppDrone : les 651 `storage_key` en base pointent tous vers un fichier
  existant dans `/app/data/uploads` (`missing_uploads=0`).
- Espace disque : avant, 562 115 862 528 octets libres; après, 641 930 842 112
  octets libres (environ **597,7 Gio**). Le volume des fichiers supprimés est
  cohérent avec la baisse de l’espace utilisé.

## État opérationnel constaté pendant le nettoyage

- Mission `c880868e-7eb0-4d77-8a2b-c7fb931100ed` toujours en
  `recovery_required`; checkpoint 253/1 628. Aucun état de mission ni fichier
  de checkpoint n’a été modifié.
- `uas_sim` reste démarré, mais `docker top` ne montre que son shell et le
  daemon ROS 2; aucun contrôleur, PX4, Gazebo, `saada_sorties.py`, lanceur,
  recorder ou enregistreur ROS ne tourne dans les vérifications effectuées.
  Le dernier run de cette mission, `full_inspection_20261121_143235_24241`,
  reste intact avec son résultat d’atterrissage `outside_H` à 29,689 m.
- Aucun conteneur n’a été arrêté ou redémarré. Le verrou `recovery_required`
  est laissé en place pour la procédure de reprise explicite.

## Mesure compacte de chaque dossier

Tailles en octets des fichiers ordinaires, avant puis après l’opération.
Les deux entrées supprimées étaient des dossiers réellement vides.

| Run | Avant | Après | Action |
|---|---:|---:|---|
| `full_inspection_20261115_181916_7066` | 309821550 | 309821550 | conservé |
| `full_inspection_20261115_182614_8744` | 308510044 | 308510044 | conservé |
| `full_inspection_20261115_183230_10331` | 308489339 | 308489339 | conservé |
| `full_inspection_20261115_184001_12181` | 308487206 | 308487206 | conservé |
| `full_inspection_20261115_185920_15098` | 2142193221 | 2142193221 | conservé |
| `full_inspection_20261115_190745_17811` | 4462463895 | 437956739 | bags/vidéo retirés |
| `full_inspection_20261116_180308_1247` | 6130194425 | 6130194425 | conservé |
| `full_inspection_20261116_191459_16756` | 3924072145 | 3924072145 | conservé |
| `full_inspection_20261116_194752_28946` | 7103974143 | 7103974143 | conservé |
| `full_inspection_20261116_203447_49180` | 2570021930 | 2570021930 | conservé |
| `full_inspection_20261116_205046_54438` | 1712932400 | 1712932400 | conservé |
| `full_inspection_20261116_211425_60992` | 5667604503 | 5667604503 | conservé |
| `full_inspection_20261117_145318_1748` | 2521639030 | 2521639030 | conservé |
| `full_inspection_20261117_154445_9406` | 4946956394 | 428266839 | bags/vidéo retirés |
| `full_inspection_20261117_162630_14881` | 7822463652 | 7822463652 | conservé |
| `full_inspection_20261117_164144_22358` | 8344769355 | 8344769355 | conservé |
| `full_inspection_20261117_165526_28657` | 9300821080 | 555064949 | bags/vidéo retirés |
| `full_inspection_20261117_170517_34545` | 7480927216 | 519171371 | bags/vidéo retirés |
| `full_inspection_20261117_171322_39394` | 10287696396 | 779889056 | bags/vidéo retirés |
| `full_inspection_20261117_172248_44742` | 7692506365 | 715262421 | bags/vidéo retirés |
| `full_inspection_20261117_173009_48818` | 4369652016 | 4369652016 | conservé |
| `full_inspection_20261117_174647_54690` | 3302629319 | 370744228 | bags/vidéo retirés |
| `full_inspection_20261117_175650_58759` | 5768360675 | 5768360675 | conservé |
| `full_inspection_20261118_174532_6435` | 309214647 | 309214647 | conservé |
| `full_inspection_20261118_175823_10731` | 6734784258 | 6734784258 | conservé |
| `full_inspection_20261118_181809_17540` | 3837380135 | 3837380135 | conservé |
| `full_inspection_20261118_185149_25255` | 8766772755 | 550973898 | bags/vidéo retirés |
| `full_inspection_20261118_190106_30370` | 2649459623 | 2649459623 | conservé |
| `full_inspection_20261118_192057_36216` | 10869356732 | 546621072 | bags/vidéo retirés |
| `full_inspection_20261118_193236_42635` | 11075078846 | 858764263 | bags/vidéo retirés |
| `full_inspection_20261118_194314_49089` | 3219630062 | 3219630062 | conservé |
| `full_inspection_20261118_202900_63644` | 12599818131 | 12599818131 | conservé |
| `full_inspection_20261118_205345_74387` | 1586403802 | 1586403802 | conservé |
| `full_inspection_20261118_210311_79588` | 944322056 | 944322056 | conservé |
| `full_inspection_20261118_213805_87643` | 1016670144 | 1016670144 | conservé |
| `full_inspection_20261118_214332_92469` | 910012820 | 910012820 | conservé |
| `full_inspection_20261118_215010_97936` | 949352162 | 949352162 | conservé |
| `full_inspection_20261118_215434_102638` | 4138712718 | 4138712718 | conservé |
| `full_inspection_20261119_132140_5173` | 1813316246 | 1813316246 | conservé |
| `full_inspection_20261119_135114_13067` | 6294662094 | 6294662094 | conservé |
| `full_inspection_20261119_144011_13923` | 9038112261 | 9038112261 | conservé |
| `full_inspection_20261119_150536_29463` | 9606545121 | 9606545121 | conservé |
| `full_inspection_20261119_151439_40767` | 10398365583 | 10398365583 | conservé |
| `full_inspection_20261119_152429_52673` | 1811275692 | 1811275692 | conservé |
| `full_inspection_20261120_163143_5061` | 2000287232 | 2000287232 | conservé |
| `full_inspection_20261120_163950_10989` | 12362576161 | 12362576161 | conservé |
| `full_inspection_20261120_165115_21340` | 5987119848 | 5987119848 | conservé |
| `full_inspection_20261120_171111_31923` | 9073894734 | 9073894734 | conservé |
| `full_inspection_20261120_172404_47347` | 10193178813 | 10193178813 | conservé |
| `full_inspection_20261120_173418_56286` | 12028102118 | 12028102118 | conservé |
| `full_inspection_20261120_174606_66813` | 1039809100 | 1039809100 | conservé |
| `full_inspection_20261120_175251_70071` | 305201649 | 305201649 | conservé |
| `full_inspection_20261120_175915_1324` | 4370461296 | 461776488 | bags/vidéo retirés |
| `full_inspection_20261120_180712_8752` | 3927261209 | 442918119 | bags/vidéo retirés |
| `full_inspection_20261120_182844_29705` | 5403979645 | 5403979645 | conservé |
| `full_inspection_20261120_183846_38468` | 6170978356 | 6170978356 | conservé |
| `full_inspection_20261120_184957_49263` | 6059291685 | 6059291685 | conservé |
| `full_inspection_20261120_190044_58549` | 7507209652 | 7507209652 | conservé |
| `full_inspection_20261120_194157_98976` | 5351609930 | 5351609930 | conservé |
| `full_inspection_20261120_195220_107640` | 5445579629 | 5445579629 | conservé |
| `full_inspection_20261120_200212_116613` | 1626183073 | 1626183073 | conservé |
| `full_inspection_20261121_141130_7773` | 6117300735 | 6117300735 | conservé |
| `full_inspection_20261121_142204_16346` | 5985556221 | 5985556221 | conservé |
| `full_inspection_20261121_143235_24241` | 3538024323 | 3538024323 | conservé |
| `full_inspection_20261107_161218_25645` | 0 | 0 | répertoire vide supprimé |
| `full_inspection_20261109_135736_1440` | 0 | 0 | répertoire vide supprimé |

