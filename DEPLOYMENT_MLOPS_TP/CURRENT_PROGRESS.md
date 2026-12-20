# Progression : terminé le 20 décembre 2026

Les 30 exigences du TP sont satisfaites : 20 PASS et 10 FIXED. Détail et preuves : [matrice](09_FINAL_VALIDATION_MATRIX.md).

## État final

| Élément | État |
|---|---|
| Pull request 2 | fusionnée dans `main` (`7a09977`) |
| Pipeline sur `main` | [50575193953](https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50575193953) : 10 jobs sur 10, déclenché par le push, première tentative |
| Azure | en ligne, plan F1 à 0 $, modèle v5 |
| Champion MLflow | v5, le même fichier que sur Azure (SHA-256 `47f5a70c5b87…`) |
| SonarQube | 3 Quality Gates réussis : 88,1 %, 80,7 %, 80,9 % |
| JMeter | `/predict` 267 ms, route la plus lente 360 ms, 0 % d'erreur |
| Surveillance | toutes les cibles lues, arrêt réel d'Azure détecté les 19 et 20 décembre |
| elkarmi.com | en ligne, non redéployé, `AI_PROVIDER=reference` |

## Exécutions

| Exécution | Objet | Résultat |
|---|---|---|
| 50497518255 | entraînement complet, v5 | réussi |
| 50507951456 | premier déploiement Azure | réussi |
| 50509418564 | nouvel hyperparamètre, v7 | réussi, déploiement relancé une fois |
| 50566035412 | v8 refusée par la règle renforcée | annulé volontairement pendant un envoi trop lent |
| 50569729488 | dernier pipeline de la branche | réussi à la deuxième tentative, coupure réseau à la première |
| 50571998257 | première exécution sur `main` | échec JMeter, PC occupé par un autre programme, rien n'a été déployé |
| **50575193953** | **pipeline final sur `main`** | **réussi** |
| 50577542243 | redéploiement manuel depuis `main` | réussi |

Échecs volontaires : 50492799643, 50492802440, 50492808386, 50495195124, 50495216566, 50497515219.

## Reste à la charge de l'étudiant

1. Faire valider par le professeur le seuil F1 de 0,67 et l'hébergement de la seule API sur Azure.
2. Supprimer dans SonarQube l'ancien projet « Residia MLOps », devenu inutile.
3. Ne jamais fusionner les branches `tp-exp/*`.

Limites : [rapport, partie 11.2](10_FINAL_REPORT.md). Démonstration : [guide](11_GUIDE_PRESENTATION.md).
