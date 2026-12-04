# 18 — Planification du retour au H (ISS-45)

Date : 1er déc. 2026. Statut : **corrigé, mesuré hors vol et validé en vol dans les deux profils** (§7).

## 1. Symptôme

Deux vols ont fini par un atterrissage de sécurité loin du H, après « Path planning exceeded deadline » (45 s) :

| Run | Profil | Départ du retour | Résultat |
|---|---|---|---|
| `…213641_45004` | capteurs | (−30,6 ; 85,2 ; 9,9) | Repli `AUTO.RTL` puis `AUTO.LAND`, posé **à 90,3 m du H** |
| `…231839_72202` | stable (caméra coupée) | (−52,9 ; 85,5 ; 9,8) | Posé **à 100,4 m du H** |

Durées de recherche **en vol**, relevées dans les journaux `[RETURN_ROUTE_PLAN]` :
- 16 000 nœuds A* en 26 à 28 s (profil capteurs, environ 600 nœuds/s) ;
- jusqu'à 22 s pour 15 000 nœuds en profil stable.

## 2. Causes (mesurées)

1. **Le calcul partageait le verrou Python (GIL) avec le pilotage.** La recherche tournait dans un fil du processus `path_follower`. Ce processus traite aussi :
   - la pose ;
   - le battement de profondeur à 4 Hz ;
   - l'installation de la carte OctoMap ;
   - la boucle de contrôle.

   Hors vol, le même A* traite environ 3 400 nœuds/s ; en vol, environ 600. Le banc d'essai le reproduit : avec une charge Python concurrente de 80 %, l'ancien code passe de 9 s à 43–56 s sur le cas `45004`.
2. **Test de dégagement coûteux.** Chaque point testé parcourait en Python tous les voxels OctoMap situés dans le rayon de dégagement. Avec le dégagement de retour (2,5 m + 1,0 m en profil capteurs), cela fait environ 1 000 voxels de façade par point. De plus, les 26 arêtes de chaque nœud développé étaient contrôlées, échantillonnées tous les 0,1 m, alors qu'une seule est conservée.
3. **Budgets cumulés au-delà du délai.** Chaque stratégie de retour avait son propre budget :

   | Stratégie | Budget |
   |---|---|
   | A* au dégagement de retour | 27 s |
   | Variantes de l'A* | environ 11 s |
   | A* à la marge d'inspection | 27 s |

   La somme dépassait 45 s, si bien que le contrôleur abandonnait avant d'atteindre la stratégie du corridor déjà parcouru, pourtant peu coûteuse.
4. **Profil capteurs** : la carte OctoMap est dans le repère EKF2, qui dérive par rapport aux volumes statiques. Moins de voxels sont alors « absorbés » par les volumes statiques, et il en reste davantage à tester.

La perte de caméra n'était pas en cause dans `72202` : les images de profondeur arrivaient toujours (3,1 Hz). Comme dans `45004`, il y avait environ 44 000 voxels.

## 3. Correctifs

Aucune protection n'est retirée. Les marges, le délai de 45 s et le repli « atterrissage sur place » sont **inchangés**.

| Correctif | Fichier | Effet sur les décisions |
|---|---|---|
| Test de dégagement exact par la distance au centre du voxel le plus proche (un seul appel KD-tree en C) ; le test boîte exact n'est fait que dans la bande `[dégagement, dégagement + demi-diagonale]` | `safety/obstacles.py` | **Identique** : prouvé par encadrement, vérifié sur 3 000 points et 400 segments aléatoires contre l'ancienne règle |
| Échantillons d'un segment testés en un seul lot (mêmes échantillons, même formule) | `safety/obstacles.py` | **Identique** (même vérification) |
| A* à évaluation paresseuse des arêtes : seule l'arête parent → nœud est vérifiée, au moment où le nœud sort de la file ; une arête bloquée est remplacée par celles des autres voisins déjà fermés | `safety/trajectory.py` | Chaque arête de la route rendue est vérifiée par le **même** `segment_free` (test : chaque arête repasse le test de référence) |
| Une seule échéance pour toutes les stratégies de retour (80 % de `planning_timeout`) | `safety/trajectory.py` | Mêmes stratégies, même ordre, mêmes cartes ; aucune ne peut plus faire dépasser le délai aux autres |
| Recherche dans un **processus séparé** (`spawn`), sans partage du GIL ; repli automatique sur l'ancien fil si le processus est indisponible ou meurt | `safety/planning_worker.py`, `safety/ros_guard.py` | Même fonction, sur une copie de la même carte ; diagnostics renvoyés au contrôleur |

