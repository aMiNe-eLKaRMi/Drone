# Campagne globale de référence — rapport

Statut : **CAMPAGNE TERMINÉE — 1 628 / 1 628 points capturés et analysés** (mission `finished` à 04:42). Dernier point d'étape : 8 déc. 2026, 12:50 (vérification humaine des 11 points `needs_review` intégrée) (campagne reprise après la pause et le redémarrage de la machine).

## 1. Mission

| Élément | Valeur |
|---|---|
| Pile | production 8080/8000 (photos de référence), validation ensuite sur 8081/8001 |
| Mission | `cf0c7449-2fb3-42f3-93c0-49be6fe98787` (démarrée à 20:11) |
| Périmètre planifié | 16 bâtiments, 64 façades, 56 étages, **1 628 points** (planificateur vérifié : 0 vue indisponible) |
| Mission courte de validation préalable | `f631326b` (8081) : 3/3 points, atterrissage sur le H à 1,9 cm, vidéo H.264 lue dans Chromium |
| Sécurités | aucune désactivée ; retour batterie et reprise automatique multi-sorties ; contrôle mémoire avant vol (≥ 10 500 Mo) |

### Sorties

| Sortie | Points | Fin | Atterrissage |
|---|---|---|---|
| `full_inspection_20261207_201107_1654` | 104/165 | retour batterie | sur le H, 7 cm |
| `full_inspection_20261207_204511_129821` | 124/158 | retour batterie (23,0 % ≤ réserve 23,2 %) ; libellé `EMERGENCY` posé pendant l'atterrissage déjà en AUTO.LAND, comme à la sortie 1 | sur le H, 3,7 cm, contact et désarmement vérifiés ; vidéo disponible |
| `full_inspection_20261207_212614_200575` | 104/156 | retour batterie (26,0 % ≤ réserve 26,2 %) ; garde-fou du couloir de descente déclenché au contact (hauteur réelle 3 à 7 cm) → AUTO.LAND ; reprise autorisée (voir REMAINING_ISSUES) | sur le H, 1,4 cm ; vidéo disponible |
| `full_inspection_20261207_220428_260848` | 125/151 | retour batterie (26,0 % ≤ réserve 26,8 %) | sur le H, 2,7 cm |
| `full_inspection_20261207_224216_320259` | 89/150 | retour batterie | sur le H, 2,9 cm ; contact et désarmement vérifiés |
| `full_inspection_20261207_231446_372275` | 0/145 | **pause demandée** : arrêt opérateur avant décollage (`operator_stop_before_takeoff`, jamais armé) | au sol, sur le H |
| `full_inspection_20261207_235309_14380` | 86/145 | reprise par `retry-safe-startup` ; retour batterie (30,0 % ≤ réserve 30,7 %) ; pendant la descente au-dessus du H (~4,2 m), réinitialisation de l'estimateur PX4 → repli AUTO.LAND prévu (`ABORT_LANDED`) | sur le H, 10,9 cm ; contact et désarmement vérifiés |
| `full_inspection_20261208_002243_62492` | 92/147 | retour batterie (30,0 % ≤ réserve 30,7 %) ; libellé `EMERGENCY` posé pendant l'AUTO.LAND final, comme aux sorties 1, 2 et 5 | sur le H, 3,6 cm ; contact et désarmement vérifiés |
| `full_inspection_20261208_005217_110834` | 99/149 | retour batterie (28,0 % ≤ réserve 28,7 %) ; libellé `EMERGENCY` de l'AUTO.LAND final | sur le H, 3,5 cm ; contact et désarmement vérifiés |
| `full_inspection_20261208_011930_155452` | 103/150 | retour batterie (27,0 % ≤ réserve 27,1 %) ; libellé `EMERGENCY` de l'AUTO.LAND final | sur le H, 5,4 cm ; contact et désarmement vérifiés |
| `full_inspection_20261208_014739_201787` | 104/157 | retour batterie (25,0 % ≤ réserve 25,6 %) ; libellé `EMERGENCY` de l'AUTO.LAND final | sur le H, 5,6 cm ; contact et désarmement vérifiés |
| `full_inspection_20261208_021618_248688` | 141/162 | retour batterie (23,0 % ≤ réserve 23,9 %) ; libellé transitoire `MISSION_INCOMPLETE` puis `ABORT_LANDED` de l'AUTO.LAND final | sur le H, 2,7 cm ; contact et désarmement vérifiés |
| `full_inspection_20261208_024401_295080` | 60/156 | **garde-fou de dégagement** : après une mise à jour de la carte d'obstacles, la position courante (6,7 m) entrait dans la marge ; aucune échappée sûre (`ENVELOPE_ESCAPE_REFUSED`) → `GEOFENCE_FAILSAFE`, AUTO.LAND sur place | **hors du H** (80,3 m), au sol, désarmé ; mission en `recovery_required` |
| `full_inspection_20261208_030104_343735` | 99/157 | reprise par la voie prévue après la sortie 13 : contrôle en lecture seule (10/10 conformes), puis nouvelle session SITL initialisée sur le H (`resume-after-outside-h`) ; retour batterie (26,0 % ≤ réserve 26,0 %) | sur le H, 1,1 cm ; contact et désarmement vérifiés |
| `full_inspection_20261208_033142_393762` | 115/161 | retour batterie (24,0 % ≤ réserve 24,1 %) | sur le H, 2,5 cm ; contact et désarmement vérifiés |
| `full_inspection_20261208_040029_441375` | 124/162 | retour batterie (21,0 % ≤ réserve 21,4 %) ; libellé `EMERGENCY` de l'AUTO.LAND final | sur le H, 9,1 cm ; contact et désarmement vérifiés |
| `full_inspection_20261208_042858_488451` | 60/60 | fin de couverture (`COMPLETE`) ; mission terminée (`finished`) | sur le H, 3,8 cm ; contact et désarmement vérifiés |

