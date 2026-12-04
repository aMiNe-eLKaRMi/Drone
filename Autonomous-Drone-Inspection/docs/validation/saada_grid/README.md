# Masquage du quadrillage GUI de Saada

## Inspection

Run examiné : `rosbags/full_inspection_20261105_194446_30822/`.
Son `world.sdf` ne contient ni `<gui>` ni `<scene><grid>`, et le lanceur GUI
exécute `gz sim -g` sans `--gui-config`. La configuration personnelle du client
(normalement `/home/uas/.gz/sim/8/gui.config`) ne peut pas être lue ici, car
l'accès Docker est refusé. Aucun réglage global personnel n'a été modifié.

Le SDF présente un unique maillage visuel de résidence, le cache v4 ; le plan de
secours et les 368 collisions statiques n'ont aucun visuel. Aucun objet du monde
n'a été masqué pour cette correction.

L'image `rgb_before.png`, extraite à 45 s de la vidéo de ce run, a été examinée.
Elle montre la chaussée et ses lignes de stationnement, sans le quadrillage fin
régulier signalé dans la GUI. Cette observation concerne cet extrait, pas une
nouvelle capture après correction.

Le [code Gazebo Sim 8 de RenderUtil](https://github.com/gazebosim/gz-sim/blob/gz-sim8/src/rendering/RenderUtil.cc)
crée la grille lorsque `scene.Grid()` est vrai **et que les capteurs ne sont pas
activés dans ce rendu**. Sa grille de repérage est un visuel de la scène GUI,
placé à z=0.015 m avec un pas de 1 m. Ce mécanisme explique les lignes traversant
la chaussée et leur absence dans le rendu RGB du capteur. Le réglage appartient
à `<scene><grid>`, pas au plugin `MinimalScene`.

## Correction persistante et portée

Les deux profils Saada contiennent désormais :

```json
"rendering": {
  "renderer": "gpu",
  "gui_grid": false
}
```

`scripts/simulation/prepare_world.py` transpose ce réglage dans le SDF utilisé
au démarrage :

```xml
<scene>
  <!-- éclairage, fond et ombres existants conservés -->
  <grid>false</grid>
</scene>
```

Le fichier SDF d'exemple généré est `world_no_grid.sdf`, avec son rapport
`world_preparation.json`. À chaque lancement, le mécanisme existant écrit le
même réglage dans `gazebo_simulation/worlds/custom_inspection_runtime.sdf`, puis
le copie dans le monde PX4 et l'archive dans le run comme `world.sdf`.
Le paramètre est donc reconstruit au lancement, sans dépendre d'un clic dans la GUI.

Les profils des autres environnements n'ont pas `gui_grid` : leur configuration
est conservée. Aucun vertex, matériau, marquage, défaut de façade, collision,
pose ou paramètre de caméra n'est modifié. Les aides GUI ne font pas partie des
captures utilisées par YOLO ; le réglage n'efface donc rien dans ces images.

## Vérifications réellement effectuées

- Trois nouveaux tests : grille désactivée pour les deux profils Saada,
  comparaison de la totalité du SDF avant/après (seul `<grid>` change), et
  comportement Mini City V2 inchangé.
- Cinq tests runtime Saada et six tests de santé Gazebo : **14 tests réussis**,
  voir `tests.log`.
- Compilation Python et `git diff --check` réussis.
- Génération et inspection XML du SDF sans grille réussies.
- Reproduction demandée tentée, trace dans `reproduction.log` :
  `permission denied ... /var/run/docker.sock`.

**Non exécuté :** démarrage Gazebo après correction, contrôle visuel dans la GUI,
et nouvelle capture du flux RGB. Le blocage Docker empêche cette validation ;
aucune disparition observée en direct n'est annoncée.

Commande depuis le dépôt pour appliquer le réglage au prochain lancement :

```bash
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Fichiers de code/configuration modifiés :
`config/environments/residence_saada.yaml`,
`config/environments/residence_saada_multi.yaml`,
`scripts/simulation/prepare_world.py`.
Test ajouté : `tests/navigation/test_saada_grid.py`.
