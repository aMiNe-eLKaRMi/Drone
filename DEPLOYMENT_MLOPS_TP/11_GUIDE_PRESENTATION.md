# 11 – Présenter le TP

## La veille ou 15 minutes avant

1. Brancher le PC et choisir dans Windows un profil d'alimentation performant : « Silent » ralentit les mesures JMeter.
2. Ouvrir Docker Desktop, puis un terminal WSL :

```
cd ~/Project/Drone
scripts/demo.sh start      # services locaux
scripts/demo.sh status     # toutes les adresses doivent répondre 200
```

3. Afficher le mot de passe Grafana : `cat ~/.config/residia-mlops/grafana_password`

## Adresses

| Interface | Adresse | Accès |
|---|---|---|
| Pipeline | https://github.com/aMiNe-eLKaRMi/Drone/actions | compte GitHub invité au dépôt |
| API sur Azure | https://residia-yolo-inference.azurewebsites.net | public |
| Documentation de l'API Azure | https://residia-yolo-inference.azurewebsites.net/docs | public ; `/predict` demande la clé |
| Portail Azure | https://portal.azure.com (groupe `rg-residia-mlops`) | compte de l'école |
| Crédit Azure restant | https://www.microsoftazuresponsorships.com/Balance | compte de l'école |
| MLflow | http://localhost:5000 | ce PC |
| SonarQube | http://localhost:9000 | ce PC, votre compte |
| Prometheus | http://localhost:9090/targets | ce PC |
| Grafana | http://localhost:3000 | ce PC, `admin` |
| API de validation | http://localhost:8010/docs | ce PC |
| Application de validation | http://localhost:8012 | ce PC, comptes de démonstration |
| Résidia en ligne | https://elkarmi.com | public, non modifié par le TP |

La première réponse d'Azure peut prendre une minute : le plan gratuit met l'application en veille.

## Démonstration (environ 15 minutes)

| Étape | À faire | À montrer |
|---|---|---|
| 1. Pipeline | ouvrir la dernière exécution sur `main` | 10 jobs verts, du test au déploiement |
| 2. Blocages | ouvrir les exécutions EXP-1 à EXP-6 ci-dessous | `deploy` ignoré à chaque fois |
| 3. MLflow | Models → `residia-yolo11` | versions refusées, promues, alias `champion` |
| 4. SonarQube | page des projets | 3 Quality Gates réussis |
| 5. API Azure | `scripts/demo.sh predict` | fissure détectée, version du modèle |
| 6. Supervision | `scripts/demo.sh predict 20`, puis Grafana → YOLO → `residia-inference-azure` | le compteur monte en une minute |
| 7. JMeter | `scripts/demo.sh load` | 200 requêtes, P95 sous 500 ms |
| 8. Alerte | `scripts/demo.sh alert` | arrêt réel d'Azure, alerte après 2 min environ, redémarrage automatique |

Ne lancez pas `alert` plusieurs fois de suite : le plan gratuit limite les redémarrages. En cas d'erreur 403, Azure a suspendu l'application jusqu'à l'heure suivante ou jusqu'au lendemain.

| Expérience | Exécution |
|---|---|
| EXP-1 Ruff | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50492799643 |
| EXP-2 Black | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50492802440 |
| EXP-3 Pytest | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50492808386 |
| EXP-4 SonarQube | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50495195124 |
| EXP-5 seuil F1 | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50495216566 |
| EXP-6 JMeter | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50497515219 |
| EXP-7 hyperparamètre | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50509418564 |

## Autres commandes

```
# Relancer tout le pipeline sur main, déploiement compris (12 minutes environ)
gh workflow run ci-cd.yml -R aMiNe-eLKaRMi/Drone --ref main

# Revenir au paquet d'une exécution réussie (gardé 90 jours)
gh workflow run deploy-azure.yml -R aMiNe-eLKaRMi/Drone --ref main -f run_id=<numéro>

# Se reconnecter à Azure si « alert » le demande
~/.local/share/residia-mlops/azure-env/bin/az login --use-device-code

# Supprimer toutes les ressources Azure après la soutenance
~/.local/share/residia-mlops/azure-env/bin/az group delete -n rg-residia-mlops
```

Les branches `tp-exp/*` contiennent les erreurs volontaires : ne jamais les fusionner.
