# Refonte fonctionnelle et visuelle d'AppDrone — 8 déc. 2026

**Statut : LIVRÉ en local (production 8080/8000), recetté sur la pile isolée 8081/8001.** Aucune simulation lancée, aucune photo, vidéo, aucun modèle ni aucune classification du référentiel modifiés ou supprimés. Aucun commit ni push.

Rapports associés :
- validation par rôle : `FINAL_ADMIN_VALIDATION.md`, `FINAL_CLIENT_VALIDATION.md`, `FINAL_TECHNICIAN_VALIDATION.md` ;
- flux métier : `FINAL_INTERVENTION_WORKFLOW_REPORT.md`, `FINAL_PDF_VALIDATION.md` ;
- interface : `FINAL_UI_UX_REPORT.md` ;
- qualité et suivi : `FINAL_SONARQUBE_AUDIT.md`, `FINAL_VALIDATION_MATRIX.md`, `../REMAINING_ISSUES.md`.

## 1. Sauvegardes et méthode

Toutes les sauvegardes sont dans `backups/20261208_web_redesign/`, avec leurs empreintes dans `SHA256SUMS`.

| Sauvegarde | Contenu |
|---|---|
| `residia.dump` | Base de production avant tout travail. Format `pg_dump -Fc`, 37 tables de données vérifiées par `pg_restore -l` |
| `residia-e2e.dump` | Base de la pile isolée |
| `residia_predeploy.dump` | Base de production juste avant le déploiement : `ff0107`, 256 inspections, 6 528 pièces jointes |
| `appdrone_src_before.tgz` | Sources d'AppDrone avant la refonte |
| Images Docker `residia-{api,web}:before_redesign_20261208` | Retour arrière immédiat possible |

La méthode a suivi trois étapes :

1. **Test de la migration sur une base isolée.** Une copie de la production a été restaurée dans un conteneur `migtest-db` (script `evidence/web_redesign_20261208/scripts/migtest.sh`). La séquence `upgrade` → `downgrade ff0107` → `upgrade` a abouti, et les compteurs sont restés identiques (256 inspections, 6 528 pièces jointes).
2. **Recette sur la pile isolée 8081/8001**, avec les tests et le scénario complet.
3. **Déploiement en production 8080/8000.**

## 2. Modèle de données (migration `gg0108`, réversible)

Ajouts :
- **Table `inspections`** : `mission_key` (unique) et `merged_into_id`. Ils regroupent les inspections techniques (une par sortie et par bâtiment) sous une inspection métier, une par mission.
- **Tables `inspection_photos` et `photo_classification_events`** : nom métier, proposition et classification finale distinctes, validation, auteur, date et historique.
  - Le fichier physique, le chemin, le SHA-256 et les clés JSON sont conservés tels quels.
- **Tables `intervention_technicians` et `intervention_photos`** : plusieurs techniciens par intervention, et les anomalies traitées.
- **Tables `appointment_slots` et `appointment_responses`** : créneaux successifs et réponse de chaque client par créneau.
- **Colonnes nouvelles** :
  - `interventions.inspection_id` et `lock_version` (verrou optimiste) ;
  - nouveaux statuts `pending_confirmation` et `postpone_requested` ;
  - `status_changes.reason` ;
  - `notifications.category` et `link`.

Aucune donnée existante n'est supprimée. Le `downgrade` restaure exactement le schéma `ff0107`.

## 3. Ce qui a changé, section par section

| § | Exigence | Réalisation |
|---|---|---|
| 2 | Nommage métier | `BA_A01_I001.jpg` quand l'appartement est certain ; `BA_F01_E02_I001.jpg` (façade et étage) sinon. Unique par inspection, appliqué aux imports futurs (`simulator.import_run` → `sync_all`). Une correction d'association par l'administrateur renomme la photo |
| 3 | Filtres dynamiques | Bâtiment, appartement, façade, étage, inspection, statut, type de défaut. Chaque liste ne propose que les valeurs présentes compte tenu des autres filtres. Bouton « Réinitialiser » et état vide. Filtres dans l'URL |
| 4 | Une inspection par mission | 141 inspections métier en production. Les sorties d'une même mission sont fusionnées, les missions distinctes restent séparées. Titres générés (« Inspection par drone — Bâtiments A & H », « — Résidence Saada »). Couverture affichée si incomplète. Tri du plus récent au plus ancien |
| 5 | Bouton « Planifier une inspection » | Retiré de la page Inspections terrain |
| 6 | Photos et vidéos | Toutes les photos de l'inspection. Une vidéo par sortie (lecture, pause, déplacement, plein écran, téléchargement) |
| 7 | Notion de « Zone » | Retirée de l'interface (menu, formulaires, fiches) et du PDF. Données en base et zones de sécurité du simulateur conservées |
| 8 | Validation | Trois galeries avec compteurs ; visionneuse (proposition et décision finale séparées, multi-type, association, historique) ; barre de progression ; validation groupée qui ne confirme jamais une anomalie automatiquement. Anciennes sections supprimées |
| 9 | PDF | Rapport automatique : provisoire, aperçu, puis publication bloquée tant que tout n'est pas validé. Versions successives conservées. Copie client restreinte à ses logements |
| 10 | Analyse IA et Anomalies | Pages retirées. `/app/analyse-ia` et `/app/anomalies` redirigent vers `/app/inspections`. Référence JSON, ReferenceDefectProvider, modèles YOLO et code Groq conservés et désactivés |
| 11 | Appartements d'un client | Cartes et fenêtre « Modifier les appartements associés » : recherche, filtre par bâtiment, sélection multiple, sans doublon |
| 12 | Interventions | Créées depuis une inspection. Flux complet, avec historique : techniciens multiples, rendez-vous, report, reprogrammation, statuts, retard calculé |
| 13 | Espace client | Menu limité à Mes biens, Inspections, Interventions, Notifications, Mon profil |
| 14 | Espace technicien | Menu limité à Tableau de bord, Mes interventions, Notifications, Mon profil. Indicateurs et diagramme circulaire en catégories exclusives |
| 15 | Design | Échelle d'espacement 4/8/12/16/24/32, cartes, modales, squelettes de chargement, états vides et d'erreur, animations légères. Responsive vérifié à 5 résolutions (`FINAL_UI_UX_REPORT.md`) |
| 16 | Permissions | Contrôlées par le backend. 44 vérifications (API et URL directes) |
| 17 | Migrations | `gg0108` testée en montée, descente et remontée sur une copie restaurée |

