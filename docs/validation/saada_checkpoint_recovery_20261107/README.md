# Revalidation du checkpoint Saada et récupération du run interrompu

Campagne : `saada_campaign_d72376fbab3ef62a`.
Run interrompu : `full_inspection_20261107_164132_2169`.
Aucun vol n'a été lancé pendant cet audit.

## Pourquoi 7 acquis sont devenus 0

Au démarrage, l'ancien code de `saada_sorties.py` remettait `completed` et
`observations` à zéro, puis reconstruisait la progression en parcourant
uniquement `full_inspection_*/run_status.json`. Les exceptions de lecture ou de
revalidation étaient ignorées sans diagnostic.

Les trois dossiers qui portaient les sept anciennes positions sont absents du
projet actuel et du montage `/home/uas/rosbags` du conteneur :

| Run historique | Photos/points déclarés par sortie | Nouveaux points historiques |
|---|---:|---:|
| `full_inspection_20261107_151019_6019` | 1 | 1 |
| `full_inspection_20261107_151650_8810` | 5 | 4 |
| `full_inspection_20261107_154659_17409` | 2 | 2 |
| Total, après déduplication | | **7** |

Les deux autres anciens runs sans photos (`192316_27763`, `145917_942`) sont
également absents. Les fichiers manquants ne peuvent pas être déclarés valides
aujourd'hui. L'audit ne permet pas d'établir quand ni pourquoi ces dossiers ont
disparu de cet espace de travail.

Des preuves historiques subsistent :

- `docs/validation/saada_campaign/run_audit.json` identifie six observations
  anciennement vérifiées, leurs images, sidecars et checksums, pour cinq clés
  distinctes.
- `docs/validation/saada_precision/corrected_run_status.json` identifie deux
  autres clés photographiées, avec les mêmes hashes GLB/configuration.
- `docs/validation/saada_precision/two_point_attempt.log` contient bien
  `acquired=7 remaining=1621`.

Les sept clés ont été conservées dans `historical_acquisitions.json` et dans
`checkpoint.historical_acquisitions`. Deux possèdent maintenant une preuve
revalidée provenant du run interrompu ; **cinq restent non revalidables** faute
de fichiers accessibles. Le checkpoint conserve ces cinq clés dans
`unverified_completed_keys` et les six anciennes observations avec checksums
dans `unverified_observations`.

La chute du compteur apparaît avant le démarrage Gazebo du run `182205_62950`.
Elle ne résulte pas de son atterrissage hors H, ni d'un changement d'identité dû
à SPEED : le checkpoint, le GLB, la configuration source, le document source
et le profil caméra correspondent à la même campagne.

## Run `164132_2169` interrompu

Le dossier contient les captures, le plan validé, la configuration, le rapport
d'inspection, les journaux et le bag finalisé. Il ne contient **aucun
`run_status.json`**. Le journal des étapes s'arrête à `cleanup_started`, sans
étape `video_exported`. L'ancien parcours des seuls fichiers de statut ne
pouvait donc jamais importer ses captures, malgré leur présence sur disque.

Les journaux d'arrivée et le rapport donnent :

- **4 points atteints** : WP_0001, WP_0002, WP_0003 et WP_0005.
- **3 points photographiés** : WP_0001, WP_0002 et WP_0003.
- **4 fichiers JPEG** : deux tentatives existent pour WP_0002.
- **3 images revalidées pour 2 points distincts** selon les règles actuelles.
- WP_0005 a été atteint mais n'a pas pu se stabiliser ; aucune photo n'est
  présente pour ce point.

| Capture | Point | Écart de pose revalidé | Verdict actuel |
|---|---|---:|---|
| `initial_0000_1.jpg` | WP_0001 | 0,786 m | non créditée, seuil 0,300 m dépassé |
| `initial_0001_1.jpg` | WP_0002 | 0,231 m | valide |
| `initial_0001_2.jpg` | WP_0002 | 0,291 m | valide, même clé de couverture |
| `initial_0002_1.jpg` | WP_0003 | 0,186 m | valide |

Les quatre JPEG sont entièrement décodables avec FFmpeg et leurs SHA256
correspondent aux métadonnées. Le premier rejet est géométrique ; son fichier
est conservé. Le compteur d'exécution `inspection_waypoints_completed=3` ne
constitue pas à lui seul une preuve de trois positions revalidables.