## 2. Analyse visuelle (Claude, photo par photo)

Méthode :
- Planches de 4 photos ; agrandissement en pleine résolution dès qu'un détail est ambigu (champ `viewed_at_full_resolution`).
- Une justification écrite par point.
- Enregistrement progressif dans `annotations.jsonl` (ajout seul), puis `image_analysis_progress.json` et `image_defects.json`.

Conventions retenues, rappelées dans les justifications :
- Allèges brunes de balcon et rectangles bruns réguliers : éléments du décor.
- Bandes sombres diagonales : ombres portées.
- Motif régulier sous l'acrotère : texture du matériau.
- Un défaut vu depuis plusieurs points voisins est noté à chacun de ces points (ce sont des vues différentes).

| Indicateur | Valeur au dernier point d'étape |
|---|---|
| Points capturés et inventoriés | 1 628 sur 1 628 planifiés (2 captures refusées par le contrôle qualité, 0 doublon). Le chiffre « environ 625 » donné à la pause était faux. |
| Analysés / restants (sur les captures) | 1 628 / 0 |
| Avec défaut / sans défaut | 271 / 1 357 (dont 11 classés par vérification humaine) |
| `needs_review` / `insufficient_quality` | **0** / 0 — les 11 points `needs_review` ont été classés par le propriétaire après vérification humaine (voir § 2 bis) |
| Fissure 0 / fuite 1 / décollement 2 / corrosion 3 / gonflement 4 | 63 / **86** / 72 / **0** / 64 (fuite : 80 relevées par Claude + 6 retenues par vérification humaine ; aucune corrosion confirmée : les 2 premiers cas ont été reclassés en fissure) |
| Photos multi-défauts | 14 (`B14_FAC2_E02_P0.083333` fissure + gonflement d'arête ; `B10_FAC2_E03_P0.916667` fissure + gonflement en silhouette, certitude basse ; `B11_FAC2_E03_P0.928571` décollement + gonflement ; `B11_FAC3_E03_P0.062500` fuite + gonflement ; `B16_FAC2_E02_P0.928571` fuite + gonflement ; `B12_FAC2_E03_P0.083333` gonflement + amorce de fissure ; `B12_FAC3_E03_P0.937500` gonflement + fuite ; `B08_FAC1_E02_P0.062500` fuite + gonflement ; `B08_FAC2_E02_P0.083333` gonflement + amorce de fissure ; `B04_FAC4_E03_P0.083333` fissure + gonflement, vu en pleine résolution ; `B13_FAC4_E02_P0.071429` fissure + gonflement ; `B09_FAC3_E02_P0.062500` décollement + gonflement ; `B05_FAC1_E03_P0.937500` fissure + gonflement ; `B02_FAC1_E02_P0.944444` fuite + gonflement) |
| Corrections tracées | 1 : `B05_FAC2_E03_P0.750000` et `…P0.916667` corrosion → fissure, après comparaison côte à côte avec les fissures de référence (nouvelle ligne dans le journal, l'ancienne reste) ; 2 : `B13_FAC3_E02_P0.055556` et `…P0.166667` corrosion → fissure, certitude basse (amorce en deux crochets, suite masquée par le cadre de fenêtre) |
| Contrôle `check` | 0 erreur, conforme au schéma du backend |

Ces comptes décrivent des constats visuels sur des images de simulation. **Ce ne sont pas des mesures de précision** ; chaque constat reste soumis à validation humaine.

## 2 bis. Vérification humaine des 11 points `needs_review` (8 déc. 2026)

Les 11 photos ont été copiées à l'identique (SHA-256 vérifié) dans `C:\Users\elkar\Desktop\NEEDS_HUMAN_REVIEW`, avec un README, puis examinées **par le propriétaire en personne**. Ses classifications manuelles sont retenues pour la base de référence :

| Classe retenue | Points |
|---|---|
| fuite (`leakage`, classe 1) | `B03_FAC1_E00_P0.062500`, `B03_FAC1_E00_P0.187500`, `B03_FAC1_E01_P0.062500`, `B03_FAC1_E01_P0.187500`, `B05_FAC3_E03_P0.937500`, `B08_FAC1_E02_P0.937500` |
| sans défaut (`no_defect`) | `B06_FAC1_E02_P0.937500`, `B08_FAC2_E01_P0.416667`, `B08_FAC2_E02_P0.250000`, `B08_FAC3_E00_P0.687500`, `B15_FAC3_E03_P0.187500` |

- Origine tracée : `analysis_source = human_review`, `human_review_status = confirmed`, `previous_status = needs_review` dans le journal ; `human_reviewed_points` dans la progression. Le panneau de l'interface affiche « classe retenue après vérification humaine du propriétaire ».
- La classe fuite est retenue comme **annotation de référence**. La nature physique du défaut n'est **pas** confirmée scientifiquement. La certitude enregistrée est « moyenne », pour ne pas laisser croire à une confirmation.
- Historique conservé : les 11 anciennes lignes `needs_review` restent dans `annotations.jsonl` (1 633 → 1 644 lignes, préfixe identique octet pour octet). Sauvegarde préalable : `backups/20261208_before_human_review/`.
- Contrôles : schéma strict du backend validé ; 11 points modifiés exactement, **1 617 autres identiques** ; 0 doublon d'image ; statistiques recalculées cohérentes entre `image_defects.json` et `image_analysis_progress.json` ; `check` = 0 erreur.
- Rechargé dans les deux API (8001 et 8000, reconstruites) : 1 628 points, 11 `human_review`, 0 `needs_review`.

## 3. Simulations de validation (8081, après la campagne)

À faire. Les cas prévus sont :
- chaque classe ;
- sans défaut ;
- point absent ;
- fichier renommé ;
- cadrage incompatible ;
- multi-défauts ;
- aucun appel YOLO ni Groq ;
- aucun doublon ;
- vidéos.

Le **taux de correspondance** sera publié comme tel.

## 4. Limites

- Incident du 7 déc. à 23:40 (après redémarrage de la machine) : les deux API ne démarraient plus. L'outil de référence écrivait ses JSON en mode 600 (fichier temporaire), illisibles pour l'utilisateur du conteneur, et le chargement au démarrage ne rattrapait pas l'erreur. Corrigé des deux côtés (mode 644 à l'écriture ; démarrage jamais bloqué, `reference_unavailable` en analyse), avec un test de non-régression de chaque côté (backend 11/11, outil 3/3).

- L'ancienne campagne `3348e5b1` n'a plus ses sorties sur le disque (RI-03). La comparaison entre missions se fera donc sur de nouvelles sorties 8081.
- Le rattachement à un appartement n'est retenu que s'il est certain. Sinon, il reste `null` (« à confirmer »).
