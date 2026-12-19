# Déploiement automatisé d'un système intelligent : application à Résidia

**TP intégrateur MLOps : CI/CD, entraînement continu, Azure, supervision**

19 décembre 2026. Branche `feat/devops-mlops-tp`.

> **Brouillon, à mettre à jour avant remise** : écrit avant le déploiement sur Azure. Les résultats à jour sont dans [CURRENT_PROGRESS.md](CURRENT_PROGRESS.md) et [la matrice](09_FINAL_VALIDATION_MATRIX.md).

## 1. Résumé

Le TP propose une chaîne automatisée autour d'un classifieur Iris. Nous l'avons appliquée à un modèle YOLO11 qui détecte cinq types de défauts sur des photos de façades prises par un drone simulé.

| Point | Résultat |
|---|---|
| Pipeline | vert : 9 jobs de validation réussis, déploiement non demandé sur cette branche |
| Blocages volontaires (Ruff, Black, Pytest, SonarQube, F1, JMeter) | 6 sur 6, chacun pour la bonne raison |
| JMeter sur `/predict` | 200 requêtes, 0 % d'erreur, P95 de 131 ms |
| Modèle servi | F1 0,799 et mAP50 0,810 sur des bâtiments exclus de l'entraînement |
| Supervision | 6 tableaux de bord, 10 alertes, panne réelle détectée |
| **Azure** | **non déployé** : connexion au compte étudiant nécessaire |

Sur 30 exigences : 24 validées, 3 partielles et 3 bloquées, toutes les six à cause d'Azure.

## 2. Périmètre

Le service YOLO est **indépendant** de Résidia. Les inspections de l'application continuent d'utiliser une base de référence d'anomalies ; elles n'appellent ni YOLO ni un autre modèle. Ce choix isole le TP du site en ligne, qui n'a pas été modifié.

## 3. Architecture

```mermaid
flowchart TB
  subgraph GH[GitHub]
    R[Dépôt] --> A[Actions : qualité, tests, déploiement]
  end
  subgraph PC[Machine locale]
    N[Runner] --> SQ[SonarQube]
    N --> ML[MLflow et GPU]
    N --> V[Environnement isolé et JMeter]
    P[Prometheus] --> G[Grafana et alertes]
  end
  subgraph AZ[Azure F1, prévu]
    S[Service d'inférence FastAPI]
  end
  A --> N
  A -->|OIDC| S
  P -->|jeton| V
  P -->|HTTPS et jeton| S
```

| Outil du TP | Utilisation |
|---|---|
| GitHub Actions | 10 jobs, dont 5 hébergés par GitHub et 4 sur la machine locale avant le déploiement |
| Ruff, Black, Pytest, SonarQube | intégration continue |
| MLflow | suivi des entraînements et registre des modèles |
| JMeter | 20 utilisateurs, montée en 5 s, 10 boucles |
| Azure App Service | Python 3.11, plan gratuit F1 |
| Prometheus, Grafana | supervision |

Un runner local est nécessaire : SonarQube n'écoute que sur cette machine et l'entraînement demande un GPU. Il n'accepte que le propriétaire du dépôt et jamais les pull requests.

## 4. Intégration continue

Un job ne démarre que si les précédents ont réussi.

| Suite | Résultat dans le pipeline vert |
|---|---|
| Inférence, entraînement, supervision, performance | 65 tests réussis |
| API de Résidia (SQLite) | 171 réussis, 1 ignoré |
| API de Résidia (PostgreSQL 17) | 172 réussis |
| Interface | 58 tests Vitest, 3 parcours dans un navigateur |
| Simulateur | 557 réussis, 2 ignorés, sans vol |

| Quality Gate | Couverture nouvelle (≥ 80 %) | Duplication (≤ 3 %) | Nouvelles anomalies (0) |
|---|---|---|---|
| Code du TP | 87,9 % | 0 % | 0 |
| Application | 80,5 % | 0 % | 0 |
| Simulateur | 80,9 % | 0 % | 0 |

Le code historique n'a pas été reformaté : seules ses erreurs graves bloquent le pipeline.

## 5. Entraînement continu

Le jeu de données contient 1 628 photos simulées, annotées automatiquement par projection de la géométrie 3D des défauts. Les bâtiments sont séparés : 8 pour l'entraînement, 2 pour la validation, 6 pour le test.

Un nouveau modèle doit respecter des planchers (F1 ≥ 0,67, mAP50 ≥ 0,65) **et** faire au moins aussi bien que le champion. Sinon le champion reste en service.

**Adaptation à valider.** Le TP fixe F1 ≥ 0,90 pour Iris, un problème simple. Sur nos défauts, le meilleur modèle atteint 0,799. Garder 0,90 bloquerait tout déploiement.

### Entraînement complet

| Candidat (entraînement complet) | Durée | F1 (validation) | mAP50-95 (validation) |
|---|---|---|---|
| YOLO11n, poids COCO | 10 min 43 s | 0,754 | 0,511 |
| YOLO11s, poids COCO | 18 min 54 s | 0,772 | 0,551 |
| **YOLO11s, à partir du champion** | 13 min 30 s | **0,781** | **0,606** |

Le meilleur candidat est ensuite jugé sur les bâtiments de test :

| Mesure (test) | Ancien champion (v1) | Nouveau champion (v5) |
|---|---|---|
| Précision | 0,815 | **0,894** |
| Rappel | 0,696 | **0,723** |
| F1 | 0,751 | **0,799** |
| mAP50 | 0,724 | **0,810** |
| mAP50-95 | 0,483 | **0,589** |

| mAP50 par classe | v1 | v5 |
|---|---|---|
| Fissure | 0,931 | 0,931 |
| Fuite | 0,966 | 0,939 |
| Abscission | 0,845 | 0,942 |
| Renflement | 0,616 | 0,649 |
| Corrosion | 0,259 | 0,590 |

