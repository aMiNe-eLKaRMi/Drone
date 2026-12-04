# FINAL_TEST_COVERAGE_REPORT — tests et couverture (4 déc. 2026)

## 1. Résultats

| Suite | Environnement | Résultat | Couverture |
|---|---|---|---|
| AppDrone backend (pytest) | Python 3.14, SQLite de test | **118 réussis, 1 ignoré** | **87 %** des lignes (`app/`) |
| dont `app/ai` (34 tests) | idem | réussis | **92 %** : groq 96, imaging 96, photos 91, quota 99, router 90, schemas 100, service 86 |
| AppDrone frontend (Vitest) | Node + jsdom (fichiers DOM uniquement) | **33/33** ; `tsc` sans erreur | nouveaux fichiers : `ai.ts` 100 %, `AiPhotoViewer.tsx` 97 %, `AiAnalysisPage.tsx` 85 %, `useAuthImage.ts` 87 % |
| Paquet ROS `uas_earthen_inspection` | conteneur `uas_sim`, ROS Humble | **72/72** | — |
| Simulateur `tests/` | conteneur `uas_sim` | **515 réussis, 1 ignoré** | rapport existant dans `coverage-reports/` |

La couverture globale du frontend (≈ 47 %) reste faible à cause d'anciennes pages non testées (`ModelViewer.tsx`, `context.tsx`, `components.tsx`). Sonar mesure la couverture du **nouveau code**, que ces tests couvrent.

## 2. Ce que testent les nouveaux tests

**Backend (IA)** :
- validation stricte et cohérence des réponses du modèle ;
- erreurs 429, 401/403, 5xx, délais et réponses invalides ; masquage de la clé et des identifiants d'organisation ;
- limiteur de quota, plafond journalier, file persistante, reprise après redémarrage, cache, idempotence, confirmation des analyses en masse ;
- modes standard, détaillé et adaptatif ; promotion en anomalie après confirmation humaine uniquement ;
- photos de vol : seules les captures acceptées sont retenues, l'empreinte SHA-256 est vérifiée, les chemins hors racine sont refusés ;
- le paramètre de raisonnement n'est envoyé que s'il est demandé et fait partie de la clé de cache.

**Frontend (DOM)** :
- revue d'un constat : confirmer, écarter, rétablir, changer la classe ;
- correction de la zone au tracé et ajout manuel avec zone ;
- zoom et masquage des annotations ;
- proposition de revisite, envoyée seulement après confirmation explicite ;
- confirmation d'une analyse massive (`confirm_mass` n'est envoyé qu'après le clic) ;
- annulation et relance des tâches, liste des erreurs, filtres, pagination, sélection ;
- serveur désactivé, fournisseur suspendu, erreurs d'API affichées.

**Simulateur** : `capture_validation_node` (rejet explicite, attente de la profondeur correspondante, accusé de capture sans modèle) et lecture des runs antérieurs.

## 3. Corrections apportées aux tests existants

- `test_saada_real_metadata` dépendait du montage Docker `/simulator`. Hors Docker, il utilise désormais le fichier du dépôt simulateur voisin et n'est ignoré que s'il est absent.
- Tests du nœud de détection : portés vers `capture_validation_node` ; le test GPU/RTX est archivé avec son module.

## 4. Rapports pour SonarQube

`coverage-reports/backend-coverage.xml` et `coverage-reports/frontend/lcov.info` ont été régénérés. `sonar_scan.sh` les régénère désormais avant chaque analyse.

## 5. Statut : **VALIDÉ** pour les tests. La Quality Gate SonarQube reste **BLOQUÉE** (jeton absent).
