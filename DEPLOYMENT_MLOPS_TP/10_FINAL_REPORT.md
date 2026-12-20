---
ecole: École Marocaine des Sciences de l'Ingénieur (EMSI)
module: Module : Déploiement des systèmes intelligents
type: RAPPORT DE TRAVAUX PRATIQUES
titre: Déploiement automatisé d'un système intelligent sur Azure
soustitre: CI/CD, entraînement continu et surveillance appliqués au projet Résidia
auteur: Elkarmi Amine
liens: API déployée : https://residia-yolo-inference.azurewebsites.net | Application Résidia : https://elkarmi.com
annee: Année universitaire 2026–2027
sauts: non
entete: TP intégrateur MLOps – Projet Résidia
---

# Introduction

Un modèle d'apprentissage n'a de valeur que s'il est testé, déployé et surveillé. Le TP intégrateur du module demande de construire cette chaîne complète autour d'un classifieur de fleurs Iris : contrôle du code, tests, entraînement, mesure des performances, déploiement sur Microsoft Azure, puis surveillance avec Prometheus et Grafana.

Nous avons choisi d'appliquer ce TP à un projet réel, Résidia, plutôt qu'à l'exemple Iris. Le système intelligent est ici un modèle YOLO11 qui détecte des défauts sur des photos de façades. Ce choix rend le travail plus proche d'une situation professionnelle : entraînement sur GPU, données à construire, code existant à ne pas casser et budget nul.

<!-- tableau: Résultats principaux -->
| Point vérifié | Résultat |
|---|---|
| Pipeline sur `main` | 10 jobs sur 10 réussis, déclenchés par un push |
| Expérimentations de la page 39 du TP | 9 sur 9 validées |
| Modèle déployé | YOLO11s version 5 : F1 de 0,799 et mAP50 de 0,810 sur des photos simulées |
| Performance avant déploiement (JMeter) | P95 de 267 ms, 0 % d'erreur |
| Service sur Azure | en ligne, plan gratuit F1, coût de 0 $ |
| Surveillance | 6 tableaux de bord, 10 alertes, arrêt réel détecté |
| Conformité | 30 exigences sur 30 satisfaites, dont 10 après correction |

Deux adaptations du sujet restent à faire valider par le professeur ; elles sont présentées au chapitre 11.

# 1. Le projet Résidia

Résidia réunit un système d'inspection de façades par drone, entièrement simulé, et une application web de gestion immobilière et de maintenance. Le cas d'étude est la Résidence Saada : 16 bâtiments, 64 façades et 224 appartements modélisés en 3D. L'administrateur planifie une inspection depuis un navigateur, le drone simulé photographie les façades, puis les anomalies validées deviennent des rapports et des interventions.

L'application est en ligne sur elkarmi.com. Elle utilise React, FastAPI et PostgreSQL ; la simulation repose sur ROS 2, PX4 et Gazebo.

## 1.1 Un service YOLO indépendant

Dans Résidia, les inspections s'appuient sur une base de référence d'anomalies. Elles n'utilisent pas YOLO, et ce TP n'y change rien. Le modèle, MLflow, l'entraînement et l'API d'inférence forment un service séparé, créé pour le TP. L'application ne l'appelle jamais : une erreur dans la chaîne MLOps ne peut pas perturber le site en ligne.

# 2. Objectifs du TP

L'objectif est qu'un simple `git push` sur la branche `main` déclenche automatiquement toutes les étapes, et qu'une seule validation en échec suffise à bloquer le déploiement.

<!-- tableau: Les quatre pratiques demandées et leur réalisation -->
| Pratique | Rôle | Outils |
|---|---|---|
| CI, intégration continue | vérifier chaque modification du code | GitHub Actions, Ruff, Black, Pytest, SonarQube |
| CT, entraînement continu | entraîner, comparer et valider le modèle | MLflow, Ultralytics YOLO11, GPU local |
| CD, déploiement continu | publier seulement une version validée | JMeter, OIDC, Azure App Service |
| CM, surveillance continue | observer le service en fonctionnement | Prometheus, Grafana |

# 3. Architecture

## 3.1 Situation initiale

Avant le TP, les tests existaient mais se lançaient à la main. Il n'y avait ni pipeline, ni registre de modèles, ni test de charge, ni surveillance. Aucun service d'inférence séparé n'existait, et aucun jeu de données annoté n'était disponible pour entraîner le modèle.

