# ReferenceDefectProvider — base de référence visuelle préannotée

Mise à jour : 8 déc. 2026. Statut : en service sur la pile de test (8081/8001) et en production (8080/8000). La base grandit avec la campagne globale.

## 1. Ce que c'est, et ce que ce n'est pas

- Une **consultation locale** du fichier `image_defects.json`. Chaque point permanent de la campagne de référence y porte les observations visuelles faites par Claude (Claude Code), photo par photo. 11 points (les anciens `needs_review`) portent la classe décidée par le propriétaire après vérification humaine (`analysis_source = human_review`, `human_review_status = confirmed`) : annotation de référence, nature physique non confirmée scientifiquement.
- Une nouvelle photo de simulation **reprend ces observations** seulement si elle montre le même point, dans le même environnement, avec la même pose et le même cadrage.
- Ce n'est **ni YOLO, ni une IA en temps réel, ni une vérité terrain**. Aucun appel externe n'est fait. Chaque constat reste une suggestion « à examiner » ; un administrateur la confirme ou la rejette avant toute anomalie, tout rapport PDF et toute intervention.
- Le taux de correspondance mesure si la photo a bien été reconnue. **Ce n'est pas une précision de détection.**

## 2. Fournisseurs

| Fournisseur | État | Réglage |
|---|---|---|
| `reference` | **actif par défaut** | `AI_PROVIDER=reference` (docker-compose) |
| `groq` | facultatif, **désactivé** (pas de clé dans les conteneurs, pas d'usage automatique) | `AI_PROVIDER=groq` + `GROQ_API_KEY` + `AI_ANALYSIS_ENABLED=true` |
| `yolo` | conservé (modèles, poids, code), **désactivé** ; tout lancement est refusé (409) | — |

## 3. Identité d'un point

- `point_id = B<nn>_FAC<n>_E<nn>_P<échantillon à 6 décimales>`, tiré de `inspection_context.coverage_key` (bâtiment, façade, étage, position normalisée). Exemple : `B09_FAC4_E02_P0.750000`.
- La même règle est codée dans `AppDrone/backend/app/ai/reference.py` et `Autonomous-Drone-Inspection/scripts/reference/reference_tool.py` ; un test vérifie qu'elles donnent le même résultat.
- Le nom du fichier JPEG n'est **jamais** utilisé : un fichier renommé ou une autre mission retrouvent le même point.
- Le point est rattaché à la version de l'environnement (`asset_sha256`, `environment_version` du fichier) et aux paramètres caméra (1280×720, repère `x500_depth_0/rgbd_camera_link/rgbd_camera`).

## 4. Règles de correspondance (`ReferenceDefectProvider.match`)

| Ordre | Contrôle | Échec → statut | Résultat proposé |
|---|---|---|---|
| 1 | Fichier présent et valide (schéma strict pydantic) | `reference_unavailable` | tâche réessayée plus tard (jamais « sans défaut ») |
| 2 | Métadonnées : `coverage_key` | `metadata_missing` | `needs_review` |
| 3 | Point présent dans la base | `reference_not_found` | `needs_review` |
| 4 | Même version d'environnement | `environment_changed` | `needs_review` |
| 5 | Pose caméra disponible (odom − `world_to_odom` = monde) | `metadata_missing` | `needs_review` |
| 6 | Position ≤ 1,0 m, orientation ≤ 15°, similarité de vue ≥ 0,70 | `view_mismatch` | `needs_review` |
| — | Tout est conforme | `matched` | statut et défauts de la référence |

- La similarité de vue est la corrélation de vignettes 32×18 en niveaux de gris. Elle **sert uniquement à vérifier le cadrage**, jamais à décider d'un défaut. Une image uniforme (ciel, image noire) vaut 0.
- Un point absent n'est **jamais** déclaré « sans défaut ».
- Certitude de l'annotation → incertitude du constat : haute → faible, moyenne → moyenne, basse → haute.

## 5. Chaîne métier

1. **Import d'une sortie terminée** (`simulator.py`, lecture de l'état de la mission) : `queue_reference_analysis` crée une tâche par photo acceptée, une seule fois par sortie (clé `auto-reference:<run>`), sans intervention de Claude. Les sorties qui ont servi à construire la référence sont exclues (`reference_source_run`), car les comparer à elles-mêmes ne prouverait rien.
2. **Moteur d'analyse** (file, reprise, cache) : il stocke le résultat (`AiAnalysisResult`, `provider=reference`, 0 requête et 0 jeton) et les constats (`AiFinding`, `pending`), plus `quality.reference_match` (point, écarts, similarité, mission et sortie de référence).
3. **Interface** (Analyse intelligente → photo) : photo nouvelle, panneau « Correspondance de référence (simulation) » avec le statut, le point permanent, les écarts, la mission de référence, la source « Référence préannotée de simulation (examen visuel Claude) — ni YOLO, ni IA en temps réel » et la **photo de référence** (`GET /api/ai/reference/image`, administrateur seulement).
4. **Validation humaine** : `confirm` crée une seule anomalie par constat (index unique `uq_ai_finding_anomaly`, migration ff0107), de source `ai_reference`, avec le titre « … — constat de référence validé » et l'attribution d'appartement « à confirmer ». `reject` ne laisse aucune trace métier.
5. **Rapport PDF** : il indique l'origine « constat de référence préannoté validé par un administrateur ». Viennent ensuite les interventions et les notifications au client et au technicien, inchangées.