Le retour du run interrompu finit hors H à environ 6,148 m. Cela ne retire pas
les photographies valides : validation des observations et validation du
retour sont indépendantes.

## Règles vérifiées

La revalidation existante reste stricte :

1. GLB réel, configuration source, document source et profil caméra compatibles.
2. Empreinte du plan et configuration effective valides.
3. Association demande/fichier/run/mission/point/bâtiment/façade/étage cohérente.
4. Clé de couverture stable et translation `world_to_odom` identiques.
5. Pose caméra finie dans `odom`, disponible au timestamp d'exposition exact,
   exposition postérieure à la demande.
6. Écart de pose au point validé ≤ 0,300 m, extrinsèques caméra inclus.
7. SHA256 de l'image et décodage JPEG complet ; pas de preuve via symlink.

Aucun seuil n'a été assoupli et aucun point n'a été crédité uniquement d'après
un compteur ou un ancien rapport sans fichier photo accessible.

## Correction et état actuel

`scripts/navigation/saada_sorties.py` découvre maintenant les plans de sortie,
même en l'absence de statut final, et reconstruit la comptabilité en mémoire à
partir des preuves persistées. Les chemins enregistrés dans le conteneur sont
normalisés vers le dossier réellement découvert. Les motifs d'exclusion ou de
rejet sont écrits dans `revalidation_report.json` et les dossiers historiques
manquants sont signalés au démarrage.

Avant toute réécriture, un snapshot du checkpoint est conservé dans
`revalidation_backups/checkpoint_<sha256>.json`. Les anciennes clés et
observations non revalidables sont conservées séparément ; elles ne suppriment
pas du travail à effectuer. L'import d'un ancien run interrompu ne remplace pas
le verdict de retour du dernier run `182205_62950`.

Un run sans statut final fournit ses observations valides, sans transformer ses
échecs transitoires de stabilisation en exclusions définitives de campagne.

Après audit :

- `completed` : **2 clés**, aux échantillons **0.21428571** et **0.35714286** de
  `SAADA-PREVIEW-42-B13-FAC4`, étage `SAADA-PREVIEW-42-B13-E00`.
- `observations` : **3 images**.
- `historical_acquisitions` : **7 clés historiques**, dont les 2 ci-dessus.
- `unverified_completed_keys` : **5 clés historiques**.
- Points non acquis : **1 626** sur 1 628 ; aucun point marqué définitivement
  inaccessible par cette récupération.
- Le dernier échec de retour reste celui de `182205_62950`, à **7,817 m** du H.

Une reprise à blanc du plan complet génère 24 points et **exclut bien les deux
clés revalidées**. WP_0001, dont la preuve actuelle est hors tolérance, reste à
inspecter. Les audits répétés produisent un checkpoint identique octet pour
octet : pas de doublon d'observation ou de nouvelle sortie historique ajoutée.

Au prochain lancement, à scène/profil et fichiers inchangés, le compteur sera
donc **`acquired=2 remaining=1626`**. Les cinq clés historiques manquantes ne
pourront redevenir acquises qu'après restauration et revalidation de leurs
fichiers, ou après une nouvelle observation valide.

## Preuves conservées et tests

- `before/` : checkpoint et rapports avant réparation, rapports historiques,
  copies des quatre JPEG et sidecars, manifeste SHA256.
- `historical_acquisitions.json` : sept anciennes clés avec provenance.
- `revalidation_report.json` : verdicts par run et par fichier.
- `resume_dry_run.json` : exclusion des clés acquises, vérification de
  l'idempotence et des 27 fichiers d'origine restés inchangés.
- `audit_first.log`, `audit_repeat.log`, `audit_idempotence.log` : audits réels,
  sans démarrage Docker/PX4/Gazebo.

Tests : 6 nouveaux tests de récupération/revalidation, 7 tests de progression
et 12 tests de retour, soit **24 réussis et 1 ignoré** (fixture historique
absente). Compilation Python réussie. Aucun vol n'a été nécessaire.

Commande d'audit reproductible, sans vol :

```bash
python3 scripts/navigation/saada_sorties.py \
  gazebo_simulation/worlds/environments/residence_saada.glb \
  --config config/environments/residence_saada.yaml --audit-only
```

L'audit met à jour la progression revalidée et sauvegarde le checkpoint
précédent ; il ne réécrit ni les photos, ni leurs métadonnées, ni les bags.
