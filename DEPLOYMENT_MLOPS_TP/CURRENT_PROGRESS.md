# Progression : 20 décembre 2026

Travail repris le 20 décembre. La fusion dans `main` est autorisée si toutes les validations réussissent.

- [x] Reprise après l'extinction du PC : services revenus seuls, sauf l'environnement de validation (corrigé)
- [x] CT-4 prouvé : la v8 a été refusée par le pipeline, mAP50-95 de 0,584 contre 0,589 (exécution 50566035412)
- [x] Envoi unique de chaque modèle vers GitHub, cache local des actions du runner
- [ ] Pipeline de la branche entièrement vert (50569729488)
- [ ] Fusion de la pull request 2, déploiement automatique depuis `main`
- [ ] Contrôle d'Azure et de la surveillance après le déploiement
- [ ] Rapport PDF et Word, guide

Ce qui suit décrit l'état au 19 décembre, 17 h 30.

## État des 30 exigences

**28 PASS, 2 PARTIAL, 0 BLOCKED.** Détail et preuves : [matrice](09_FINAL_VALIDATION_MATRIX.md).

| État | Exigences |
|---|---|
| PASS | CI-1, CI-2, CI-3, CI-4, CI-5, CI-6, CI-7, CT-1, CT-2, CT-3, API-1, PERF-1, PERF-2, CD-1, CD-2, CD-4, CM-1, CM-2, CM-3, EXP-1, EXP-2, EXP-3, EXP-4, EXP-5, EXP-6, EXP-7, EXP-8, EXP-9 |
| PARTIAL | **CD-3** : déploiement automatique depuis `main`, possible seulement après la fusion |
| PARTIAL | **CT-4** : règle de promotion corrigée et testée, pas encore exécutée dans le pipeline |

À valider par le professeur : F1 ≥ 0,67 au lieu de 0,90, et seul le service d'inférence sur Azure.

## Pipelines GitHub Actions

| Exécution | Objet | Résultat |
|---|---|---|
| 50497487490 | premier pipeline principal vert, sans déploiement | réussi |
| 50497518255 | entraînement complet, v5 promue | réussi |
| 50505110773 | premier essai Azure | 9 validations réussies, déploiement refusé : quota gratuit épuisé |
| 50507568453 | deuxième essai | échec réseau (ETIMEDOUT) pendant l'envoi d'un rapport |
| **50507951456** | **premier déploiement Azure, v6** | **10 jobs sur 10** |
| 50509418564 | EXP-7, v7 entraînée et déployée | 10 sur 10, job de déploiement relancé une fois |
| 50510467043 | contrôles de la pull request (commit `a089e35`) | réussi ; les commits suivants n'ont pas été contrôlés |
| **50510742416** | pipeline final de la branche | **annulé pour la pause**, pendant SonarQube, avant tout entraînement |

Échecs volontaires, tous validés : EXP-1 50492799643, EXP-2 50492802440, EXP-3 50492808386, EXP-4 50495195124, EXP-5 50495216566, EXP-6 50497515219.

## Azure

- <https://residia-yolo-inference.azurewebsites.net> : en service, plan Free F1 (0 $), Spain Central, limite de dépense activée.
- Groupe `rg-residia-mlops` : application, plan, identité OIDC. Rien à supprimer.
- Il fonctionne sans le PC et se met en veille sans visite.
- L'API des coûts ne couvre pas l'offre étudiante : solde à lire sur <https://www.microsoftazuresponsorships.com/Balance>.
- P95 d'environ 650 ms sur ce plan, au-dessus de 500 ms.

## Modèles

| | Version | F1 | mAP50 | mAP50-95 |
|---|---|---|---|---|
| **Champion dans MLflow** | **v5** | 0,799 | 0,810 | 0,589 |
| **Déployée sur Azure** | **v7** | 0,806 | 0,811 | 0,570 |

L'écart est connu : v6 et v7 ont été promues alors que leur mAP50-95 baissait. L'alias `champion` a été rendu à v5 à la main, `previous` est v1. Le prochain déploiement remplacera v7 par le champion. Les 7 versions sont conservées.

## Terminé

- Pipeline complet, 3 Quality Gates, 9 expériences de la page 39.
- Entraînement complet sur la RTX 4060, registre MLflow.
- API Azure, OIDC, smoke tests, Prometheus, 6 tableaux Grafana, 10 alertes.
- Stabilité JMeter : tableau de bord 429–449 → 197–251 ms ; `/predict` 237–570 → 111–279 ms.
- Guide de présentation (document 11) et `scripts/demo.sh`.

## Restant

1. Relancer le pipeline de la branche avec les dernières corrections.
2. Fusionner la pull request 2, puis vérifier le déploiement automatique depuis `main`.
3. Finir les documents 04 (v6, v7, nouvelle règle) et 10, encore à l'état de brouillon.
4. Reprendre les captures Grafana et MLflow.
5. Produire le rapport PDF et Word et contrôler leur mise en page.
6. Contrôle final de non-régression.

## Problèmes et corrections

| Problème | Correction |
|---|---|
| Azure vide en redémarrage permanent, quota épuisé, 403 | démarrage réglé par le déploiement, surveillance ajoutée ensuite |
| Coupures réseau vers GitHub | couverture et modèle transmis sur la machine locale |
| Contrôle fait avant le démarrage de la nouvelle version | attente de la bonne version, échec après 5 min ; testé en local, pas encore sur Azure |
| mAP50-95 en baisse malgré la promotion | mesure ajoutée à la règle |
| P95 instable | compteurs SQL regroupés, modèle exécuté par OpenVINO (détections identiques sur 628 photos) |

Liste complète : [document 03](03_CI_CD_PIPELINE.md).

## Reprendre

1. Démarrer Docker Desktop, ouvrir un terminal WSL :

```
cd ~/Project/Drone
git status
scripts/demo.sh start
scripts/demo.sh status
```

2. Seulement quand vous voulez relancer. Cette commande **entraîne (1 min environ) et déploie sur Azure** :

```
gh workflow run ci-cd.yml -R aMiNe-eLKaRMi/Drone --ref feat/devops-mlops-tp -f training=auto -f deploy=true
```

3. Si tout est vert, pousser un commit sans `[skip ci]` pour relancer les contrôles de la pull request, puis la fusionner avec un message de fusion sans `[skip ci]`. La fusion lance le pipeline et le déploiement.

Outils de travail (captures, générateur PDF et Word, journaux) : `~/.local/share/residia-mlops/session-2026-12-19/`. Pour le générateur : `cd doc && npm ci`, puis `node build.mjs <rapport.md> <sortie>`.
