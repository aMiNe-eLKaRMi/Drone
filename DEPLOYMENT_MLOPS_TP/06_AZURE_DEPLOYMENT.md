# 06 – Azure

> **État : préparé, non exécuté.** Aucune ressource n'existe : la connexion au compte Azure for Students demande l'étudiant.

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

60 minutes de CPU par jour, 1 Go de RAM, 1 Go de disque. Au-delà du quota, l'application répond 403 jusqu'au lendemain. Les tests JMeter restent donc locaux et Prometheus interroge Azure toutes les 60 s au plus. Répétition locale du paquet avec Python 3.11, 1 CPU et 1 Go de RAM : smoke tests réussis, 40 photos traitées, 241 Mo de RAM et environ 425 Mo de disque.

Les abonnements étudiants n'autorisent souvent que cinq régions, différentes selon le compte : France Central peut être refusée. `setup.sh --regions` les affiche.

## Liaison sécurisée

- **Application ↔ simulateur** : signature HMAC-SHA256 existante (horodatage de 60 s, nonce à usage unique, empreinte du corps). L'exécuteur reste sur `127.0.0.1`.
- **Simulateur → Azure** : `mlops/bridge/send_photos.py`. Connexion sortante seulement, HTTPS obligatoire, clé d'API, 4 essais en cas de panne, empreinte SHA-256 de chaque photo. C'est un outil de démonstration lancé à la main : **les inspections de Résidia n'utilisent ni YOLO ni ce service**, et leurs résultats ne changent pas. Essai réel sur le service local : 60 photos d'un vol, 14 détections, 3 s.
- **Vidéos** : elles restent locales, l'inférence n'en a pas besoin et le disque gratuit est trop petit.

## Actions manuelles

1. Se connecter avec le compte étudiant :
   `! ~/.local/share/residia-mlops/azure-env/bin/az login --use-device-code`
2. Voir les régions autorisées : `scripts/azure/setup.sh --regions`
3. Créer les ressources gratuites (une confirmation est demandée) : `scripts/azure/setup.sh <nom unique> <région>`

Le script refuse tout plan autre que F1. Il crée le groupe, l'application, l'identité OIDC limitée à cette seule application (rôle Website Contributor), puis les secrets et variables GitHub. La création de l'identité peut être refusée par l'établissement : dans ce cas, garder l'erreur exacte pour le professeur.

## Retour arrière

Actions → « Deploy to Azure » → numéro d'une exécution réussie : le paquet validé correspondant (gardé 90 jours) est redéployé puis testé.
Ce workflow n'est proposé dans GitHub qu'une fois présent sur `main`.

## Sources

- [App Service Linux, tarifs](https://azure.microsoft.com/en-us/pricing/details/app-service/linux/) et [limites](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/azure-subscription-service-limits)
- [Azure for Students](https://azure.microsoft.com/en-us/free/students), [régions](https://learn.microsoft.com/en-us/answers/questions/5742238/how-do-i-find-out-which-regions-i-can-use-on-my-az) (réponse de forum)
- [Déploiement par GitHub Actions](https://learn.microsoft.com/en-us/azure/app-service/deploy-github-actions), [fédération d'identité](https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation-create-trust)
