# Résidence Saada

Le [rapport de diagnostic et validation](validation/saada_audit/REPORT.md) détaille
les preuves, les corrections, les fichiers concernés et les essais encore bloqués.
Les modifications locales et le GLB source sont conservés.

```bash
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Le profil court utilise le planificateur de ville avec les références Résidia
et un point devant B01/FAC1 à 4.5 m. Le nouveau monde sépare le visuel et les
368 collisions statiques primitives. La préparation visuelle v4 retire seulement
64 copies opaques strictement identiques de façade ; textures et défauts uniques
restent inchangés. Les métadonnées sont générées automatiquement et leur repère
est mis à jour après l'alignement avec PX4.

Le run utilisateur `full_inspection_20261105_192543_27571` confirme maintenant
la mission courte terminée, une capture valide pour YOLO, l'atterrissage désarmé
et une vidéo de 885 images. Les variantes multi et Ctrl+C restent à vérifier.
La [correction du rendu des routes](validation/saada_audit/ROAD_SURFACES.md) utilise
le nouveau cache v4 : trois plans sont orientés vers le haut, sans déplacement.
Son résultat visuel après correction reste à vérifier dans Gazebo ; la session
agent ne dispose pas d'accès au moteur Docker.

Après succès de la mission courte, tester deux façades et deux hauteurs :

```bash
ENVIRONMENT_CONFIG=config/environments/residence_saada_multi.yaml bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Pour isoler le coût de la GUI tout en gardant le rendu caméra :

```bash
HEADLESS=1 bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Les prochains runs écrivent `stages.jsonl`, `resources.jsonl`, `world.sdf`,
`world_preparation.json`, `analysis/video_quality.json` et `run_status.json`.
Une vidéo immobile lisible est distincte d'une mission réussie. L'état de mission
et celui de l'export restent séparés. Le profil Mini City V2 reste disponible.

Le GLB actuel vient du .blend du dossier Windows `saada_20261105_172751_717333`.
Son JSON Résidia conserve la résidence, 16 bâtiments, 64 façades, 56 étages,
224 appartements et 150 anomalies simulées, séparées des prédictions YOLOv11.
Aucune notification ni association automatique de client n'est déclenchée.