```mermaid Architecture initiale : vérifications et déploiement manuels
flowchart LR
  D[Développeur] -->|git push| G[Dépôt GitHub]
  D -->|tests lancés à la main| T[Pytest, Vitest, SonarQube]
  D -->|mise en ligne manuelle| W[Résidia sur elkarmi.com]
  W --> B[(PostgreSQL)]
  W --> S[Simulateur de drone]
```

## 3.2 Architecture finale

```mermaid Architecture finale : le service YOLO est séparé de l'application Résidia
flowchart TB
  D[Développeur] -->|git push| A[GitHub Actions]
  subgraph PC[Machine locale]
    N[Runner] --> Q[SonarQube]
    N --> M[MLflow et GPU]
    N --> V[Environnement isolé et JMeter]
    P[Prometheus] --> G[Grafana et alertes]
  end
  subgraph AZ[Azure App Service F1]
    S[API YOLO : FastAPI et OpenVINO]
  end
  subgraph RE[Application Résidia, inchangée]
    W[elkarmi.com]
  end
  A -->|jobs locaux| N
  A -->|OIDC, sans mot de passe| S
  P -->|métriques, HTTPS| S
  P -->|disponibilité| W
```

L'architecture est hybride pour trois raisons. SonarQube n'écoute que sur la machine locale : le TP recommande alors un runner auto-hébergé. L'entraînement demande un GPU. Enfin, le plan gratuit d'Azure ne suffit pas pour l'application complète et encore moins pour le simulateur : 1 Go de mémoire et 60 minutes de processeur par jour.

Le runner local n'accepte que le propriétaire du dépôt et refuse les pull requests, car elles pourraient contenir du code non relu.

# 4. Le pipeline GitHub Actions

Le pipeline comprend dix jobs. Cinq s'exécutent en parallèle chez GitHub ; les suivants s'enchaînent, et chacun attend la réussite de ceux dont il dépend.

```mermaid Organisation des jobs et règle de blocage
flowchart TB
  P([push sur main]) --> Q[quality<br/>Ruff, Black]
  P --> T[tests<br/>Pytest MLOps]
  P --> B[tests-backend]
  P --> F[frontend]
  P --> I[integration<br/>PostgreSQL]
  Q --> S[simulator]
  T & B & F & I & S --> N[sonarqube<br/>3 Quality Gates]
  N --> R[training<br/>MLflow, GPU]
  R --> J[performance<br/>JMeter]
  J --> D[deploy<br/>Azure et smoke tests]
```

<!-- tableau: Contenu des jobs et durée mesurée sur main -->
| Job | Contenu | Machine | Durée |
|---|---|---|---|
| `quality` | Ruff et Black | GitHub | 25 s |
| `tests` | Pytest : inférence, entraînement, surveillance | GitHub | 1 min 04 s |
| `tests-backend` | Pytest : API de Résidia | GitHub | 2 min 14 s |
| `frontend` | ESLint, TypeScript, Vitest, Playwright | GitHub | 1 min 04 s |
| `integration` | API avec PostgreSQL 17 | GitHub | 2 min 34 s |
| `simulator` | tests du simulateur et de l'exécuteur | locale | 1 min 27 s |
| `sonarqube` | trois analyses, trois Quality Gates | locale | 1 min 37 s |
| `training` | décision, entraînement si besoin, export | locale | 41 s |
| `performance` | environnement isolé, Playwright, JMeter | locale | 9 min 27 s |
| `deploy` | Azure, smoke tests, latence | GitHub | 3 min 23 s |

L'exécution complète a duré 18 minutes. Le job `performance` a attendu 7 minutes qu'un autre programme libère le processeur. Aucun entraînement n'était nécessaire lors de cette exécution.

