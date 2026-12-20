---
ecole: École Marocaine des Sciences de l'Ingénieur (EMSI)
module: Module : Déploiement des systèmes intelligents
type: GUIDE DE DÉMONSTRATION
titre: Présenter le TP pas à pas
soustitre: Adresses, commandes et déroulé de la démonstration
auteur: Elkarmi Amine
liens: API déployée : https://residia-yolo-inference.azurewebsites.net
annee: Année universitaire 2026–2027
sauts: non
entete: Guide de démonstration – TP intégrateur MLOps
---

# 1. Préparer le PC

À faire 15 minutes avant la présentation.

1. Brancher le PC et choisir dans Windows un profil d'alimentation performant. Le profil « Silent » ralentit JMeter.
2. Démarrer Docker Desktop, puis ouvrir un terminal WSL.
3. Lancer les services et vérifier que chaque adresse répond 200 :

```
cd ~/Project/Drone
scripts/demo.sh start
scripts/demo.sh status
```

4. Afficher le mot de passe de Grafana (utilisateur `admin`) :

```
cat ~/.config/residia-mlops/grafana_password; echo
```

5. Se connecter à l'avance à GitHub, SonarQube, Grafana et au portail Azure dans le navigateur.

La première réponse d'Azure peut prendre une minute, car le plan gratuit met l'application en veille.

Après la présentation, `scripts/demo.sh stop` arrête les services du TP. Le site elkarmi.com et SonarQube continuent de fonctionner.

# 2. Adresses

<!-- tableau: Interfaces du TP -->
| Interface | Adresse | Accès |
|---|---|---|
| Pipeline GitHub Actions | https://github.com/aMiNe-eLKaRMi/Drone/actions | compte invité au dépôt |
| API sur Azure | https://residia-yolo-inference.azurewebsites.net | public |
| Documentation de l'API | https://residia-yolo-inference.azurewebsites.net/docs | public, clé pour `/predict` |
| Modèle en ligne | https://residia-yolo-inference.azurewebsites.net/model | public |
| Portail Azure | https://portal.azure.com | compte de l'école |
| Crédit Azure restant | https://www.microsoftazuresponsorships.com/Balance | compte de l'école |
| SonarQube | http://localhost:9000 | ce PC, votre compte |
| MLflow | http://localhost:5000 | ce PC |
| Prometheus | http://localhost:9090/targets | ce PC |
| Grafana | http://localhost:3000 | ce PC, `admin` |
| API de validation | http://localhost:8010/docs | ce PC |
| Application de validation | http://localhost:8012 | ce PC, comptes de démonstration |
| Résidia en ligne | https://elkarmi.com | public, non modifié par le TP |

# 3. Démonstration en 15 minutes

## 3.1 Le pipeline automatique

1. Dans GitHub, ouvrir *Actions*, puis la dernière exécution sur `main`.
2. Montrer le graphe : cinq jobs en parallèle, puis SonarQube, l'entraînement, JMeter et Azure.
3. Ouvrir `deploy / azure`, étape *Smoke tests* : prédiction réelle et « Smoke tests passed ».

Pour lancer un pipeline en direct, prévoir 10 à 20 minutes, sans autre programme lourd sur le PC :

```
gh workflow run ci-cd.yml -R aMiNe-eLKaRMi/Drone --ref main
```

## 3.2 Les blocages volontaires

Ouvrir une ou deux exécutions et montrer le job rouge, puis `deploy` ignoré.

<!-- tableau: Exécutions des expériences -->
| Expérience | Job en échec | Exécution |
|---|---|---|
| Import inutilisé | quality | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50492799643 |
| Formatage | quality | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50492802440 |
| Assertion fausse | tests | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50492808386 |
| Quality Gate | sonarqube | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50495195124 |
| Seuil F1 | training | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50495216566 |
| Seuil JMeter | performance | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50497515219 |
| Hyperparamètre modifié | aucun, déployé | https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50509418564 |

## 3.3 SonarQube

Ouvrir *Projects* et montrer le statut « Passed » de Residia DevOps, AppDrone et Autonomous-Drone-Inspection. Dans un projet, l'onglet *New Code* affiche les critères du Quality Gate.

## 3.4 Comparer les modèles dans MLflow

1. Choisir *Model training* en haut à gauche, puis l'expérience `residia-yolo11`.
2. Déplier `pipeline-full`, cocher les trois candidats et cliquer sur *Compare*.
3. Ouvrir *Models*, puis `residia-yolo11` : versions promues ou refusées, alias `champion`.
4. Ouvrir l'adresse `/model` d'Azure : le numéro de version est celui du champion.

## 3.5 JMeter

```
scripts/demo.sh load
```

La commande envoie 200 requêtes à l'environnement isolé et affiche le taux d'erreur, le P95 et la décision. Ne jamais viser Azure : le quota gratuit serait vite consommé.

## 3.6 API Azure, Prometheus et Grafana

```
scripts/demo.sh predict       # une prédiction
scripts/demo.sh predict 20    # vingt prédictions
```

1. Dans Prometheus, page *Targets* : `residia-inference-azure` est « UP ».
2. Dans Grafana, ouvrir *Dashboards*, *Residia*, puis le tableau YOLO. Choisir l'environnement `residia-inference-azure`.
3. Après une minute, le nombre de prédictions augmente.

Si la connexion est lente, le P95 affiché dépasse 500 ms : il contient le temps d'envoi de la photo.

## 3.7 Alerte sur un arrêt réel

```
scripts/demo.sh alert
```

La commande arrête l'application Azure, affiche l'état chaque 10 secondes, attend l'alerte (environ 2 minutes), puis redémarre l'application. Montrer en même temps *Alerting*, *Alert rules* dans Grafana.

Ne pas la répéter plusieurs fois de suite : le plan gratuit limite les redémarrages. Une erreur 403 signifie qu'Azure a suspendu l'application jusqu'à l'heure suivante, ou jusqu'au lendemain.

# 4. Questions probables

<!-- tableau: Réponses courtes -->
| Question | Réponse |
|---|---|
| Pourquoi YOLO et pas Iris ? | pour appliquer le TP à un vrai projet ; toutes les étapes du sujet sont conservées |
| Pourquoi F1 ≥ 0,67 et pas 0,90 ? | 0,90 convient à Iris ; notre champion atteint 0,80, et il doit aussi égaler le champion |
| Les inspections de Résidia utilisent-elles ce modèle ? | non, le service est indépendant |
| Pourquoi un runner local ? | SonarQube et le GPU sont sur le PC ; le TP prévoit ce cas |
| Combien coûte Azure ? | 0 $, plan Free F1 |
| Que se passe-t-il si un test échoue ? | les jobs suivants sont ignorés, l'ancienne version reste en ligne |

# 5. En cas de problème

<!-- tableau: Dépannage -->
| Symptôme | Solution |
|---|---|
| Une adresse locale ne répond pas | relancer `scripts/demo.sh start` |
| Un job reste en attente | `systemctl --user restart residia-runner` |
| `demo.sh alert` demande une connexion | `~/.local/share/residia-mlops/azure-env/bin/az login --use-device-code` |
| Revenir à une version précédente | `gh workflow run deploy-azure.yml -R aMiNe-eLKaRMi/Drone --ref main -f run_id=NUMÉRO` |

Les branches `tp-exp/*` contiennent les erreurs volontaires : il ne faut jamais les fusionner.

Après la notation, les ressources Azure peuvent être supprimées avec `~/.local/share/residia-mlops/azure-env/bin/az group delete -n rg-residia-mlops`.
