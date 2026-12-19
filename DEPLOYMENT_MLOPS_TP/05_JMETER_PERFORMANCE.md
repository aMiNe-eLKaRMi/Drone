# 05 – JMeter

Plans : `performance/test.jmx` (inférence, celui du TP) et `performance/backend.jmx` (API). Lancement : `performance/run.sh`, qui n'accepte que les ports de l'environnement isolé (8010, 8011), jamais la production ni une simulation.

| Paramètre | Valeur |
|---|---|
| Utilisateurs | 20 |
| Montée en charge | 5 s |
| Boucles | 10 |
| Erreurs | ≤ 1 % |
| P95 | ≤ 500 ms |

Chaque type de requête doit respecter les seuils, pas seulement la moyenne. `check_results.py` transforme les résultats en décision : un dépassement arrête le pipeline.

**Exception justifiée :** la connexion par mot de passe est mesurée à part, avec 4 utilisateurs et un seuil de 1 500 ms. Son chiffrement (Argon2id) est lent exprès, et l'API limite chaque compte à 10 connexions en 15 minutes. Son P95 mesuré est de 162 ms, sur 4 connexions seulement.

**Hors charge :** aucune simulation, génération de vidéo ou mission n'est lancée par JMeter.

## Résultats dans le pipeline vert ([exécution 50497487490](https://github.com/aMiNe-eLKaRMi/Drone/actions/runs/50497487490))

| Requête | Nombre | Erreurs | Moyenne | P95 |
|---|---|---|---|---|
| **POST /predict** | 200 | 0 % | 102 ms | **131 ms** |
| GET /api/dashboard | 200 | 0 % | 275 ms | 424 ms |
| GET /api/inspections | 200 | 0 % | 204 ms | 319 ms |
| GET /api/buildings | 200 | 0 % | 122 ms | 205 ms |
| GET /api/reports | 200 | 0 % | 94 ms | 170 ms |
| GET /api/health | 200 | 0 % | 53 ms | 118 ms |
| Connexion (4 utilisateurs) | 4 | 0 % | 115 ms | 162 ms |

Preuves : rapports HTML et JTL dans `evidence/jmeter/`.

![Rapport JMeter de l'inférence](evidence/jmeter/inference.png)

## Corrections apportées grâce aux mesures

| Mesure | Cause | Correction | Après |
|---|---|---|---|
| `/predict` P95 628 ms | images carrées, 40 % de bords inutiles | export 384 × 640, parité des détections vérifiée | 131 à 322 ms |
| `/api/dashboard` P95 731 ms | 50 requêtes SQL par appel | chargement groupé, 28 requêtes, réponses identiques | 409 à 482 ms |

La marge du tableau de bord est faible : une machine plus chargée pourrait dépasser 500 ms.

Source : [JMeter, mode ligne de commande et rapport HTML](https://jmeter.apache.org/usermanual/get-started.html).
