# AppDrone et inspections Saada

## Démarrage

Le simulateur est piloté par un exécuteur Python exécuté dans WSL sur l’hôte. L’API AppDrone lui envoie des requêtes JSON signées HMAC, avec un identifiant de mission et des références de cibles. Le navigateur ne transmet ni commande shell ni chemin. L’accès Docker reste dans l’exécuteur; l’API ne monte pas le socket Docker.

Créer le secret uniquement s’il n’existe pas déjà, puis démarrer AppDrone :

```bash
cd /home/amine/Project/AppDrone
if [ ! -s data/simulator_executor.secret ]; then
  umask 077
  python3 -c 'import secrets; open("data/simulator_executor.secret", "wb").write(secrets.token_bytes(48))'
fi
docker compose up -d --build
```

Dans un autre terminal WSL, démarrer l’exécuteur en mode normal, sans limite de points :

```bash
cd /home/amine/Project/Autonomous-Drone-Inspection
python3 scripts/appdrone_executor.py \
  --root /home/amine/Project/Autonomous-Drone-Inspection \
  --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret
```

Ouvrir `http://localhost:8080`, se connecter comme administrateur, puis choisir **Résidence Saada**. Le service doit afficher « Exécuteur WSL — Disponible ». Depuis AppDrone, préparer une mission, vérifier les cibles et les points affichés, puis lancer le vol. Les sorties AppDrone utilisent SPEED=1 et Gazebo visible.

Le lancement CLI existant reste disponible, par exemple :

```bash
cd /home/amine/Project/Autonomous-Drone-Inspection
bash scripts/run_full_inspection.sh
```

## Sélection, file et reprise

L’API accepte seulement des références de résidence Saada validées dans l’inventaire importé. L’exécuteur construit le plan depuis les identifiants de bâtiments, façades, étages et appartements présents dans les métadonnées du simulateur. Les points partagés sont dédupliqués; les transits sont conservés séparément des points photo. Une sélection d’appartement sans lien fiable vers une vue est refusée avec sa raison.

Les demandes et l’état sont stockés dans `Autonomous-Drone-Inspection/rosbags/app_missions/executor.sqlite3`. Chaque mission possède son plan, sa configuration, son checkpoint ciblé, son manifeste, son éventuelle demande d’arrêt et son état live sous `rosbags/app_missions/<mission-id>/`. Le checkpoint de campagne complète n’est pas utilisé par les missions ciblées. L’exécuteur n’autorise qu’un vol à la fois. Les nouvelles demandes sont mises en file et les requêtes répétées sur le même identifiant sont idempotentes. Après un redémarrage, un vol encore actif est vérifié; un état ambigu devient « Vérification nécessaire » et n’est pas relancé automatiquement.

**Arrêter et revenir au H** écrit une demande coopérative. Le contrôleur consomme cette demande et utilise son retour existant. Aucun processus, conteneur ou enregistrement n’est tué par le bouton. L’atterrissage, la distance au H, les captures et l’état d’export sont présentés séparément du résultat d’inspection.

## Données et accès

Les captures sont liées au run par son manifeste contenant l’identifiant de mission. L’import est répétable et idempotent; il ne sélectionne jamais le dossier le plus récent par défaut. Les photos et métadonnées sont regroupées à partir de leur waypoint et de leurs propres références. Les détections brutes restent distinctes des candidates à vérifier et des anomalies confirmées. Une attribution d’appartement ambiguë demeure « À confirmer ».

Les clients ne reçoivent que les inspections, rapports et rendez-vous rattachés à leurs associations d’appartements. L’envoi des rapports conserve l’étape de prévisualisation et de vérification des destinataires. Utiliser la prévisualisation ou un destinataire de test pour valider un envoi.

## Vérifications navigateur

Les tests navigateur sont dans `frontend/e2e/`. Pour les exécuter contre un environnement isolé, démarrer celui-ci avec `docker-compose.test.yml`, laisser l’exécuteur dans une session WSL séparée et utiliser Chromium visible :

```bash
cd /home/amine/Project/AppDrone/frontend
E2E_HEADFUL=1 E2E_BASE_URL=http://localhost:8081 \
  npx playwright test --reporter=line
```

`--test-point-limit` sur l’exécuteur est réservé aux essais courts. Ne pas le laisser actif pour une campagne réelle. Les preuves navigateur et les journaux de simulation doivent être conservés avec l’identifiant de mission correspondant.