## 4. Données de production après le déploiement

| Élément | Valeur |
|---|---|
| Révision Alembic | `gg0108` |
| Inspections métier (missions) | 141 |
| Photos rattachées | 6 342 |
| Pièces jointes | 6 528 (inchangé : aucune photo copiée ni supprimée) |
| Mission de référence `cf0c7449` (« Inspection par drone — Résidence Saada ») | 1 630 photos, couverture 1 628 / 1 628 points |
| Propositions du référentiel pour `cf0c7449` | **271 avec défaut et 1 357 sans défaut, soit exactement le référentiel.** Les 2 photos absentes du référentiel restent « À examiner » |
| Photos validées | 0. Toutes les nouvelles photos commencent « Non validée » ; aucune décision humaine antérieure n'existait en production (0 constat revu) |

## 5. Tests exécutés

| Suite | Résultat |
|---|---|
| Pytest backend (SQLite) | **143 réussis, 1 ignoré** ; dont 13 nouveaux dans `tests/test_inspection_hub.py` |
| Vitest | **50 réussis** (33 existants et 17 nouveaux dans `src/__tests__/hub.test.tsx`) |
| TypeScript (`tsc -b`) | 0 erreur |
| ESLint | 0 erreur. 110 avertissements, des `any` hérités pour la plupart |
| Build Vite | OK |
| Playwright (specs sans simulation) | **21 réussis**, 6 ignorés avec motif écrit (fonctions retirées par la mission). Nouveau fichier `e2e/hub-workflow.spec.ts` (4 tests) |
| Scénario complet obligatoire (pile isolée, interface) | **31 / 31** sur l'inspection 367, puis **31 / 31** rejoué sur l'inspection 373 avec la version finale |
| Annulation et permissions | **44 / 44** |
| Persistance après redémarrage | État identique avant et après le redémarrage de `db`, `api` et `web` (`persist_before.txt` = `persist_after.txt`) |
| Responsive (1920, 1440, 1024, 768, 390) | Aucun débordement horizontal, aucune erreur JS ou HTTP |

Preuves : `evidence/web_redesign_20261208/` (scripts, résultats JSON, captures, PDF).

## 6. Limites connues

Elles sont détaillées dans `../REMAINING_ISSUES.md`. Les principales :

- **Association des photos aux appartements.** En production, seules 3 photos ont un appartement certain. Une photo de façade n'est jamais attribuée arbitrairement.
  - Un client ne voit une photo que si elle est validée **et** associée avec certitude, ou corrigée par l'administrateur, à son logement.
  - En pratique, l'administrateur doit corriger l'association des photos qui concernent un client.
- **Mission `3348e5b1` (1 633 photos).** Ses dossiers de sortie ont été supprimés avant cette session : aucune proposition n'est possible, toutes les photos sont « À examiner ».
- **SonarQube.** AppDrone : Quality Gate **PASSED** (0 nouvelle violation, couverture du nouveau code 82,6 %, bugs 31 → 30). La porte du simulateur échoue uniquement sur la couverture du code nouveau, qui provient du commit utilisateur `999a814` ; ses tests n'ont pas été lancés ici, car certains démarrent des processus de simulation.

## 7. Captures finales de la production (8080, lecture seule)

Dans `evidence/web_redesign_20261208/prod_final/` :
- administrateur : inspections terrain, détail `cf0c7449`, interventions, clients ;
- cliente : Mes biens, inspections, interventions, et version mobile 390 px ;
- technicien : tableau de bord avec le diagramme, interventions, et version mobile 390 px.

Deux défauts vus sur ces captures ont été corrigés et redéployés :
- le fil d'Ariane du client affichait « Tableau de bord » au lieu de « Mes biens » ;
- les pourcentages de la légende du diagramme passaient à la ligne.

Contrôles de permissions en lecture sur l'API de production :
- un client reçoit 404 sur une inspection non publiée et 403 sur l'aperçu PDF et les statistiques technicien ;
- un technicien reçoit 404 sur le détail d'une inspection ;
- un appel anonyme reçoit 401.

Aucune donnée n'a été créée en production : 0 événement de classification, 6 interventions, 2 rapports, comme avant.
