# Audit ressources et qualité — Saada, 5 novembre 2026

Exécution analysée : `full_inspection_20261105_175840_16196`.

## Faits mesurés et limites

- WSL expose 24 processeurs logiques et environ 15 Gio de RAM. Les cgroups de
  la session agent indiquent `cpu.max=max 100000` et `memory.max=max` : pas de
  quota à ce niveau. Cela ne prouve pas l'absence de limites WSL/Docker Desktop.
  Aucune mesure de RAM totale Windows n'est disponible.
- Le journal Ogre identifie un AMD Ryzen 9 7845HX et
  `GL_RENDERER = D3D12 (NVIDIA GeForce RTX 4060 Laptop GPU)`.
- `gpu_check.log` confirme PyTorch CUDA sur la RTX 4060. Cela démontre le choix
  du GPU, pas son pourcentage d'utilisation ni une saturation GPU/VRAM.
- L'interface Gazebo est explicitement forcée sur llvmpipe CPU avec quatre
  threads sous WSL lorsque le serveur est sur GPU. C'est un compromis existant
  contre les pertes D3D12 avec deux contextes Ogre. Il peut fortement pénaliser
  l'interface sur cette scène ; aucune mesure passée ne quantifie sa contribution.
- Les réglages OMP/OpenBLAS/MKL à deux threads concernent le pipeline IA ; ils
  ne limitent ni tous les cœurs Gazebo, ni le calcul CUDA. Les augmenter sans
  mesure peut aussi augmenter la contention avec ROS et la physique.
- Les accès Docker et NVML de la session agent sont refusés. Aucun historique
  de pourcentage CPU/GPU, VRAM ou swap sous charge n'a été enregistré pour ce run.
  Il est donc impossible de conclure que le PC est saturé, ou sous-utilisé.

## Qualité et mission

Le flux RGB configuré est 640×480 à 10 Hz simulés, FOV horizontal 1.204 rad.
Les textures du nouvel export sont cuites à 1024 pixels par objet ; demander
TEXTURE_SIZE=4096 conserve ces textures, mais ne recrée pas de détail perdu.
La géométrie visuelle n'est pas décimée ; la simplification est réservée aux
collisions. Le GLB visuel fait environ 262 Mio et le cache collision environ
193 Mio : le cache contient encore des données de matériaux/textures et ne
mesure donc pas à lui seul la complexité géométrique. Aucune baisse de qualité
visuelle n'a été introduite pendant cet audit.

L'image extraite à 20 s de la vidéo est [disponible ici](saada_camera_20261105.png).
Elle est colorée mais sombre, vue près du sol. Des petits artefacts clairs sont
visibles autour des fenêtres ; leur cause exacte (UV, matériaux, surfaces) n'est
pas établie. Il faut examiner des captures de façade en vol avant de choisir une
résolution ou une correction d'export.

Les 4830 poses physiques exportées sont pratiquement constantes : variation Z
inférieure à 1e-6 m. La position MAVROS varie, mais cela ne démontre pas un mouvement
physique. Le décollage reste sous sa cible de 5.31 m et expire après 60 s.
Le run contient 1158 images RGB, aucune capture d'inspection et aucune image
transmise pour inférence par le mécanisme de capture. L'export vidéo est créé ;
l'analyse le refuse car les images sont presque identiques (`0 changed`).
L'échec d'export annoncé ne signifie donc pas que le MP4 est absent.

Le problème de décollage ne peut pas être attribué au manque de ressources à partir
de ces seuls journaux. Il faut examiner notamment les contacts physiques et la
commande de poussée dans Gazebo/PX4. Aucun changement de collision ou contournement
du contrôle d'images immobiles n'a été appliqué. La raison du timeout est désormais
conservée dans le bilan de mission au lieu de `reason=` vide.

Une interface saccadée n'implique pas automatiquement des images RGB dégradées :
les deux rendus utilisent ici des chemins différents. En revanche, faible détail,
artefacts, mauvais cadrage et décalage avec les images d'entraînement peuvent
réduire les performances de détection. Aucune précision YOLO n'est mesurée ici,
puisqu'aucune capture d'inspection n'a été traitée.

## Mesures ajoutées

Le lanceur démarre `scripts/analysis/monitor_resources.py` et l'arrête au nettoyage.
`resources.jsonl` reçoit toutes les dix secondes la mémoire et charge WSL, les
compteurs CPU, les quotas visibles, `docker stats`, les processus les plus coûteux
et l'utilisation NVIDIA/VRAM. Les erreurs de permission sont consignées plutôt
que remplacées par des valeurs inventées. `resources_monitor.log` conserve les
erreurs éventuelles du collecteur. Le relevé de processus `ps` utilise une moyenne
sur la durée de vie du processus ; les valeurs Docker/GPU sont des échantillons.

Test de l'interface sur GPU, sans nouvel export Blender :

```bash
UAS_GZ_GUI_RENDERER=gpu bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Ce mode est une option de diagnostic, non un correctif de décollage validé.
Si les pertes D3D12 documentées réapparaissent, revenir à
`UAS_GZ_GUI_RENDERER=software`. Pour isoler le coût de l'interface tout en gardant
le rendu caméra GPU :

```bash
HEADLESS=1 bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Tests effectués : syntaxe des trois scripts Bash modifiés, compilation Python,
42 tests sécurité et quatre tests santé Gazebo réussis ; collecteur exécuté une
fois et erreurs d'accès Docker/NVML correctement consignées. Ni le double rendu
GPU ni une amélioration de FPS n'ont pu être testés dans la session agent.

## Run 18:10 — attente caméra sans drone

`full_inspection_20261105_181010_18224/px4_gz.log` indique
`must: -c: line 95: syntax error: unexpected end of file`. L'ajout de l'option GUI
avait introduit des guillemets simples dans un bloc déjà délimité par des
guillemets simples. Le shell extérieur était valide, mais le script transmis
à Docker était tronqué avant le lancement PX4.

Correction : transmission du script interne par heredoc littéral à `bash -s`,
sans imbrication de chaînes shell. Un test intercepte le stdin réellement
transmis à Docker et le vérifie avec `bash -n`. Un second test vérifie que
l'erreur exacte du journal interrompt maintenant l'attente caméra ; le contrôle
s'exécute sur le journal hôte avant le contrôle du serveur dans le conteneur.
Les six tests santé Gazebo et 42 tests sécurité passent. Le démarrage réel doit
encore être retesté avec Docker ; cette correction ne résout pas à elle seule
le timeout de décollage observé dans le run précédent.

Les nouveaux relevés montrent, après le démarrage avorté, un conteneur autour
de 1.7 Gio et un GPU à 0 % sans allocation graphique rapportée par NVML. Cela
correspond à une pile graphique/capteurs non démarrée, pas à une saturation GPU.
