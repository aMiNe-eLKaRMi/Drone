# 06 – Azure

> **État : en service.** <https://residia-yolo-inference.azurewebsites.net>, région Spain Central, plan gratuit F1.

| Contrôle (19 et 20 décembre) | Résultat |
|---|---|
| `/`, `/docs`, `/health`, `/model` | 200 ([relevé](evidence/azure/api_en_ligne.txt)) |
| `/predict` avec clé | fissure détectée, 0,8 à 1,0 s vu du PC |
| `/predict` et `/metrics` sans identifiants | 401 ; HTTP redirigé vers HTTPS |
| Métriques dans Prometheus | cible `up` ([capture](evidence/prometheus/targets.png)) |
| Modèle en ligne | v5, champion de MLflow, déployé par le push sur `main` ([exécution 50575193953](https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50575193953)) ; même SHA-256 dans l'export, l'artefact et `/model` |
| P95 vu de GitHub | **658 et 1 019 ms, au-dessus de 500 ms** ; modèle seul 227 et 339 ms ([mesures et essais](evidence/azure/latence.txt)) |
| Coût | [plan F1, tarif 0,00 $](evidence/azure/prix_f1.txt), limite de dépense activée ([relevé](evidence/azure/cout.txt)) |

L'exigence JMeter (P95 ≤ 500 ms) est vérifiée sur l'environnement de validation avant le déploiement, comme dans le pipeline du TP. Sur Azure, l'alerte de latence de Grafana se déclenche réellement sous une série de prédictions : c'est une limite du plan gratuit, pas masquée.

## Architecture hybride

```mermaid
flowchart LR
  subgraph GitHub
    A[Actions]
  end
  subgraph Azure F1
    B[App Service<br/>inférence YOLO]
  end
  subgraph Machine locale
    R[Runner, SonarQube, MLflow, GPU]
    E[Simulator Executor<br/>ROS 2, Gazebo, PX4]
    P[(Application et PostgreSQL)]
    M[Prometheus, Grafana]
  end
  A -->|OIDC, sans mot de passe| B
  A --> R
  E -->|photos, HTTPS sortant + clé| B
  P <-->|HMAC, local| E
  M -->|HTTPS + jeton| B
```

## Répartition

| Composant | Emplacement | Raison |
|---|---|---|
| Inférence YOLO | Azure App Service F1 | ONNX sur CPU ; c'est le système intelligent du TP |
| ROS 2, Gazebo, PX4, MAVROS, entraînement | machine locale | GPU et plusieurs Go de RAM nécessaires |
| Application web, API, PostgreSQL | restent sur `elkarmi.com` | déploiement actuel à conserver |
| Prometheus, Grafana | machine locale | comme dans le TP, gratuits, non exposés |

Azure for Students inclut aussi 750 heures par mois de PostgreSQL B1MS avec 32 Go pendant 12 mois. Y déplacer la base est donc possible, mais une erreur de configuration consommerait le crédit et la base de production ne doit pas être touchée. Ce choix est **à faire valider par le professeur**.

## Limites du plan F1

60 minutes de CPU par jour, 1 Go de RAM, 1 Go de disque. Au-delà du quota, l'application répond 403 jusqu'au lendemain. Les tests JMeter restent donc locaux et Prometheus interroge Azure toutes les 60 s au plus. Répétition locale du paquet avec Python 3.11, 1 CPU et 1 Go de RAM : smoke tests réussis, 244 Mo de RAM et 536 Mo de disque.

Incident réel : avant le premier déploiement, l'application vide redémarrait à chaque contrôle de Prometheus et a épuisé un quota gratuit. Azure l'a suspendue jusqu'à l'heure suivante, sans frais. La commande de démarrage est maintenant posée par le déploiement.

## Liaison sécurisée

- **Application ↔ simulateur** : signature HMAC-SHA256 existante (horodatage de 60 s, nonce à usage unique, empreinte du corps). L'exécuteur reste sur `127.0.0.1`.
- **Simulateur → Azure** : `mlops/bridge/send_photos.py`. Connexion sortante seulement, HTTPS obligatoire, clé d'API, 4 essais en cas de panne, empreinte SHA-256 de chaque photo. C'est un outil de démonstration lancé à la main : **les inspections de Résidia n'utilisent ni YOLO ni ce service**, et leurs résultats ne changent pas. Essai réel sur le service local : 60 photos d'un vol, 14 détections, 3 s.
- **Vidéos** : elles restent locales, l'inférence n'en a pas besoin et le disque gratuit est trop petit.

## Création des ressources

Faite le 19 décembre, après vérification du tarif. Pour la refaire : `az login --use-device-code`, `scripts/azure/setup.sh --regions`, puis `scripts/azure/setup.sh <nom> <région>`.

Le script refuse tout plan autre que F1. Il crée le groupe `rg-residia-mlops`, l'application, une identité OIDC limitée à cette seule application (rôle Website Contributor), puis les secrets et variables GitHub. L'abonnement n'autorise que Spain Central, North Central US, Germany West Central, Belgium Central et Austria East.

## Retour arrière

Actions → « Deploy to Azure » → numéro d'une exécution réussie : le paquet validé correspondant (gardé 90 jours) est redéployé puis testé.
Ce workflow n'est proposé dans GitHub qu'une fois présent sur `main`.

## Sources

- [App Service Linux, tarifs](https://azure.microsoft.com/en-us/pricing/details/app-service/linux/) et [limites](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/azure-subscription-service-limits)
- [Azure for Students](https://azure.microsoft.com/en-us/free/students), [régions](https://learn.microsoft.com/en-us/answers/questions/5742238/how-do-i-find-out-which-regions-i-can-use-on-my-az) (réponse de forum)
- [Déploiement par GitHub Actions](https://learn.microsoft.com/en-us/azure/app-service/deploy-github-actions), [fédération d'identité](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation-create-trust)
