# FINAL_GROQ_INTEGRATION_REPORT — analyse IA par Groq dans AppDrone

Date : 4 déc. 2026. Dépôt : `AppDrone` (backend FastAPI, frontend React).

## 1. Fournisseur et limites vérifiées

- Point d'accès compatible OpenAI : `https://api.groq.com/openai/v1/chat/completions` (constante ; aucune entrée utilisateur dans l'URL).
- Seul modèle vision accessible au compte : **`qwen/qwen3.8-27b`** (Preview, texte + image). La sortie structurée stricte (`json_schema`, `strict: true`) avec image a été vérifiée (HTTP 200).
- Limites lues dans les en-têtes : **1 000 requêtes/jour**, **8 000 jetons d'entrée/minute** (ITPM). Une photo consomme environ 1 450 à 2 200 jetons, soit au plus 2 à 3 requêtes par minute.
- Offre gratuite uniquement : aucune option payante n'est activée et le logiciel ne contourne aucun quota.
- Données : non conservées par défaut chez Groq, journaux possibles jusqu'à 30 jours, hébergement GCP (États-Unis). La rétention zéro (ZDR) est activable dans la console : **décision de l'utilisateur**.

## 2. Sécurité de la clé

| Exigence | Mise en œuvre |
|---|---|
| Source unique | `GROQ_API_KEY` → `settings.groq_api_key` (`SecretStr`) |
| Jamais dans le code ni dans Git | `.env.example` contient une valeur vide ; aucun fichier versionné ne contient la clé |
| Jamais côté navigateur | appel uniquement depuis le backend ; `/api/ai/status` indique seulement `key_configured` |
| Jamais dans les journaux | `repr()` du client masqué ; les messages d'erreur ne gardent que le code HTTP et 200 caractères, après masquage `gsk_***` et `org_***` (test `test_provider_messages_are_redacted`) |
| Passage à Docker Desktop | `compose_with_groq.sh` : fichier d'environnement temporaire en mode 600 dans `$XDG_RUNTIME_DIR`, supprimé à la sortie |

Données envoyées : uniquement les pixels JPEG ré-encodés, sans métadonnées EXIF, et le texte générique du prompt. Aucun nom de client, adresse, appartement, identifiant de mission ni nom de fichier.

## 3. Architecture (`backend/app/ai/`)

| Module | Rôle |
|---|---|
| `provider.py` | interface `VisionProvider` et erreurs typées (RateLimited, AuthenticationFailed, ProviderUnavailable, InvalidResponse, RequestRejected) |
| `groq.py` | client HTTP : température 0, schéma strict, conversion des codes 429/401/403/5xx/délai, lecture des en-têtes de quota |
| `schemas.py` | validation Pydantic stricte ; incohérences refusées (par ex. `defects_found` sans défaut) ; boîtes normalisées, à l'intérieur de l'image |
| `prompt.py` | prompt versionné (`PROMPT_VERSION`, inclus dans la clé de cache et dans chaque résultat) |
| `imaging.py` | contrôle local de qualité (photo inutilisable : pas d'appel), ré-encodage, tuiles 2×2 avec 20 % de recouvrement, reprojection, fusion |
| `quota.py` | limiteur RPM/TPM, blocage après 429 jusqu'au délai annoncé, attente exponentielle bornée |
| `service.py` | file persistante (PostgreSQL), reprise au redémarrage, cache, plafond journalier, promotion en anomalie |
| `router.py` | API `/api/ai/*`, réservée aux administrateurs, journal d'audit |

Modes : **standard** (image entière, 1 requête), **détaillé** (4 tuiles 2×2 avec 20 % de recouvrement, reprojetées puis fusionnées : 4 requêtes), **adaptatif** (image entière, puis au plus 2 tuiles sur les zones signalées par le modèle).

Clé de cache : SHA-256 de l'image + fournisseur + modèle + version du prompt + mode + version du prétraitement.

États des tâches : pending, queued, processing, completed, failed, cancelled, rate_limited, needs_review.

## 4. Garanties métier

- Une erreur d'API n'est **jamais** convertie en « aucun défaut » : la tâche passe en `failed` ou `rate_limited`, avec un code d'erreur.
- Coordonnées : uniquement des boîtes 2D normalisées fournies par le modèle, ou `null`. Aucune position 3D ni dimension physique (`localization: 2d_only`).
- Pas de publication automatique : un résultat est un **candidat**. Seul un administrateur qui le confirme crée une anomalie (`source = ai_groq`, unicité garantie par l'index `uq_ai_finding_anomaly`) dans une inspection en brouillon. L'appartement reste « Attribution à confirmer ».
- Les anomalies YOLO historiques sont conservées ; le PDF distingue la provenance `ai_groq`.
- Analyse en masse : au-delà de `AI_MASS_ANALYSIS_THRESHOLD` (20) photos, l'API répond 409 avec une estimation des requêtes, et l'interface demande une confirmation explicite. Rien n'est lancé automatiquement sur les 1 628 photos.
- Déduplication des tâches actives et clé d'idempotence pour les relances.

## 5. Interface « Analyse intelligente » (admin)

KPI, état des quotas, sélection par photo, façade, bâtiment, mission, photos non analysées ou en échec ; choix du mode ; suivi des travaux (progression, annulation, relance, erreurs). Visionneuse : zoom, annotations colorées par classe (affichage activable), confirmation, rejet, changement de classe, correction de la boîte au tracé, ajout manuel, réanalyse, proposition de revisite après confirmation.

## 6. Base de données

Migration additive `ee0106` : tables `ai_analysis_jobs`, `ai_analysis_tasks`, `ai_analysis_results`, `ai_findings`, `ai_provider_usage`, plus un index unique partiel sur `anomalies`. Aucune table existante n'est modifiée destructivement. Appliquée sur la pile isolée ; **pas encore en production**.

## 7. Tests

| Suite | Résultat |
|---|---|
| Backend complet | 118 réussis, 1 ignoré ; couverture 87 % |
| `app/ai` | 33 tests ; couverture 92 % (groq 96, imaging 96, photos 91, quota 99, router 90, schemas 100, service 86) |
| Frontend | tsc OK ; Vitest 22/22 (dont annotations et ApiError) |
| Réel (pile isolée 8001) | travail de 3 photos terminé : 3 requêtes, 4 245 jetons, aucun 429 |

## 8. Qualité des résultats

Voir FINAL_AI_BENCHMARK_REPORT.md. La mise au point du prompt est **en cours sur le jeu dev**.

## 9. Statut

| Élément | Statut |
|---|---|
| Intégration backend, sécurité de la clé, file, quotas, cache | VALIDÉ (tests + pile isolée) |
| Interface admin | VALIDÉ (tests unitaires) ; audit Playwright en 3 rôles à faire |
| Déploiement production 8080/8000 | NON VALIDÉ (à faire après le banc d'essai) |
| Qualité de détection | NON VALIDÉ (banc d'essai en cours) |