L'historique n'est pas modifié : les résultats sont rattachés aux nouvelles photos et missions.

## 6. Fichiers

| Fichier | Rôle |
|---|---|
| `Autonomous-Drone-Inspection/data/reference_defects/image_defects.json` | base de référence (versionnable) |
| `…/image_analysis_progress.json` | avancement : total, analysés, restants, dernier, prochain, répartition, liste `needs_review` |
| `…/annotations.jsonl` | journal en ajout seul des observations ; une correction est une nouvelle ligne (commande `human-review` pour les décisions du propriétaire, avec `previous_status`) |
| `…/images/<point_id>.jpg` | copies des photos de référence, SHA-256 vérifié (ignorées par Git) |
| `…/inventory.json` | inventaire de la campagne : pose, hash, refus, doublons (ignoré par Git) |
| `docker-compose.yml` | montage `…/reference_defects:/simulator/reference:ro`, `AI_PROVIDER`, `REFERENCE_DEFECTS_PATH` |

## 7. Tests

| Suite | Contenu | Résultat |
|---|---|---|
| `backend/tests/test_reference_provider.py` | identité permanente ; schéma (incohérences, chemin `..`, clé fausse) ; même point, autre mission et fichier renommé avec multi-défauts ; sans défaut ; point inconnu ; position, orientation, vue uniforme, environnement changé, pose absente ; référence incertaine ; fichier absent réessayé ; chaîne complète import → tâche automatique idempotente → résultat sans requête → photo de référence (403 client et technicien) → confirmation idempotente en anomalie `ai_reference` ; sortie source exclue ; YOLO refusé ; point revu par un humain servi avec son origine, origine inconnue refusée | 12/12 |
| `tests/analysis/test_reference_tool.py` (simulateur) | règle d'identité identique au backend ; inventaire (refus, SHA-256 faux, doublon de reprise compté une fois, autre mission ignorée, appartement seulement si certain) ; journal tout ou rien ; progression ; assemblage (point non analysé jamais supposé sain) ; contrôle ; vérification humaine (historique conservé, point non analysé ou doublon refusé) | 4/4 |
| Suite backend complète | — | 126 réussis, 1 ignoré |

Les simulations de validation sur 8081 suivent la campagne ; leurs résultats sont dans `GLOBAL_REFERENCE_CAMPAIGN_REPORT.md`.

## 8. Validation sur de nouveaux vols (8 déc. 2026, pile de test 8081)

Seuils inchangés : position ≤ 1 m, orientation ≤ 15°, similarité de cadrage ≥ 0,70, même version d'environnement. Fournisseur `reference` seul, 0 requête externe et 0 jeton sur toutes les photos (colonnes `requests_count` et `prompt_tokens` de `ai_analysis_results`). Aucun appel YOLO ou Groq : `GROQ_API_KEY` absente du conteneur, `AI_ANALYSIS_ENABLED=false`.

