# Résidence Saada — diagnostic, corrections et validation

**Mise à jour :** le run utilisateur `192543_27571` fourni ensuite valide la mission
courte, la capture, l'atterrissage et l'export. Voir [l'analyse des routes](ROAD_SURFACES.md)
pour cette preuve et la correction de rendu v4. Les limites ci-dessous décrivent
l'état lors du précédent audit.

## État lors du précédent audit

Les modifications locales antérieures sont conservées. Aucun reset, checkout,
commit ou suppression de run n'a été effectué. Le GLB source et les références
Résidia ne sont pas réécrits.

**Les critères de vol ne sont pas encore validés.** La commande de reproduction
Saada et celle de Mini City V2 ont été exécutées dans cette session, mais s'arrêtent
sur `permission denied ... /var/run/docker.sock`. L'exécution Docker hors sandbox
a également été rejetée par la politique d'approbation automatique. Les traces
exactes sont dans `reproduce_saada.log` et `reproduce_mini_city.log`.
Blender Windows n'est pas exécutable dans cette session WSL isolée ; ni comparaison
rendue Blender/réimport, ni nouvel essai GUI ou Ctrl+C en vol ne sont déclarés réussis.

Le dépôt contient les corrections candidates et leurs tests hors simulation.
Le blocage de contact identifié doit être confirmé par un essai moteur physique :
les anciens bags ne contiennent pas les contacts ni les commandes de moteurs.

## Causes et preuves

### Décollage : commande et temps simulé contrôlés, collision suspecte

Run Saada : `rosbags/full_inspection_20261105_181621_20373/`.

- Spawn demandé par le profil : (-36,-31,0.55), transmis à PX4 et au SDF.
- Pose Gazebo mesurée au repos : (-35.999831,-31.002367,-0.017003).
- Pose locale MAVROS : (0.101368,-0.048304,2.034634).
- `frame_alignment.log` donne l'offset (36.101199,30.954063,2.051637).
- La cible de décollage est donc en odom à z=6.551637, soit 4.5 m au-dessus
  du zéro source translaté. L'adaptateur `navigation_frames.py` convertit ensuite
  les consignes physiques en ENU local MAVROS. Les consignes enregistrées ont
  des Z entre 5.433214 et 6.458255 m ; elles ne restent pas à zéro.
- Armement et OFFBOARD sont confirmés dans `navigation.log`, et PX4 signale
  `Takeoff detected`. Les images restent néanmoins quasi identiques et la pose
  physique varie de moins de 1e-6 m verticalement. Le timeout n'est pas une preuve
  d'absence de consignes ni d'un capteur RGB absent.
- Le facteur temps réel enregistré est 0.998632 et le RGB est à 10.002 images/s
  simulées. Une simulation globalement figée ou dix fois trop lente n'explique
  donc pas ce décollage raté. Le timeout de 60 secondes n'a pas été augmenté.

`ground_probe.json` est une intersection des triangles réels, pas seulement une
boîte englobante. Au spawn, `Rue_courbe_0` n'a qu'une surface à z=0.012 orientée
vers le bas ; le terrain fermé va de -0.355 à -0.005. La même route est présente
dans l'ancien cache de collision. Ce sol sans épaisseur et à normale inversée est
un défaut confirmé de représentation de collision, compatible avec un blocage par
contact. **Le lien causal physique reste à tester**, car ni contacts ni poussées
moteur ne figurent dans ces bags. L'origine d'un modèle peut aussi être sous ses
patins : sa seule valeur Z négative ne prouve pas une pénétration.

Correction : le profil Saada utilise maintenant `physics.collision_mode=static_boxes`.
`prepare_world.py` produit 368 boîtes statiques distinctes à partir des bornes des
primitives GLB, avec leur pose **Gazebo monde**, sans ajouter l'offset odom.
Les surfaces horizontales sans épaisseur deviennent des dalles de 5 cm sous leur
sommet mesuré ; la route conserve donc son dessus à z=0.012. Les obstacles
extérieurs, façades, détails et jardinières sont réservés de manière conservatrice.
Les concavités/intérieurs de bâtiment ne sont pas des passages autorisés ; ces
boîtes ne conviennent pas à une mission intérieure. Le visuel reste séparé.

L'ancien cache collision faisait 201 801 044 octets et 1 195 278 triangles.
Le SDF candidat fait environ 76 Kio et ne charge aucune texture pour ses boîtes.
Cette réduction de complexité est mesurée hors simulation ; **aucun gain CPU/FPS
après correction n'a encore été mesuré**.

### Alignement de repères

L'ancien alignement comparait une médiane MAVROS déjà collectée à une lecture
Gazebo ultérieure. Les headers MAVROS enregistrés utilisent l'époque murale,
alors que les poses Gazebo sont estampillées en secondes simulées : comparer
numériquement ces stamps comme une horloge unique est incorrect.

La nouvelle collecte apparie `/uas1/local_position/pose` et `/gazebo/dynamic_pose`
par réception monotone à moins de 100 ms, exige au moins dix paires et vérifie
posé/désarmé, proximité du spawn et cohérence de cap. Les résidus sont contrôlés
par rapport au spawn et non à l'origine monde. Ce sont des paires à réception
bornée pendant un état au repos, pas une synchronisation matérielle d'exposition.
Le nombre et le décalage maximal de réception sont stockés dans le profil effectif.

Toute la géométrie de navigation, la géofence, les altitudes d'inspection et le
sol sont translatés ensemble. Le plafond de vol conserve sa hauteur de 7 m par
rapport au sol source translaté, au lieu d'une limite odom absolue de 7 m.
Les métadonnées du run sont régénérées après alignement, sans modifier le JSON
source, et les captures enregistrent `map_pose` et `world_to_odom` effectifs.
`/gazebo/dynamic_pose` est désormais aussi enregistré dans le bag.

### Mission legacy remplacée

`legacy_facade` provenait directement du profil Saada (`coverage_mode=facade`).
Le chargeur ne reconnaissait pas les bâtiments car le planificateur attendait
les noms `Building*` de Mini City V2.

Le planificateur existant est maintenant étendu aux références Résidia vérifiées.
Les volumes de chaque bâtiment sont calculés depuis ses nœuds Details/Facade/
Doublage du GLB. Les références de façade sont rattachées aux côtés géométriques
mesurés ; aucune coordonnée ni aucun waypoint de Mini City n'est repris.

- Profil court par défaut : B01, FAC1, un point à 4.5 m, puis retour et atterrissage.
- Profil `residence_saada_multi.yaml` : B01, deux façades, deux hauteurs
  (4.5 et 6.5 m), deux échantillons par façade, huit points.

`short_preflight.json` valide un trajet ; `multi_preflight.json` en valide huit,
sans vue indisponible. Il s'agit du calcul géométrique et de planification, pas
d'une réalisation des captures ou d'une fin de mission sous Gazebo.
Mini City V2 conserve son mode buildings, ses noms et son maillage de collision.
Le run historique Mini City avait 99 routes validées et une capture ; il a été
interrompu, et ne démontre pas une inspection complète réussie.

## Rendu et intégrité du GLB

Le visuel historique chargé provenait de :

```text
rosbags/map_cache/custom_map_475cf410b194d0ad4643837d9e45a8fa3a9221b16cdc9e250765d55e8a7dddb5_quality_v2_4096.glb
```

`visual_integrity.json` compare le source à ce cache : 1 366 974 triangles dans
chacun, accessors et leurs données binaires identiques, normales/UV incluses,
matériaux, samplers et 174 images embarquées identiques. La préparation précédente
n'avait donc pas dégradé ces données. La rotation X=+π/2 et l'échelle (1,1,1)
sont inchangées. Les 224 repères Résidia concordent à environ 2.16e-6 m.

Une autre anomalie du modèle est maintenant démontrée : les 64 `Doublage_*`
coïncident exactement avec leurs `Facade_*`. Les positions, normales, UV, indices,
transformations monde et pixels de texture sont identiques. Par exemple les deux
surfaces B000_0 traversent le même point à y=-38.283981 sans séparation.

La nouvelle préparation `quality_v3` retire **seulement ces copies de dessin opaques
strictement identiques**. Elle conserve les nœuds, leurs noms et leurs propriétés,
tous les matériaux, textures, et les données des sommets/normales/UV. Une différence
de rugosité suffit à empêcher la suppression, test à l'appui. Les défauts uniques
de façade ne sont pas retirés. Le source GLB n'est pas modifié.
Le candidat visuel contient 733 782 triangles, soit 46.3 % de triangles de dessin
supprimés parce que redondants. `visual_duplicates_removed.json` liste les 64 paires ;
`visual_candidate_integrity.json` confirme que les accessors et images sont préservés.
Les caches v2 restent présents ; la nouvelle version de clé impose de préparer v3.

**L'effet sur les ombres/contours est encore à comparer en rendu.** Il n'a pas été
attribué arbitrairement au depth buffer, à l'anticrénelage ou à une couleur de fond.
Aucun changement aveugle de géométrie unique, éclairage ou résolution n'a été fait.

`saada_rgb_before.png` est extrait du run Saada : certains contours blancs sont
présents dans le RGB, donc ne peuvent pas être uniquement des aides GUI.
Les marques de stationnement y sont de la géométrie du décor. Aucune capture GUI
comparative n'est jointe aux fichiers accessibles de cette session ; la grille
signalée par l'utilisateur ne peut donc pas être attribuée avec certitude à la
GUI ou au modèle depuis cette seule image. La grille GUI n'est pas ajoutée au SDF
par nos scripts. Les couches de collisions doivent aussi être vérifiées dans la GUI.

Pour distinguer les matériaux Blender de ceux du GLB, un outil de double rendu
est prêt : `scripts/simulation/compare_residence_blender.py`. Il conserve le monde,
les lumières, la caméra et le view transform entre le .blend et le GLB réimporté,
avec `camera.json` décrivant la pose. Il ne sauvegarde jamais le .blend d'origine.
Il n'a pas été exécuté faute d'accès à Blender.

## Ressources : valeurs réellement enregistrées

Ces deux runs ont des missions et durées différentes : **ce n'est pas un benchmark
A/B à charge identique**. Les fichiers JSON contiennent les séries et leurs limites.
Les médianes incluent démarrage et arrêt ; les CPU Docker sont en pourcentage
multicœur (100 %=un processeur logique), pas en pourcentage des 24 threads.

| Mesure historique | Saada | Mini City V2 |
|---|---:|---:|
| Temps simulé enregistré | 117.972 s | 69.032 s |
| Temps mural correspondant | 118.134 s | 69.286 s |
| Facteur temps réel moyen | 0.9986 | 0.9963 |
| RGB par seconde simulée | 10.002 | 9.995 |
| CPU Docker médian / max | 621 % / 1228 % | 414 % / 1101 % |
| Mémoire conteneur maximale | 11.59 Gio | 4.78 Gio |
| GPU médian / max | 26 % / 41 % | 0.5 % / 13 % |
| VRAM maximale rapportée | 1759 Mio | 1761 Mio |
| RAM WSL disponible minimale | 2.81 Gio | 9.34 Gio |
| Swap utilisée maximale | ~0.6 Mio | ~0.6 Mio |
| Vidéo décodée | 1180 images, 118.130 s | 690 images, 69.305 s |
| Captures d'inspection | 0 | 1 |

Le matériel rapporté est Ryzen 9 7845HX, 24 threads exposés, RTX 4060 Laptop à
8188 Mio, et environ 15.23 Gio visibles dans le conteneur. Le journal Ogre indique
D3D12 (RTX 4060), et PyTorch confirme CUDA. Le script impose encore par défaut la
GUI llvmpipe CPU limitée à quatre threads pour éviter un problème D3D12 antérieur
avec deux contextes Ogre. L'option GPU GUI reste disponible ; aucun FPS GUI n'est
inventé, ni aucun gain lié à cette option déclaré mesuré.

Le dépôt ne fixe pas de quota CPU/RAM au service sim_stack. Les cgroups de la
session agent indiquent max ; les quotas réels du conteneur ne sont pas lisibles
ici à cause du refus Docker. Le collecteur réessaie après démarrage et enregistre
les cgroups et `df -T` dans les prochains runs. Le dépôt et les caches sont sur
`/dev/sdd`, ext4 ; `/mnt/c` est un montage 9p séparé. Le GLB utilisé au runtime est
la copie Linux, sans lecture permanente de l'export Windows.

Il n'y a pas de preuve de VRAM saturée ni de swap massif dans ces runs. Il n'est
pas justifié d'allouer aveuglément plus de RAM ou tous les threads à l'IA.
Aucune modification de `.wslconfig` n'a été appliquée ni recommandée sans connaître
la RAM physique Windows ; sa valeur actuelle n'est pas accessible depuis cette
session. Préserver la marge Windows est préférable à masquer un défaut de modèle.

Les nouveaux relevés incluent `/world/custom_inspection_runtime/stats`, des étapes
horodatées `stages.jsonl`, les ressources, et le temps de prédiction+transfert YOLO
`[YOLO_TIMING]`. Cette dernière valeur est un temps mural de traitement, pas une
mesure isolée du kernel CUDA. Les mesures FPS GUI et depth manquantes restent à
faire en direct. Les essais simulation seule/caméra/YOLO/enregistrement et leur
comparaison avant/après n'ont pas pu être exécutés avec Docker bloqué.

## Enregistrement et export

`export.log` Saada ne montre ni erreur de chemin ni absence d'images/encodeur :
un MP4 est écrit puis l'analyseur lève une erreur « stayed identical while the
vehicle moved ». Le mouvement utilisé était celui de l'estimateur MAVROS, dont
l'origine/altitude dérive, alors que le drone physique et la caméra ne bougent pas.
`ffprobe -count_frames` a décodé les 1180 images et confirmé 118.129943 s.

La fermeture des recorders avant export est conservée, avec SIGINT et attente de
fin ; les Ctrl+C répétés sont désormais ignorés pendant le nettoyage pour éviter
d'interrompre la finalisation. L'analyseur distingue la validité du MP4 et la qualité
stationnaire du flux, en utilisant la pose physique disponible plutôt que la seule
dérive MAVROS. Il conserve les échecs si aucune image n'est décodable ou si le
nombre de frames relues diffère. `analysis/video_quality.json` et `run_status.json`
séparent mission réussie, arrêt opérateur, navigation échouée, démarrage échoué,
absence de bag finalisé et échec d'encodage. Cela ne transforme pas une mission
ratée en succès ni ne déclare YOLO évalué sur des images jamais capturées.

Trois tests couvrent absence d'images, vidéo tronquée et vidéo immobile lisible.
Le statut Ctrl+C est testé hors ROS ; **la fermeture d'un nouveau bag sous Ctrl+C
et l'export de la mission corrigée ne sont pas encore testés en direct**.

## Tests exécutés et blocages

Voir `local_tests.log` : 76 entrées de test, 70 réussies, quatre ignorées parce
qu'elles exigent ROS et deux erreurs d'import (`pytest`, `geometry_msgs` absents).
Ce n'est pas une suite complète verte. Cinq fonctions de test de couverture Mini
City exécutables sans ROS ont aussi été lancées séparément et réussissent.
Les scripts Python modifiés compilent et les scripts Bash passent `bash -n`.
`git diff --check` passe.

Les nouveaux tests vérifient les collisions primitives du GLB réel, le maintien
du chemin Mini City, les plans Saada court/multi, les références exactes Résidia,
la translation des altitudes et des métadonnées du run, l'appariement temporel,
le refus des sources incohérentes, les statuts indépendants d'export et les 64
copies visuelles strictement identiques. Ils ne simulent pas les contacts DART.

## Commandes de validation sur la machine avec accès Docker

Mission courte, inchangée côté utilisateur :

```bash
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Il faut obtenir : `collision_mode=static_boxes`, un plan d'une vue, décollage
physique, capture RGB-D, traitement, retour et atterrissage, puis MP4 et rapport.
Les fichiers `world.sdf` et `world_preparation.json` archivent exactement les URI
et boîtes du run. Le visuel pointe vers `quality_v3`, la physique vers les boîtes.

Ensuite, seulement après succès de la mission courte :

```bash
ENVIRONMENT_CONFIG=config/environments/residence_saada_multi.yaml bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Comparer la même mission courte avec et sans GUI, en conservant les autres options :

```bash
HEADLESS=1 bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
UAS_GZ_GUI_RENDERER=gpu bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Le GPU GUI est une option, pas une obligation : revenir à software si les pertes
de périphérique D3D12 réapparaissent. Ne pas augmenter résolution/cadence avant
ces relevés ; 4096 dans le lanceur ne recrée pas le détail des atlas exportés à 1024.

Test Ctrl+C : interrompre une fois après réception RGB, attendre la finalisation,
puis contrôler `run_status.json`, `video_quality.json`, la présence de metadata.yaml
et le nombre de frames relues. Rejouer Mini City V2 séparément :

```bash
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/moroccan_mini_city_v2.glb
```

Audit hors ROS et plans locaux :

```bash
python3 scripts/navigation/preflight_city_coverage.py config/environments/residence_saada.yaml --output /tmp/saada_short.json
python3 scripts/navigation/preflight_city_coverage.py config/environments/residence_saada_multi.yaml --output /tmp/saada_multi.json
python3 scripts/analysis/audit_saada_run.py rosbags/full_inspection_20261105_181621_20373 --output /tmp/saada_audit.json
python3 -m unittest discover -s tests/navigation -p test_saada_runtime.py -v
python3 -m unittest discover -s tests/navigation -p test_glb_draw_dedup.py -v
```

Comparaison Blender, depuis PowerShell Windows (adapter uniquement le chemin
Blender si besoin ; sortie dans le dépôt, source .blend intacte) :

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe' --background 'C:\Users\elkarmi\ResidenceSaadaSynthetic\saada_20261105_172751_717333\residence_preview.blend' --python '\\wsl.localhost\FedoraLinux-44\home\amine\Project\Autonomous-Drone-Inspection\scripts\simulation\compare_residence_blender.py' -- --glb '\\wsl.localhost\FedoraLinux-44\home\amine\Project\Autonomous-Drone-Inspection\gazebo_simulation\worlds\environments\residence_saada.glb' --output '\\wsl.localhost\FedoraLinux-44\home\amine\Project\Autonomous-Drone-Inspection\docs\validation\saada_blender_comparison'
```

Le défaut de rendu ne doit pas être considéré entièrement résolu avant de comparer
ces deux rendus et les captures Gazebo de la même pose. La commande accepte aussi
`--position X Y Z --yaw ANGLE` pour reprendre une pose caméra mesurée en monde Blender.

## Fichiers concernés par cette intervention

- `config/environments/residence_saada.yaml` : collisions et mission courte calculée.
- `config/environments/residence_saada_multi.yaml` : mission de huit vues.
- `scripts/simulation/prepare_world.py` : SDF et collisions primitives séparées.
- `scripts/simulation/prepare_glb.py` : copies visuelles opaques identiques uniquement.
- `scripts/navigation/city_coverage.py` : bâtiments/façades Résidia calculés depuis le GLB.
- `scripts/simulation/align_navigation_frame.py` : poses appariées, altitudes et snapshot.
- `scripts/simulation/residence_metadata.py` : régénération depuis le snapshot source inchangé.
- `scripts/navigation/path_follower.py` : contexte de capture lié à la vue et au repère effectif.
- `scripts/run_full_inspection.sh` : caches v3, préparation SDF, plafond covariant,
  étapes, bag brut de poses, protection de fermeture et statuts d'export.
- `scripts/analysis/analyze_rosbags.py` : MP4 valide séparé de l'immobilité du flux.
- `scripts/analysis/write_run_status.py` : statuts indépendants.
- `scripts/analysis/monitor_resources.py` : RTF et limites/montages du conteneur.
- `src/uas_earthen_inspection/uas_earthen_inspection/detection_node.py` : temps YOLO journalisé.
- `scripts/analysis/{audit_saada_run,compare_glb_assets,probe_glb_support}.py` : preuves reproductibles.
- `scripts/simulation/compare_residence_blender.py` : comparaison de rendu à caméra identique.
- `tests/navigation/{test_saada_runtime,test_glb_draw_dedup,test_video_export_status}.py`
  et `test_frame_alignment.py` : tests des corrections.
- `docs/residence_saada.md` et ce dossier : commandes, mesures et preuves.

Les fichiers déjà modifiés avant cette intervention, y compris exporteur Blender,
bridge de capture, options GUI et contrôles de santé, sont conservés.

Commande des 70 tests disponibles sans ROS (résultat `available_tests.log`) :

```bash
PYTHONPATH=tests/navigation python3 -m unittest test_safety test_frame_alignment test_gazebo_health test_residence_saada test_saada_runtime test_glb_draw_dedup test_video_export_status -q
```

Le Mini City historique ne contient aucun message `/inspection/inference_result`
enregistré malgré sa capture RGB ; aucune latence YOLO historique n'est déduite
de cette capture unique. Les nouveaux temps sont journalisés lors des prochains
traitements réels et ne sont pas inventés à partir de la cadence RGB.

Contrôle supplémentaire des attributs : 3 978 328 normales et autant d'UV ont
été vérifiés dans les maillages source, sans valeur non finie ; l'écart maximal
à une normale unitaire est 1.50e-7. Le candidat conserve des attributs finis et
unitaires. Le défaut de normale de la route concerne le sens des triangles,
pas des NaN ou des normales dénormalisées.

Le cache visuel v3 a aussi été construit **sur le système de fichiers Linux**
dans cette session avec le préparateur local, sans Blender ni Docker. Il est
prêt à être réutilisé au prochain lancement. Le rapport de déduplication est
copié dans chaque nouveau run (`visual_deduplication.json`), même sur un cache hit.
`collision_candidate.sdf` est un exemple concret utilisant l'URI réelle du cache,
contrôlé par le parseur XML et les tests ; il n'a pas été chargé par Gazebo ici.
