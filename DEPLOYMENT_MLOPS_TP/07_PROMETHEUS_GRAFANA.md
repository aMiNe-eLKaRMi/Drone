# 07 – Prometheus et Grafana

Démarrage : `monitoring/scripts/start.sh`. Prometheus : <http://localhost:9090>. Grafana : <http://localhost:3000> (utilisateur `admin`, mot de passe dans `~/.config/residia-mlops/grafana_password`).

| Cible | Contenu |
|---|---|
| `residia-inference` | prédictions, classes, durée, erreurs, version du modèle, mémoire |
| `residia-api` | requêtes, durées, erreurs de l'API de validation |
| `residia-exporter` | CPU, RAM, GPU, conteneurs, missions, batterie, exécuteur, MLflow |
| `residia-probe` | site public, API publique et inférence vus de l'extérieur |
| `residia-inference-azure` | prête ; la cible est ajoutée à la création de l'App Service |

`/metrics` exige un jeton et n'est pas relayé par Nginx. Aucune étiquette ne contient d'identifiant, de nom ou d'adresse e-mail.

## Tableaux de bord

Générés par `grafana/build.py`, chargés automatiquement au démarrage : [vue globale](evidence/grafana/dashboard_overview.png), [backend](evidence/grafana/dashboard_backend.png), [YOLO](evidence/grafana/dashboard_yolo.png) (les 8 panneaux du TP), [simulateur](evidence/grafana/dashboard_simulator.png), [infrastructure](evidence/grafana/dashboard_infrastructure.png), [disponibilité et erreurs](evidence/grafana/dashboard_availability.png).

## Alertes

Dix règles : cible, inférence, site public ou exécuteur indisponible ; P95 > 500 ms (inférence, API) ; erreurs > 1 % ; RAM > 90 % ; échec de mission ; batterie faible.

Expérience réelle du 19 décembre ([journal](evidence/grafana/alert_experiment.log), [capture](evidence/grafana/alert_firing.png)) :

| Moment | Événement |
|---|---|
| 14:14:46 | service d'inférence arrêté |
| 14:15:01 | Prometheus voit `up = 0` |
| 14:16:16 | alerte « Service d'inférence indisponible » déclenchée |
| 14:16:31 | alerte « Cible indisponible » déclenchée |
| 14:16:44 | service redémarré |
| 14:17:20 | plus aucune alerte |

Limites : les alertes s'affichent dans Grafana, aucun envoi par e-mail n'est configuré. L'API de **production** n'envoie pas ses métriques : la redéployer était exclu, seule sa disponibilité est suivie.

## Vérification des règles

On ne provoque pas une batterie faible ou un échec de mission. `monitoring/scripts/test_alerts.sh` rejoue donc les 10 règles dans Prometheus avec des données fictives : 23 cas, chacun dans l'état attendu. Ce contrôle a révélé que l'alerte de latence oubliait Azure ; elle est corrigée.

Sources : [Prometheus, étiquettes](https://prometheus.io/docs/practices/naming/), [alertes Grafana par fichiers](https://grafana.com/docs/grafana/latest/alerting/set-up/provision-alerting-resources/file-provisioning/).
