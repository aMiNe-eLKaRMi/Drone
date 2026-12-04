# Routes Saada : comparaison du fichier et du chargement Gazebo

Analyse du run `full_inspection_20261105_192543_27571` et de son `world.sdf`.
Les mesures et la coupe sont dans [road_surfaces.json](road_surfaces.json) et
[road_surfaces.svg](road_surfaces.svg). La coupe est un diagnostic géométrique,
avec une échelle verticale exagérée, pas une capture de rendu Gazebo.

## Hauteurs réellement présentes

| Surface | Sommet dans Gazebo monde | Terrain au même endroit | Écart |
|---|---:|---:|---:|
| Rue_courbe_0 | 0.012 m | -0.005 m | +17 mm |
| Rue_courbe_1 | 0.012 m | -0.005 m | +17 mm |
| Rue_courbe_2 | 0.012 m | -0.005 m | +17 mm |
| Voie_transversale | 0.0275 m | -0.005 m | +32.5 mm |
| Voie_transversale.001 | 0.0275 m | -0.005 m | +32.5 mm |

Ces valeurs viennent d'intersections avec les triangles, après les transformations
des nœuds et la rotation X de +π/2 utilisée dans le SDF. Le terrain est fermé entre
z=-0.355 et -0.005. Le modèle visuel a une translation nulle et une échelle 1.
Le plan de secours à z=-0.05 et les collisions statiques n'ont aucun visuel : ils
ne peuvent pas couvrir les routes d'une autre couche de terre.
`world_to_odom` concerne la navigation, pas le placement du maillage affiché.

Le dernier run chargeait exactement :

```text
file:///home/uas/rosbags/map_cache/custom_map_475cf410b194d0ad4643837d9e45a8fa3a9221b16cdc9e250765d55e8a7dddb5_quality_v3_4096.glb
```

Le cache v3 conserve donc les hauteurs source ; aucune route n'a été descendue
sous le terrain pendant sa préparation.

## Défaut d'orientation

Les trois objets `Rue_courbe_*` sont des plans de quatre sommets/deux triangles,
sans épaisseur, et les six triangles sont orientés vers **-Z** dans Gazebo.
Les normales des sommets vont aussi vers le bas. Les deux voies transversales
sont des volumes dont le dessus est déjà orienté vers le haut.

Le GLB déclare `doubleSided=true` pour ces matériaux opaques. Blender peut montrer
le dos du plan. Dans le [chargeur Assimp de gz-common 5](https://github.com/gazebosim/gz-common/blob/gz-common5/graphics/src/AssimpLoader.cc),
la lecture de `AI_MATKEY_TWOSIDED` dans cette branche est liée au cas alpha MASK.
Il n'est donc pas robuste de compter sur cette propriété pour afficher depuis
le dessus un plan routier opaque orienté vers le bas. La version exacte du
binaire dans le conteneur reste inaccessible ici ; l'effet de culling dans la GUI
est une explication à confirmer par le rendu après correction, pas une nouvelle
mesure effectuée dans Gazebo.

L'image RGB extraite du dernier enregistrement a également été examinée : elle
montre le sol et les places de stationnement, mais sa caméra vise la façade et ne
constitue pas une vue aérienne de toutes les rues. Aucune capture GUI aérienne
n'est disponible dans les fichiers de ce run. Elle ne permet pas de mesurer
visuellement une hauteur de 17 mm ni de conclure à un décalage global du terrain.

## Correction préparée

`prepare_glb.py --orient-roads-up` corrige uniquement le sens des indices et les
normales des trois plans horizontaux. Les sommets, hauteurs, UV, images et matériaux
ne sont pas déplacés ni recolorés. Des accessors et bufferViews privés sont créés :
les trois rues partageaient leurs indices avec un même accessor, qui reste intact.
Les défauts et repères des bâtiments sont inchangés. La déduplication des 64 copies
de façade identiques reste active et indépendante de cette correction.

Le nouveau cache **quality_v4_4096.glb est déjà construit** dans le dépôt. Le lanceur
le sélectionne automatiquement ; il n'utilise plus le cache v3 pour les nouveaux
runs. Un manifeste `.roads.json` accompagne le cache et est archivé dans chaque run
sous `visual_road_orientation.json`. Le GLB source et le .blend source restent intacts.

Les sondes du cache v4 donnent les mêmes hauteurs et des normales +Z pour les trois
rues. Les images n'ont pas besoin d'être réexportées depuis Blender. L'exporteur
Blender a également été adapté pour orienter ces routes vers le haut en mémoire
avant un éventuel futur export ; il ne sauvegarde jamais le .blend source.
Cette adaptation Blender compile mais n'a pas été exécutée ici.

```bash
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Le rendu GUI et RGB après cette correction v4 reste à vérifier dans Gazebo.
L'accès au moteur Docker de la session agent est refusé ; aucune nouvelle capture
Gazebo après correction n'est présentée comme exécutée.

## Ce que confirme le dernier run fourni

`run_status.json`, `mission_summary.json` et `validation.json` confirment désormais :
mission COMPLETE, un point d'inspection terminé, une capture valide pour YOLO,
couverture vérifiée, drone posé/désarmé, aucune erreur critique et export réussi.
Le MP4 comporte 885 frames décodées, dont 842 changent, pour environ 88.5 s.
Ce succès concerne le run avec le cache v3, avant la présente correction de rendu.
L'ancien diagnostic de décollage non validé est donc dépassé par cette nouvelle
preuve de vol fournie par l'utilisateur. Le rendu des routes reste un sujet séparé.

Tests locaux : trois nouveaux tests pour les hauteurs, l'orientation, les données
partagées et la non-régression Mini City V2. Les 70 tests locaux précédents ont été
relancés avec eux ; voir `road_tests.log`. La suite ROS complète n'est pas disponible.

Fichiers de cette correction : `scripts/simulation/prepare_glb.py`,
`scripts/run_full_inspection.sh`, `scripts/simulation/export_residence_blender.py`,
`scripts/analysis/audit_road_surfaces.py`, `tests/navigation/test_road_orientation.py`,
les présents rapports et la documentation de la résidence.