La version 5 respecte toutes les règles et a été promue automatiquement ; la version 1 est conservée. Seule la fuite recule légèrement, dans la tolérance de 0,10. La corrosion reste le point faible : rappel de 0,179, donc 82 % des défauts manqués.

Machine pendant l'entraînement : 79 °C au maximum, 4,9 Go de VRAM, au moins 8,7 Go de RAM libres.

![Registre MLflow : la version 5 porte l’alias champion, la version 1 l’alias previous](evidence/mlflow/registry.png)

## 6. Performances

| Requête | Erreurs | Moyenne | P95 (≤ 500 ms) |
|---|---|---|---|
| `POST /predict` | 0 % | 102 ms | 131 ms |
| Tableau de bord | 0 % | 275 ms | 424 ms |
| Inspections | 0 % | 204 ms | 319 ms |
| Bâtiments | 0 % | 122 ms | 205 ms |
| Rapports | 0 % | 94 ms | 170 ms |

Les premières mesures dépassaient le seuil : 628 ms pour la prédiction et 731 ms pour le tableau de bord. Nous avons corrigé le format des images et regroupé les requêtes SQL, sans modifier les seuils.

![Rapport JMeter](evidence/jmeter/inference.png)

## 7. Expérimentations de la page 39

Pour les six premières, le déploiement était explicitement demandé. Seul l'échec l'a bloqué.

| Modification | Résultat observé | Statut |
|---|---|---|
| Import inutilisé | Ruff : `F401 calendar imported but unused` | validé |
| Formatage | Black : 1 fichier à reformater | validé |
| Assertion fausse | Pytest : 1 échec, 49 réussites | validé |
| Quality Gate | SonarQube : 2 nouvelles anomalies pour 0 admise | validé |
| Seuil F1 de 0,99 | 0,732 < 0,990, aucun modèle déployable | validé |
| Seuil JMeter de 10 ms | P95 de 164 ms, 0 % d'erreur | validé |
| Hyperparamètres modifiés | nouvel entraînement lancé seul ; déploiement en attente d'Azure | partiel |
| Arrêt du service | alerte après 90 s, levée après redémarrage ; essai local | partiel |
| Envoi de prédictions | compteur de 207 à 267 pour 60 photos | validé (local) |

Les premiers essais des expériences 5 et 6 ont échoué pour une autre raison : un outil GPU introuvable par le runner. Ils ont été écartés puis refaits.

## 8. Supervision

Prometheus collecte les métriques du service, de l'API de validation, de la machine et du simulateur, ainsi que la disponibilité du site public. Les points d'accès exigent un jeton et aucune donnée personnelle n'est collectée.

![Tableau de bord YOLO](evidence/grafana/dashboard_yolo.png)

Les dix alertes ont été rejouées par Prometheus sur des données fictives (23 cas), car on ne provoque pas une batterie faible ou un échec de mission. Ce contrôle a révélé que l'alerte de latence oubliait la cible Azure ; elle est corrigée.

![Règles d'alerte](evidence/grafana/alert_rules.png)

## 9. Azure

Tout est préparé : script de création limité au plan gratuit F1, identité OIDC sans mot de passe, déploiement, smoke tests et retour arrière. Le paquet a été répété avec Python 3.11, 1 CPU et 1 Go de RAM : il utilise 241 Mo.

**Rien n'a été créé.** Il reste à connecter le compte étudiant, à vérifier les régions autorisées, puis à fusionner dans `main` pour prouver le déploiement automatique.

L'application complète et le simulateur restent hors d'Azure : ils dépassent le plan gratuit (1 Go de RAM, 60 minutes de CPU par jour).

## 10. Limites

- Les photos sont simulées : les scores ne valent pas pour de vraies façades.
- La corrosion est mal détectée : 82 % des défauts sont manqués.
- Le tableau de bord de l'application reste proche du seuil (424 ms pour 500 ms).
- L'API en ligne n'envoie pas encore ses métriques : la redéployer était hors périmètre. Seule sa disponibilité est suivie.
- Les alertes s'affichent dans Grafana, sans envoi d'e-mail.
- GitHub gratuit ne permet pas de protéger `main` sur un dépôt privé : le pipeline bloque le déploiement, pas un push direct.

## 11. Questions pour le professeur

1. Le seuil F1 de 0,67, avec l'obligation d'égaler le champion, est-il accepté à la place de 0,90 ?
2. Déployer seulement le service d'inférence sur Azure, et garder le simulateur en local, est-il accepté ?

## 12. Documentation utilisée

- [GitHub : sécurité des workflows et runners](https://docs.github.com/en/actions/reference/security/secure-use)
- [Azure : déploiement avec GitHub Actions](https://learn.microsoft.com/en-us/azure/app-service/deploy-github-actions)
- [Azure : tarifs d'App Service Linux](https://azure.microsoft.com/en-us/pricing/details/app-service/linux/)
- [MLflow : registre et alias](https://mlflow.org/docs/latest/ml/model-registry/workflow/)
- [Ultralytics : intégration MLflow](https://docs.ultralytics.com/integrations/mlflow)
- [SonarQube : Quality Gates](https://docs.sonarsource.com/sonarqube-server/quality-standards-administration/managing-quality-gates/introduction-to-quality-gates)
- [JMeter : prise en main](https://jmeter.apache.org/usermanual/get-started.html)
- [Prometheus : métriques et étiquettes](https://prometheus.io/docs/practices/naming/)
- [Grafana : alertes par fichiers](https://grafana.com/docs/grafana/latest/alerting/set-up/provision-alerting-resources/file-provisioning/)