![Exécution du pipeline sur main, d'après les données de GitHub](evidence/github/pipeline_main.png)

L'entraînement n'est pas relancé à chaque modification. Le pipeline compare le code, les données et la configuration avec le dernier commit réellement entraîné ; si rien n'a changé, il réutilise le champion. Un simple changement de documentation ne consomme donc pas de GPU.

## 4.1 Ruff et Black

Ruff signale les erreurs et les imports inutiles ; Black vérifie le formatage. Dans le pipeline, les deux outils contrôlent sans corriger, comme demandé. Ils s'appliquent entièrement au nouveau code. Le code historique de Résidia n'a pas été reformaté, car 325 fichiers auraient été modifiés sans gain fonctionnel ; seules ses erreurs graves bloquent le pipeline.

## 4.2 Pytest et les autres tests

<!-- tableau: Tests exécutés par le pipeline -->
| Suite | Résultat |
|---|---|
| Inférence, entraînement, surveillance et performance | 70 réussis |
| API de Résidia (SQLite) | 171 réussis, 1 ignoré |
| API de Résidia (PostgreSQL 17) | 172 réussis |
| Interface web (Vitest) | 58 réussis |
| Parcours dans un navigateur (Playwright) | 3 réussis, 2 ignorés |
| Simulateur, sans vol | 557 réussis, 2 ignorés |

## 4.3 SonarQube

Trois projets sont analysés, chacun avec son Quality Gate. Celui du TP demande au moins 80 % de couverture sur le nouveau code, aucun nouveau bug, aucune nouvelle vulnérabilité et au plus 3 % de duplication. Nous utilisons la règle « Sonar way », plus stricte : aucune nouvelle anomalie, quelle que soit sa gravité.

<!-- tableau: Quality Gates de la dernière analyse -->
| Projet | Couverture du nouveau code | Duplication | Nouvelles anomalies | Résultat |
|---|---|---|---|---|
| Service MLOps et surveillance | 88,1 % | 0 % | 0 | réussi |
| Application Résidia | 80,7 % | 0 % | 0 | réussi |
| Simulateur | 80,9 % | 0 % | 0 | réussi |

![Projets dans SonarQube après le pipeline](evidence/sonarqube/projets.png)

Le Quality Gate porte sur le nouveau code. L'application contient encore des anomalies plus anciennes, visibles sur la capture ; elles ne viennent pas du TP et n'ont pas été traitées ici.

# 5. Entraînement et suivi avec MLflow

## 5.1 Données

Aucun jeu annoté n'existait. Nous l'avons construit à partir de 1 628 photos de vols simulés : la position de la caméra et la géométrie des défauts dans la maquette 3D permettent de calculer automatiquement chaque boîte. Un contrôle indépendant avec les masques de Blender a confirmé 417 boîtes sur 417.

<!-- tableau: Répartition des données par bâtiment -->
| Partie | Bâtiments | Photos | Défauts annotés |
|---|---|---|---|
| Entraînement | B01 à B08 | 804 | 224 |
| Validation | B09 et B10 | 196 | 67 |
| Test | B11 à B16 | 628 | 146 |

Un bâtiment n'apparaît que dans une seule partie. Le modèle est donc jugé sur des façades qu'il n'a jamais vues, comme le recommande le TP avec un jeu de test indépendant.

## 5.2 Comparaison des modèles

L'entraînement complet a comparé trois candidats sur une carte RTX 4060. Il a duré 43 minutes, avec 79 °C au maximum, 4,9 Go de mémoire GPU et au moins 8,7 Go de mémoire libre. Le meilleur candidat est choisi sur la validation, puis jugé sur le test.

<!-- tableau: Candidats de l'entraînement complet, sur la partie validation -->
| Candidat | Durée | F1 | mAP50-95 |
|---|---|---|---|
| YOLO11n, poids COCO | 10 min 43 s | 0,754 | 0,511 |
| YOLO11s, poids COCO | 18 min 54 s | 0,772 | 0,551 |
| YOLO11s, à partir du champion | 13 min 30 s | 0,781 | 0,606 |

<!-- tableau: Versions du modèle, sur la partie test -->
| Version | Origine | Précision | Rappel | F1 | mAP50 | mAP50-95 |
|---|---|---|---|---|---|---|
| v1 | modèle existant importé | 0,815 | 0,696 | 0,751 | 0,724 | 0,483 |
| **v5** | **entraînement complet, champion** | **0,894** | **0,723** | **0,799** | **0,810** | **0,589** |
| v6 | entraînement rapide | 0,881 | 0,741 | 0,805 | 0,811 | 0,584 |
| v7 | entraînement rapide | 0,881 | 0,743 | 0,806 | 0,811 | 0,570 |
| v8, v9 | entraînement rapide, refusées | 0,881 | 0,741 | 0,805 | 0,811 | 0,584 |

<!-- tableau: mAP50 par type de défaut, sur la partie test -->
| Défaut | v1 | v5 |
|---|---|---|
| Fissure | 0,931 | 0,931 |
| Fuite | 0,966 | 0,939 |
| Décollement | 0,845 | 0,942 |
| Gonflement | 0,616 | 0,649 |
| Corrosion | 0,259 | 0,590 |

L'exactitude (*accuracy*) demandée pour Iris n'a pas de sens pour la détection d'objets, car il n'existe pas de nombre défini de « vrais négatifs ». Nous utilisons la précision, le rappel, le F1 et le mAP.

## 5.3 Règle de promotion

Un modèle devient champion seulement s'il remplit trois conditions :

1. respecter des planchers : F1 ≥ 0,67, mAP50 ≥ 0,65, mAP50-95 ≥ 0,43 et rappel ≥ 0,62 ;
2. faire au moins aussi bien que le champion en F1, mAP50 et mAP50-95 ;
3. ne pas perdre plus de 0,10 de mAP50 sur un type de défaut.

La deuxième condition a été renforcée pendant le TP. Au départ, elle ne comparait pas le mAP50-95. Les versions 6 et 7 ont ainsi été promues pour un gain de F1 inférieur à 0,01, alors que la précision de leurs boîtes reculait. Nous avons corrigé la règle, ajouté un test qui reproduit ce cas, puis rendu son rôle à la version 5. La nouvelle règle a été vérifiée dans le pipeline : les versions 8 et 9 ont été refusées, avec un mAP50-95 de 0,584 contre 0,589.

Toutes les versions restent dans le registre. L'empreinte SHA-256 du modèle est comparée entre l'export de MLflow, le paquet du pipeline et le service en ligne : le modèle déployé est exactement celui qui a été validé.

![Registre MLflow : versions, décisions et alias du champion](evidence/mlflow/registry.png)

![Exécutions de l'entraînement dans MLflow](evidence/mlflow/experiment_runs.png)

# 6. API d'inférence

Le service est écrit avec FastAPI. Le modèle est exporté au format ONNX et exécuté sur processeur par OpenVINO, ce qui évite d'installer PyTorch sur Azure.

<!-- tableau: Points d'accès de l'API -->
| Adresse | Méthode | Rôle | Protection |
|---|---|---|---|
| `/` | GET | accueil | publique |
| `/health` | GET | état du service et du modèle | publique |
| `/docs` | GET | documentation Swagger | publique |
| `/model` | GET | version, empreinte et mesures du modèle | publique |
| `/predict` | POST | détection sur une photo | clé d'API |
| `/metrics` | GET | métriques Prometheus | jeton |

Le TP laisse `/predict` et `/metrics` ouverts. Nous les avons protégés : le service est public et son quota gratuit pourrait être épuisé par un inconnu. Hors développement, l'application refuse de démarrer si ses secrets sont trop courts.

![Documentation Swagger du service déployé sur Azure](evidence/azure/swagger.png)

# 7. Tests de performance avec JMeter

JMeter applique les paramètres du TP : 20 utilisateurs, montée en charge de 5 secondes et 10 boucles. Les tests visent un environnement isolé, avec sa propre base de données ; ils ne touchent ni le site en ligne ni le simulateur. Un script transforme les résultats en décision : au plus 1 % d'erreurs et un P95 d'au plus 500 ms, pour chaque type de requête.

<!-- tableau: Mesures JMeter du pipeline sur main -->
| Requête | Nombre | Erreurs | Moyenne | P95 |
|---|---|---|---|---|
| `POST /predict` | 200 | 0 % | 114 ms | 267 ms |
| `GET /api/inspections` | 200 | 0 % | 217 ms | 360 ms |
| `GET /api/dashboard` | 200 | 0 % | 151 ms | 257 ms |
| `GET /api/buildings` | 200 | 0 % | 129 ms | 224 ms |
| `GET /api/reports` | 200 | 0 % | 100 ms | 187 ms |
| `GET /api/health` | 200 | 0 % | 52 ms | 103 ms |

Les premières mesures ne respectaient pas toujours la limite. Les seuils n'ont pas été modifiés ; c'est le code qui a été amélioré.

<!-- tableau: Améliorations apportées après les mesures -->
| Requête | Cause de la lenteur | Correction | P95 avant | P95 après |
|---|---|---|---|---|
| `/predict` | image carrée avec 40 % de bords vides | format 384 × 640 | 628 ms | 131 à 570 ms |
| `/predict` | moteur trop lent quand le PC économise l'énergie | même modèle exécuté par OpenVINO | 237 à 570 ms | 111 à 279 ms |
| Tableau de bord | 50 requêtes SQL par appel | chargement groupé | 731 ms | 409 à 482 ms |
| Tableau de bord | une requête SQL par compteur | compteurs regroupés | 429 à 449 ms | 197 à 251 ms |

Chaque correction a été vérifiée : les détections sont identiques sur 628 photos entre les deux moteurs, et les réponses du tableau de bord sont identiques pour les 7 utilisateurs de démonstration.

![Rapport JMeter du test de prédiction](evidence/jmeter/inference.png)

# 8. Déploiement sur Azure

## 8.1 Ressources

Nous avons vérifié le tarif avant toute création. France Central, proposée par le TP « si disponible », n'est pas autorisée par l'abonnement étudiant ; nous avons retenu Spain Central.

<!-- tableau: Configuration Azure -->
| Élément | Valeur |
|---|---|
| Abonnement | Azure for Students, limite de dépense activée |
| Groupe de ressources | `rg-residia-mlops` |
| Application | `residia-yolo-inference`, Python 3.11, Linux |
| Région | Spain Central |
| Plan | Free F1, tarif de 0,00 $ |
| Authentification GitHub | OpenID Connect, sans mot de passe enregistré |
| Droits de GitHub | rôle *Website Contributor*, sur cette seule application |
| Transport | HTTPS obligatoire, TLS 1.2 au minimum, FTP fermé |

## 8.2 Déploiement et vérification

Le job de déploiement télécharge le paquet validé, se connecte à Azure, publie l'application, puis lance les smoke tests sur le service en ligne : santé, documentation, version du modèle, prédiction réelle sur une photo fissurée, métriques, et refus des accès sans identifiants.

```text
model version 5 47f5a70c5b87 d530f29dc9e1
prediction: [('crack', 0.7793)]
residia_predictions_total 1.0
Smoke tests passed
```

Les smoke tests attendent la version qui vient d'être publiée, reconnue par l'empreinte du modèle et par le numéro de commit. Cette attente a été ajoutée après un cas réel : Azure servait encore l'ancienne version une seconde après le déploiement.

Le TP ne demande pas de retour arrière automatique. Nous avons ajouté un retour arrière manuel : le paquet de toute exécution réussie reste disponible 90 jours et peut être redéployé. Nous l'avons vérifié en redéployant le paquet de l'exécution principale ; le retour à une version plus ancienne n'a pas été essayé.

## 8.3 Temps de réponse en ligne

<!-- tableau: Latence de l'API Azure, une requête à la fois -->
| Mesure | Moyenne | P95 |
|---|---|---|
| Modèle seul, première série | 201 ms | 227 ms |
| Modèle seul, seconde série | 266 ms | 339 ms |
| Requête complète depuis GitHub, première série | 1 107 ms | 658 ms |
| Requête complète depuis GitHub, seconde série | 657 ms | 1 019 ms |
| Requête complète depuis le PC, connexion lente | 2 383 ms | 2 906 ms |

**Le seuil de 500 ms n'est donc pas tenu en ligne.** Il l'est dans le pipeline, où le TP le demande. Le modèle prend 227 à 339 ms ; le reste vient surtout du trajet de la photo, et l'écart entre les deux séries montre que le plan gratuit n'est pas régulier. La moyenne de la première série est faussée par une seule attente d'environ 24 secondes, survenue avant l'arrivée de la requête dans l'application : côté serveur, la moyenne était de 305 ms et aucune des 44 requêtes n'a dépassé 750 ms.

Nous avons cherché à améliorer ces temps sans quitter le plan gratuit. Deux fils de calcul n'apportent rien, car le plan n'a qu'un cœur. Réduire les photos avant l'envoi diviserait leur poids par deux, mais 4 à 6 % des détections seraient perdues : cette piste a été rejetée. Le modèle est maintenant échauffé au démarrage, car sa première exécution prenait 823 ms.

# 9. Surveillance avec Prometheus et Grafana

JMeter mesure le service avant le déploiement, sous une charge choisie. Prometheus l'observe ensuite en fonctionnement. Il interroge l'API Azure toutes les 60 secondes, au lieu de 15 dans le TP, pour économiser le quota gratuit ; les autres cibles sont lues toutes les 15 à 30 secondes.

![Cibles surveillées par Prometheus, dont l'API Azure](evidence/prometheus/targets.png)

Le tableau de bord principal reprend les huit visualisations demandées : disponibilité, nombre de prédictions, prédictions par seconde, temps moyen, P95, taux d'erreur, répartition des classes et mémoire. Cinq autres tableaux couvrent la vue globale, l'API, le simulateur, l'infrastructure et la disponibilité.

![Tableau de bord Grafana du service Azure](evidence/grafana/dashboard_yolo_azure.png)

![Surveillance du simulateur](evidence/grafana/dashboard_simulator.png)

![Surveillance de l'API de validation](evidence/grafana/dashboard_backend.png)

## 9.1 Alertes

Les trois alertes du TP sont en place : cible indisponible pendant 1 minute, P95 supérieur à 500 ms et erreurs serveur, avec un seuil de 1 % au lieu de 5 %. Sept autres concernent le site public, l'exécuteur de missions, la mémoire, les missions en échec et la batterie.

Nous avons réellement arrêté l'App Service pour vérifier la détection.

<!-- tableau: Arrêt réel de l'App Service, 19 décembre 2026 -->
| Heure | Événement |
|---|---|
| 17:14:05 | application arrêtée |
| 17:14:25 | Prometheus constate `up = 0` |
| 17:15:55 | alerte « Cible indisponible » déclenchée |
| 17:16:07 | application redémarrée |
| 17:17:31 | plus aucune alerte |

![Alertes actives pendant l'arrêt de l'App Service](evidence/grafana/alert_firing.png)

L'essai a été refait le 20 décembre, après le déploiement de la version 5 : l'alerte s'est déclenchée en 2 min 20 s, puis a disparu après le redémarrage.

Nous n'avons pas provoqué de batterie faible ni d'échec de mission. Ces règles ont été rejouées par Prometheus avec des données fictives : 23 cas pour les 10 règles, tous conformes.

## 9.2 Redémarrage de la machine

Le PC a été éteint puis rallumé pendant le projet. Prometheus, Grafana, MLflow, SonarQube, le runner et le site elkarmi.com sont revenus sans intervention. L'environnement de validation, lui, est resté arrêté ; nous avons corrigé sa configuration. Elle a été vérifiée en arrêtant volontairement un conteneur, qui est reparti seul ; une nouvelle extinction du PC n'a pas été testée.

<!-- page -->

# 10. Expérimentations

Pour les six premières expériences, le déploiement était explicitement demandé : seul l'échec de la validation l'a empêché.

<!-- tableau: Expérimentations de la page 39 du TP -->
| Modification | Résultat observé | Déploiement |
|---|---|---|
| Import inutilisé | Ruff : `F401 calendar imported but unused` | bloqué |
| Formatage modifié | Black : 1 fichier à reformater | bloqué |
| Assertion incorrecte | Pytest : 1 échec, 49 réussites | bloqué |
| Quality Gate non respecté | SonarQube : 2 nouvelles anomalies, 0 admise | bloqué |
| Seuil F1 impossible (0,99) | modèle refusé, F1 de 0,732 | bloqué |
| Seuil JMeter trop bas (10 ms) | P95 de 164 ms, 0 % d'erreur | bloqué |
| Erreurs corrigées, hyperparamètre modifié | nouvel entraînement, version 7 | réussi |
| App Service arrêté | alerte en 1 min 50 s | sans objet |
| 30 prédictions envoyées | compteur de 4 à 34 dans Grafana | sans objet |

Les premiers essais des expériences F1 et JMeter avaient échoué pour une autre raison : le runner ne trouvait pas un outil du GPU. Nous les avons écartés et refaits, car un échec ne prouve rien s'il n'a pas la bonne cause.

Pour l'hyperparamètre, le nombre d'époques du mode rapide est passé de 5 à 6. Le pipeline a relancé seul l'entraînement et publié le nouveau modèle. Le premier contrôle après déploiement était trop rapide ; seul le job de déploiement a été relancé.

# 11. Problèmes, limites et conformité

## 11.1 Problèmes rencontrés

<!-- tableau: Principaux problèmes et solutions -->
| Problème | Solution |
|---|---|
| Tests du simulateur en échec sur un clone : maquettes 3D absentes de Git | fichiers locaux liés, empreinte vérifiée |
| Couverture insuffisante dans SonarQube : 38 % puis 78,7 % | chemins corrigés, puis 26 nouveaux tests |
| Envoi du modèle (33 Mo) à chaque exécution, plus de 15 minutes ; le site en ligne en était ralenti | modèle envoyé une seule fois, puis retrouvé par son empreinte |
| P95 de 845 ms sur `main` : un autre programme occupait le processeur | attente d'un processeur calme, seuils inchangés |
| Application Azure vide en redémarrage permanent, quota épuisé | démarrage réglé par le déploiement |
| Promotion d'un modèle aux boîtes moins précises | mAP50-95 ajouté à la règle |
| Alerte de latence qui oubliait Azure | règle corrigée, test ajouté |

## 11.2 Limites

- **Données simulées.** Les scores ne disent rien de la qualité du modèle sur de vraies façades.
- **Corrosion.** La version 5 n'en retrouve que 18 %. Il faudrait davantage d'exemples.
- **Jeu de test réutilisé.** Il sert à chaque décision de promotion et ne contient que 146 défauts : de très petits écarts entre versions ne sont pas significatifs.
- **Temps de réponse en ligne.** Le P95 mesuré sur Azure, de 658 à 1 019 ms, dépasse la limite de 500 ms.
- **Machine locale.** Les jobs locaux et les mesures de performance dépendent du PC, qui doit être allumé et peu chargé.
- **Plan gratuit.** Un seul cœur et 60 minutes de processeur par jour : le service convient à une démonstration, pas à 20 utilisateurs simultanés.
- **Alertes.** Elles s'affichent dans Grafana ; aucun e-mail n'est envoyé.
- **Branche `main`.** GitHub ne permet pas de la protéger sur un dépôt privé gratuit. Le pipeline bloque le déploiement, pas un push direct.
- **Site en ligne.** Seule sa disponibilité est surveillée. Ses métriques internes demanderaient un redéploiement, exclu du TP.

## 11.3 Adaptations à valider par le professeur

<!-- tableau: Écarts assumés par rapport au sujet -->
| Sujet du TP | Réalisation | Raison |
|---|---|---|
| F1 ≥ 0,90 sur Iris | F1 ≥ 0,67, et au moins égal au champion | détecter des défauts est plus difficile que classer Iris ; notre champion atteint 0,80 |
| Système complet sur Azure | seule l'API d'inférence | application et simulateur trop lourds pour le plan gratuit |

## 11.4 Matrice de conformité

PASS : exigence vérifiée. FIXED : problème trouvé, corrigé et retesté avec succès.

<!-- tableau: Conformité aux 30 exigences -->
| N° | Exigence | Statut | Preuve |
|---|---|---|---|
| CI-1 | Ruff | PASS | réussi sur main ; bloque l'import inutilisé |
| CI-2 | Black | PASS | réussi sur main ; bloque un mauvais formatage (nouveau code seulement) |
| CI-3 | Pytest et couverture | PASS | 70 tests MLOps et 171 tests de l'API réussis |
| CI-4 | ESLint, TypeScript, Vitest, Playwright | PASS | 58 tests Vitest, 3 parcours dans un navigateur |
| CI-5 | Intégration PostgreSQL 17 | PASS | 172 tests réussis |
| CI-6 | Simulateur et exécuteur | FIXED | tests en échec sur un clone, corrigés ; 557 réussis, 2 ignorés |
| CI-7 | SonarQube, trois Quality Gates | FIXED | couverture de 38 % portée au-dessus de 80 % par de vrais tests |
| CT-1 | Suivi MLflow | PASS | paramètres, métriques et modèles enregistrés |
| CT-2 | Comparaison automatique | PASS | trois candidats comparés, le meilleur retenu |
| CT-3 | Seuil bloquant | PASS | F1 de 0,732 refusé face à 0,99 ; plancher de 0,67 à valider |
| CT-4 | Champion protégé | FIXED | règle renforcée ; v8 et v9 refusées, v5 conservée |
| API-1 | API FastAPI indépendante | PASS | `/health`, `/docs`, `/predict`, `/metrics` vérifiés |
| PERF-1 | JMeter 20 / 5 s / 10 | PASS | 200 requêtes par route, rapport HTML |
| PERF-2 | Erreurs ≤ 1 %, P95 ≤ 500 ms | FIXED | /predict à 267 ms, route la plus lente à 360 ms, 0 % d'erreur |
| CD-1 | Azure App Service F1 | FIXED | quota épuisé par une application vide, corrigé ; plan à 0 $ |
| CD-2 | Connexion OIDC | PASS | aucun mot de passe Azure enregistré |
| CD-3 | Déploiement automatique | FIXED | push sur main, dix jobs, v7 remplacée par v5 |
| CD-4 | Smoke tests | FIXED | attente de la version publiée ajoutée ; réussis sur Azure |
| CM-1 | Prometheus | PASS | toutes les cibles lues, Azure comprise |
| CM-2 | Tableaux de bord Grafana | PASS | six tableaux, huit visualisations demandées |
| CM-3 | Alertes | FIXED | la règle de latence oubliait Azure ; dix règles testées |
| EXP-1 | Import inutilisé | PASS | déploiement bloqué par Ruff |
| EXP-2 | Formatage | PASS | déploiement bloqué par Black |
| EXP-3 | Assertion incorrecte | PASS | déploiement bloqué par Pytest |
| EXP-4 | Quality Gate | PASS | déploiement bloqué par SonarQube |
| EXP-5 | Seuil F1 impossible | FIXED | premier essai non valable, refait ; modèle refusé |
| EXP-6 | Seuil JMeter trop bas | FIXED | premier essai non valable, refait ; 164 ms > 10 ms |
| EXP-7 | Nouvel hyperparamètre | PASS | entraînement et déploiement automatiques |
| EXP-8 | Arrêt de l'App Service | PASS | alerte en 1 min 50 s, puis retour à la normale |
| EXP-9 | Prédictions visibles | PASS | compteur de 4 à 34 dans Grafana |

Au total, 20 exigences sont PASS et 10 sont FIXED : les 30 sont satisfaites, sous réserve de l'accord du professeur sur les deux adaptations ci-dessus. Le détail des preuves se trouve dans le dépôt, document `09_FINAL_VALIDATION_MATRIX.md`.

# Conclusion

Le TP demandait une chaîne capable de transformer une modification du code en service déployé et surveillé. Elle fonctionne sur un projet réel : un push sur `main` passe par dix jobs, remplace le modèle en ligne par le champion, puis le surveille. La première exécution sur `main` a été bloquée, car un autre programme ralentissait la machine pendant le test de charge ; la suivante a réussi.

Les contrôles ont servi. Ils ont révélé des requêtes trop lentes, une règle de promotion incomplète, une alerte qui ignorait Azure et un contrôle de déploiement trop rapide. Aucun seuil n'a été abaissé pour obtenir un pipeline vert.

La suite la plus utile serait de constituer un jeu de photos de vraies façades. C'est la condition pour que ce modèle serve un jour aux inspections de Résidia.

# Références

- GitHub, [Secure use reference](https://docs.github.com/en/actions/reference/security/secure-use)
- Microsoft, [Deploy to App Service by using GitHub Actions](https://learn.microsoft.com/en-us/azure/app-service/deploy-github-actions)
- Microsoft, [App Service on Linux pricing](https://azure.microsoft.com/en-us/pricing/details/app-service/linux/)
- MLflow, [Model Registry workflows](https://mlflow.org/docs/latest/ml/model-registry/workflow/)
- Ultralytics, [MLflow integration](https://docs.ultralytics.com/integrations/mlflow)
- SonarSource, [Introduction to quality gates](https://docs.sonarsource.com/sonarqube-server/quality-standards-administration/managing-quality-gates/introduction-to-quality-gates)
- Apache, [JMeter: Getting started](https://jmeter.apache.org/usermanual/get-started.html)
- Prometheus, [Metric and label naming](https://prometheus.io/docs/practices/naming/)
- Grafana, [Provision alerting resources](https://grafana.com/docs/grafana/latest/alerting/set-up/provision-alerting-resources/file-provisioning/)