Une ancienne trajectoire n'est jamais considérée sûre sans revérification : `cached_route_is_safe` reste appelé contre la carte vivante.

## 4. Mesures avant / après

Banc d'essai : `scripts/evaluation/bench_return_planning.py`.
- **Carte statique** : la carte exacte du run (`world.sdf`, configuration).
- **Trajectoire** : celle de l'enregistrement.
- **Voxels vivants reconstitués** : l'OctoMap n'est pas enregistrée. Les faces visibles des volumes sont échantillonnées à 0,2 m, avec un décalage de repère de (0,3 ; 0,3 ; 0,5) m pour imiter la dérive EKF2.
- **Charge** : Python concurrente de 80 %, qui imite les rappels ROS.

Mêmes entrées pour les deux versions : 4 runs et 24 départs (retours réels et positions survolées).

| | Médiane | p95 | Maximum | Retours trouvés dans le délai |
|---|---|---|---|---|
| **Avant** (fil partagé, ancien A*) | 7,9 s | **69,8 s** | **73,0 s** | 18/24 (75 %) |
| **Après** (processus séparé, nouveau code) | **2,3 s** | **4,1 s** | **6,0 s** | 23/24 (95,8 %) |

Le cas restant est refusé avant toute recherche, par les deux versions : son point de départ (16,4 m) est hors de la zone sûre (`invalid_endpoint`). Sur les 23 départs valides, le nouveau code réussit à 100 %.

Les deux retours qui ont échoué en vol :

| Cas | Avant | Après |
|---|---|---|
| `45004` (capteurs), 3 départs | 54,9 s, 54,0 s, 69,8 s | 2,5 s, 2,1 s, 2,2 s |
| `72202` (stable) | 31,3 s | 2,9 s |

Sans charge concurrente, sur les 2 runs en échec :

| Version | Médiane | Maximum |
|---|---|---|
| Ancien code | 8,1 s | 9,9 s |
| Nouveau code, en fil | 8,9 s | 10,1 s |
| Nouveau code, en processus | 3,1 s | 3,4 s |

Fichiers : `evidence/iss45_return_planning/{before,after,before_gil80,after_thread_gil80,after_process_gil80,wide_before,wide_after}.json`, script `run_wide.sh`.

## 5. Tests ajoutés

`tests/navigation/test_return_planning_performance.py` (9 tests) :
- équivalence exacte avec la règle d'origine : points, bande limite, segments ;
- chaque arête rendue revérifiée ;
- arête bloquée contournée ;
- échéance unique respectée ;
- copie de carte sans caches, aux décisions identiques ;
- processus séparé : même route que l'exécution directe ;
- repli sur le fil.

`test_saada_return.py` est adapté à la nouvelle interface (`submit_search('return_route', …)`), avec les **mêmes** vérifications d'arguments.

## 6. Reste à faire

- Appliquer les correctifs au dépôt **après la fin de la mission utilisateur en cours** (`b7c2c294`). Ses sorties suivantes relisent les scripts : rien n'est modifié pendant son vol. Les correctifs sont développés et testés dans `PROJECT_FINALIZATION/dev_iss45/`, une copie.
- Lancer la suite complète dans le conteneur ROS.
- Valider en vol, sur la pile isolée, dans les deux profils : retour au H depuis le point le plus éloigné, et scénario `camera_kill`.

## 7. Validation en vol (1er déc., pile isolée)

| Vol | Profil | Départ du retour | Calcul du retour | Atterrissage |
|---|---|---|---|---|
| `…090944_20154` (caméra coupée en vol ; retour déclenché par la garde mémoire, voir ISS-54) | stable | (−45,1 ; 78,8 ; 11,5), environ 90 m du H | **0,78 s** (1 297 nœuds), processus séparé | **Sur le H à 0,072 m**, désarmé |
| `…102753_1936` (logements L13/L14, 6/6 points) | **capteurs (EKF2)** | (−53,0 ; 85,1 ; 10,1) : la zone de l'échec du 30 nov. | **1,24 s** (5 307 nœuds) | **Sur le H à 0,033 m**, désarmé, `succeeded` |

Avant correctif, ces mêmes scénarios ont fini posés à 100,4 m et 90,2 m du H.

Autres constats de ces vols :
- **ISS-57** : en profil capteurs, 5 photos sur 6 sont refusées comme preuves (écart de 0,32 à 0,39 m > 0,3 m), car l'erreur horizontale d'EKF2 est de 0,15 à 0,4 m. Tolérance inchangée.
- **ISS-58** : la sortie 2 a été refusée au démarrage (synchronisation des poses Gazebo/PX4). C'est un refus sûr, traité en Phase 2.
