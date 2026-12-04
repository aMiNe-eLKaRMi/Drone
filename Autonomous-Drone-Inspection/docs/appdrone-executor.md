# Exécuteur WSL AppDrone

`scripts/appdrone_executor.py` reçoit les missions ciblées Saada de l’API AppDrone. Il doit tourner sur l’hôte WSL afin de conserver Docker et Gazebo hors de l’API. L’API appelle `http://host.docker.internal:8765`; chaque requête doit présenter un HMAC avec horodatage et nonce. Le port écoute sur `0.0.0.0` pour être joignable depuis le réseau Docker; les requêtes non signées sont refusées. L’exécuteur conserve les nonces et les missions dans une base SQLite persistante et vérifie les références de cibles à partir de `residence_saada.metadata.json`.

Commande de production :

```bash
cd /home/amine/Project/Autonomous-Drone-Inspection
python3 scripts/appdrone_executor.py \
  --root /home/amine/Project/Autonomous-Drone-Inspection \
  --secret-file /home/amine/Project/AppDrone/data/simulator_executor.secret
```

Pour éviter qu’une fermeture du terminal ne fasse disparaître le port `8765`, le dépôt fournit `deploy/systemd/appdrone-executor.service`. Installation dans FedoraLinux-44 :

```bash
mkdir -p ~/.config/systemd/user
cp /home/amine/Project/Autonomous-Drone-Inspection/deploy/systemd/appdrone-executor.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now appdrone-executor.service
```

Vérification : `systemctl --user status appdrone-executor.service` vérifie le processus. L’endpoint `/health` est authentifié; un `curl` non signé reçoit normalement `403`. Depuis AppDrone, contrôler `GET /api/saada/executor` pour vérifier l’accès authentifié depuis le conteneur API. Le service journalise les transitions sans imprimer le secret. Activer le lingering utilisateur si le service doit survivre à la fermeture de la session WSL.

Ne pas ajouter `--test-point-limit` en production. Cette option ne sert qu’aux validations courtes. L’exécuteur lance `scripts/run_full_inspection.sh` avec le monde Saada, `MISSION_PROFILE=targeted`, `UAS_SIM_SPEED=1`, `HEADLESS=1` et `UAS_GZ_RENDERER=gpu`. Gazebo démarre comme serveur avec le rendu headless; aucun processus GUI n’est lancé. Le lanceur vérifie le renderer actif d’Ogre et interrompt le démarrage avec un diagnostic si celui-ci n’identifie pas la RTX 4060. Le lancement manuel de diagnostic garde le comportement GUI par défaut (`HEADLESS=0`); `HEADLESS=1` permet de demander explicitement le mode serveur seul.

Chaque run ciblé écrit `app_mission.json` avec son UUID. Les fichiers `plan.json`, `navigation_config.json`, `target_manifest.json`, `checkpoint.json`, `live.json` et `stop.request` restent isolés dans `rosbags/app_missions/<uuid>/`. Le wrapper conserve les runs sous `rosbags/full_inspection_*/`. Le checkpoint de la campagne complète demeure indépendant.

Une demande d’arrêt crée `stop.request`. `path_follower` la lit pendant le vol et engage `_begin_return('operator_requested_return_to_H')`; `saada_sorties.py` vérifie aussi ce marqueur avant tout décollage supplémentaire. Aucun arrêt forcé n’est envoyé à Docker. Si l’exécuteur redémarre avec un processus actif, il vérifie le PID et l’UUID de mission; une situation non résolue reste bloquée en `recovery_required` jusqu’à vérification manuelle.

L’API importe un run seulement lorsque `app_mission.json` porte exactement l’UUID de la mission. L’import des captures utilise les sidecars et le waypoint de chaque image, avec une clé incluant le run pour éviter les collisions entre noms de fichiers répétés.
