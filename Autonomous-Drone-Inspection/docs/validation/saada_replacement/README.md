# Nouvelle génération Saada — état du remplacement au 6 novembre 2026

**Remplacement non effectué : export GLB couleur requis. L'ancien environnement
et ses réglages locaux restent actifs et inchangés.**

Le dossier vérifié est :
`/mnt/c/Users/elkarmi/ResidenceSaadaSynthetic/saada_20261106_172105_854608`.
Il contient `residence_preview.blend` (18 Mo), `residia_preview.json`,
`residence_preview.glb` (99 Mo), `metadata.json` et `preview_inspection.json`.
Le GLB porte le générateur Khronos glTF Blender I/O v5.2.40.

## Vérifications réalisées

- 16 bâtiments, 224 marqueurs d'appartements et 150 anomalies simulées : les
  références, noms de familles et positions correspondent au **nouveau JSON**.
  Erreur maximale des 224 positions : 0,00000216 m. Voir `source_landmarks.json`.
- `Drone_Landing_Pad`, son anneau et les trois éléments du H sont présents.
- `drone_home.pad_center_m = [54, -44, 0.025]`, repère `blender_world_z_up`.
- Transformation réelle du projet : Blender `[x,y,z]` -> glTF `[x,z,-y]` ->
  rotation `map_pose=[0,0,0,pi/2,0,0]`. Résultat Gazebo prévu :
  **`[54, -44, 0.025]`**. Le centre mesuré des bornes du tapis dans le GLB
  transformé correspond, avec une erreur inférieure au micromètre.
- Le générateur SDF existant ferme les surfaces fines : le dessus des collisions
  du H est à **0,033 m**, au-dessus du tapis visuel à 0,025 m.
- Départ candidat : **`[54, -44, 0.310]`**, soit 0,033 + 0,227 m de décalage
  origine/train utilisé dans le projet + 0,050 m de marge de pose initiale.
- Point de montée et retour candidat : **`[54, -44, 4.5]`**.
- Mission courte candidate : façade droite du bâtiment `preview_B012` / B13,
  point d'observation `[49.05379, -43.62791, 4.5]`. Montée verticale, transit
  vers cette vue, retour et corridor de descente libres dans le contrôle statique
  avec les marges existantes. Le géorepérage candidat conserve les limites
  existantes et étend X jusqu'à 62 m pour inclure le H.

Ces coordonnées ont été vérifiées contre le GLB transformé et le **générateur de
collisions SDF**, pas contre un drone effectivement posé dans Gazebo. Le départ
et l'atterrissage physiques restent à valider. Le contrôleur existant retourne
au `mission.takeoff` configuré avant `AUTO.LAND` ; le candidat utilise donc le
même XY pour le spawn, le retour et l'atterrissage. Aucun contrôleur ni protection
de vol n'a été désactivé.

## Blocage de l'export fourni

Le GLB contient 23 matériaux, **aucune image**, et toutes les façades sont sans
`baseColorFactor` non blanc ni texture. Le matériau `Tapis_drone_orange_preview`
n'a lui non plus ni couleur ni texture : le tapis serait blanc au rendu.
Le matériau gris d'un objet auxiliaire ne compense pas les façades blanches.

L'import réel avec `--apply` a été tenté et refusé **avant toute écriture active** :

```text
ValueError: GLB sans couleurs exportées : matériaux blancs sans baseColorFactor ni texture. Réexporter le nouveau .blend avec export_residence_windows.ps1.
```

Journal : `import_check.log`. Coordonnées, configuration candidate, empreintes
SHA256 et résultat détaillé : `import_check.json`. Le fichier de configuration
candidate est seulement une donnée du rapport : il n'est pas activé.

Blender Linux et le module Python `bpy` ne sont pas disponibles. Blender Windows
est installé mais son lancement depuis cet environnement WSL échoue :

```text
WSL ERROR: UtilBindVsockAnyPort:317: socket failed 1
```

Journal exact : `blender.log`. Aucun fichier du dossier Windows n'a été modifié.

## Export à effectuer dans PowerShell Windows

Le script d'export utilise les couleurs de la scène Blender et cuit les couleurs
procédurales. Il ne sauvegarde pas de modification du `.blend` et n'écrase plus
l'environnement actif. Dossier source obligatoire pour éviter une génération
ancienne par défaut.