### Bâtiment B12, mission `cf438240` (112 points, 2 sorties)

| Mesure | Valeur |
|---|---|
| Photos importées automatiquement | 112 (112 tâches, 112 clés distinctes : aucun doublon) |
| **Taux de correspondance** (`matched`) | **91 / 112 = 81,3 %** |
| `view_mismatch` → `needs_review` | 21 (similarité 0,33 à 0,695 < 0,70 ; position ≤ 0,42 m, orientation ≤ 4,4°) |
| Points de référence avec défaut | 21 / 21 reconnus, avec les mêmes classes |
| Constats proposés | fissure 5, fuite 10, gonflement 4, décollement 4 (dont 2 photos multi-défauts : gonflement + fissure, gonflement + fuite) |
| Points `no_defect` reconnus | 70 ; les 21 non reconnus sont tous des points sans défaut, marqués « à examiner » et **jamais** « sans défaut » |

Ce taux mesure la **reconnaissance du point de vue**, pas une précision de détection. Les échecs se concentrent sur des façades peu texturées des étages E00–E01. À ces étages, de petits écarts de cadrage font varier la signature visuelle. Le système refuse alors de conclure, ce qui est le comportement voulu.

### Appartement B12-E03-A01, mission `7ececca4` (3 points)

Les 3 points d'appartement (positions 0,177 / 0,316 / 0,280) sont hors de la grille de la campagne (pas de 0,0625). Résultat : 3/3 `reference_not_found` → `needs_review`. C'est le cas réel « point inconnu ».

### Chaîne métier sur données réelles (`ref_chain_e2e`)

28 étapes réussies :
- constat de fuite confirmé → anomalie 267 ; une seconde confirmation renvoie la même anomalie ;
- le second constat de la même photo rejoint la même inspection ; un constat rejeté ne produit aucune anomalie ;
- le client et le technicien ne peuvent pas confirmer de constat (403) ;
- inspection terminée, soumise, validée, publiée ; une seconde publication est refusée (409) ;
- le client est notifié et télécharge le PDF ;
- correction : retrait de la publication, demande de corrections, attribution humaine de l'anomalie au logement, version 2 publiée ;
- intervention assignée au technicien, passée « en cours » puis « terminée » ; l'administrateur est notifié.

Tout persiste après le redémarrage de l'API **et** de PostgreSQL : anomalie, rapport v2, intervention, 112 tâches, aucun doublon d'anomalie par constat.

Correction faite pendant cette validation : l'inspection créée pour un constat de référence s'intitulait « Analyse IA post-vol », avec des observations citant « un modèle de vision (Groq) ». Elle s'intitule désormais « Inspection drone (référence de simulation) ». Ses observations indiquent qu'il ne s'agit pas d'une détection IA en temps réel. Test ajouté. Les inspections déjà créées gardent leur titre : aucune donnée existante n'a été réécrite.

Limite connue : le texte d'origine de l'anomalie garde « Logement : attribution à confirmer » après l'attribution humaine. Le PDF affiche pourtant le logement retenu juste au-dessus.

### Cas couverts par les tests automatiques (backend 130/130 + 1 ignoré justifié)

- **Correspondances** : fissure, fuite, gonflement, décollement et sans défaut, sur les données réelles de B12 ; défauts multiples (fixtures + B12) ; point inconnu ; fichier renommé.
- **Refus de correspondance** : cadrage incompatible, position, orientation, environnement changé, métadonnées manquantes.
- **Disponibilité de la référence** : référence absente (erreur réessayable), référence illisible (ne bloque pas le démarrage).
- **Import et reprise** : import répété (idempotent), redémarrage du backend en cours d'analyse avec reprise sans doublon (`test_interrupted_analysis_resumes_after_restart_without_duplicates`, nouveau).
- **Corrosion** : uniquement dans les fixtures de test, clairement identifiées. Aucune corrosion n'existe dans la référence réelle (0/1 628).