```powershell
powershell.exe -ExecutionPolicy Bypass -File "\\wsl.localhost\FedoraLinux-44\home\amine\Project\Autonomous-Drone-Inspection\scripts\simulation\export_residence_windows.ps1" -SourceFolder "C:\Users\elkarmi\ResidenceSaadaSynthetic\saada_20261106_172105_854608"
```

Fichier **exact à produire** :

```text
C:\Users\elkarmi\ResidenceSaadaSynthetic\saada_20261106_172105_854608\residence_saada_colored.glb
```

Équivalent WSL :

```text
/mnt/c/Users/elkarmi/ResidenceSaadaSynthetic/saada_20261106_172105_854608/residence_saada_colored.glb
```

La commande PowerShell reste non exécutée ici à cause du blocage d'interop.

## Import prêt pour le GLB corrigé

Depuis `/home/amine/Project/Autonomous-Drone-Inspection` :

```bash
python3 scripts/simulation/import_saada.py \
  /mnt/c/Users/elkarmi/ResidenceSaadaSynthetic/saada_20261106_172105_854608 \
  --apply --report docs/validation/saada_replacement/import_colored.json

bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

L'importeur vérifie couleurs, tapis et H, transformation, concordance de toutes
les métadonnées Résidia, routes d'inspection et retour. Il installe seulement
après réussite. Il remplace ensemble :

- `gazebo_simulation/worlds/environments/residence_saada.glb` ;
- `gazebo_simulation/worlds/environments/residia_preview.json` issu uniquement du
  dossier de cette nouvelle génération ;
- `gazebo_simulation/worlds/environments/residence_saada.metadata.json`, régénéré ;
- `gazebo_simulation/worlds/environments/residence_saada.export.json` et les
  informations de provenance `residence_saada_source/` ;
- `config/environments/residence_saada.yaml`, en conservant les autres réglages
  locaux, la caméra et l'absence du quadrillage, avec la nouvelle mission courte.

Les fichiers précédents sont sauvegardés dans `rosbags/saada_backup_<date>/`,
hors de l'arborescence parcourue par le menu. Une erreur d'écriture restaure les
fichiers précédents. L'entrée et le nom de la carte restent identiques : aucun
second GLB Saada n'est ajouté au menu. Le profil alternatif `residence_saada_multi`
n'est pas modifié ni validé pour un vol depuis le H par cet importeur.

Les caches sont adressés par SHA256 du GLB. Les huit dérivés de l'ancien Saada
(`475cf410...`) et le SDF runtime qui le référence sont inventoriés dans
`active_assets_before_launch.json`. Ils n'ont pas été supprimés, car l'ancien
modèle reste actif. Après import valide, le lancement normal régénère le cache
visuel du **nouveau hash**, ses collisions et le SDF runtime. Les caches des autres
cartes et les anciennes preuves de mission restent intacts. Cette régénération
n'a pas encore eu lieu puisqu'aucun nouveau modèle valide n'est installé.

## Lancement demandé et étapes effectivement validées

La commande demandée a été exécutée. Comme le remplacement avait été refusé,
elle résout encore l'ancien modèle conservé. Elle s'arrête avant Gazebo :

```text
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
```

Journal : `launch.log`. Code de sortie 1. Aucun décollage, acquisition en vol,
passage devant façade, retour, atterrissage ou export vidéo **nouveau** n'est
validé. L'affichage des rues aménagées et de l'orange du tapis n'est pas validé.

Les empreintes avant/après dans `active_assets_before_launch.json` et
`active_assets_after_launch.json` confirment que le GLB actif, le JSON, les
métadonnées et les deux configurations Saada sont restés inchangés. Les
modifications locales des tours précédents sont conservées.

## Fichiers de code changés et tests

- `scripts/simulation/export_residence_windows.ps1` : export explicite de la
  génération demandée vers un fichier intermédiaire, sans remplacement direct.
- `scripts/simulation/import_saada.py` : contrôle préalable, calcul du home et des
  collisions, mission courte candidate, installation avec sauvegarde/restauration.
- `tests/navigation/test_saada_import.py` : 4 tests passants, dont refus d'un GLB
  blanc même avec `--apply`, détection d'un pad JSON désaligné, calcul depuis les
  collisions et installation/sauvegarde sur une fixture temporaire.
- Ce dossier de rapports et journaux.

La suite stdlib de navigation et les limitations des dépendances sont consignées
séparément dans `tests_navigation.log`. Les tests d'installation sur fixture ne
constituent pas une validation d'import de la scène couleur réelle : celle-ci
n'a pas encore pu être produite.
