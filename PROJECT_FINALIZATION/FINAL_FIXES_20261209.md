# Corrections finales Résidia — 09/12/2026

Preuves : `evidence/final_fixes_20261209/` (e2e 8081) et `evidence/final_fixes_20261209/prod/` (production 8080, lecture seule).
Sauvegardes : `backups/20261209_final_fixes/` (dump prod avant déploiement + dump e2e, SHA256SUMS) ; images `residia-{api,web}:before_final_fixes_20261209`.

## Corrections
1. **Saada — Bâtiments et appartements** : `.panel` n'avait aucun padding → `.saada-inventory-panel` 24 px (16 px < 760 px), espacements titre/description/grille, gap 16/12 px, carte ouverte séparée, coins arrondis (`hub.css`).
2. **/app/inspections** : section « Inspections réalisées » supprimée ; remplacée par « Historique des missions du drone » (5 dernières + bouton « Afficher tout l'historique ») et lien vers Inspections terrain. Aucune donnée supprimée.
3. **Validation groupée** (`InspectionDetail.tsx`, `POST /hub/inspections/{id}/photos/bulk`) : cases à cocher, Tout sélectionner/Désélectionner, compteur, Confirmer la sélection, Confirmer toutes (anomalies : types proposés conservés `keep_types` ; normales : décision explicite « sans anomalie ») ; « À examiner » exige une classification explicite (422 sinon) ; dialogue de confirmation avec le nombre réel de changements ; sélection obsolète → 409 ; idempotent ; remise à « Non validée » ; historique, auteur et date conservés. `image_defects.json` intact.
4. **Validation de l'inspection** : résumé (total, validées, non validées, anomalies, normales, à examiner, %, barre) ; bouton désactivé tant qu'une photo reste ; `POST /validate` enregistre auteur/date, génère le PDF, crée le rapport (`status=generated`), idempotent (double clic/rechargement), échec PDF → 500 explicite, validations conservées, réessai.
5. **PDF** : en-tête compact, identification, tuiles de synthèse, répartition par type, localisations, grille 2 (≤ 4 anomalies) ou 3 colonnes, images ajustées sans recadrage, légendes courtes (BA_A01_I001 · bâtiment · emplacement · type), uniquement anomalies confirmées, mention si aucune anomalie. 25 anomalies → 3 pages ; petit rapport → 1 page.
6. **/app/reports** (admin) : liste auto, onglets Tous/À publier/Publiés/À actualiser, version, statut, actions Consulter, Télécharger, Voir l'inspection, Publier, Régénérer ; modification après validation → « À actualiser » ; nouvelle validation → nouvelle version ; historique conservé ; client ne voit que les rapports publiés (404 sinon), technicien/client 403 sur la liste.
7. Migration `hh0109` (reports.status, generated_at, published_by_id) — rapports existants marqués `published`.
8. Mobile : débordement horizontal corrigé (grille `.hx-section`, titres de galerie, boutons groupés) — 0 px sur 10 pages à 390 px.

## Tests
- Backend SQLite : 148 passed, 1 skipped ; PostgreSQL 17 : **149 passed** (dont 5 nouveaux tests de validation/rapports).
- Vitest : 55/55 ; TypeScript OK ; ESLint 0 erreur (avertissements préexistants) ; build OK.
- Playwright (8081/8001, données existantes, sans simulation) : 41 passed, 6 skipped (motif écrit), 1 échec environnemental : `executor-offline` suppose l'exécuteur WSL hors ligne alors qu'il est en ligne. Specs obsolètes depuis la refonte corrigées : accounts-apartments, ui-states, ux-tour, gallery.
- Persistance après redémarrage db/api/web : identique (`persist_before/after.json`).

## SonarQube
Run final `final_fixes_20261209_c` — voir `evidence/sonar/`. Les 2 bugs S2871 introduits (`.sort()` sans comparateur) ont été corrigés ; porte AppDrone OK (new_violations 0, new_coverage 83,4 %). Simulateur : ERROR préexistante sur new_coverage 0 % (non modifié).

## Production (8080)
Déployée : alembic `hh0109`. Vérification lecture seule : 6528 pièces jointes, 50 événements de classification, 2 rapports publiés — inchangés. Aucune classification réelle modifiée.

## Non fait / restant
- Aucun commit ni push (non autorisé).
- `executor-offline.spec.ts` à exécuter avec l'exécuteur arrêté.

## Complément — filtres d'Inspections terrain
- Filtres Façade, Étage et Inspection retirés de `/app/inspections-terrain`. Restent Bâtiment, Appartement, Statut et Type de défaut, ainsi que la recherche, le compteur et « Réinitialiser les filtres ».
- Disposition : 4 colonnes égales sur toute la largeur, 2 colonnes à 1000 px ou moins, 1 colonne à 520 px ou moins.
- Logique retirée dans `InspectionExplorer.tsx` : définitions Façade/Étage, variante `results` inutilisée. La page client garde ses filtres d'origine (Bâtiment, Appartement, Inspection, Type de défaut). Backend inchangé.
- Tests :
  - Vitest 55/55 ;
  - nouveau `e2e/terrain-filters.spec.ts` réussi (options identiques aux facettes de l'API, filtrage, compteur, réinitialisation, 1440/900/390 px) ;
  - régression hub-workflow, role-inspections-probe, ui-states, application : 15 réussis, 2 ignorés.
- Production : déployée et vérifiée en lecture seule. Preuves : `evidence/terrain_filters_20261209/`.

## Complément — pagination
- `/app/inspections-terrain` : 12 cartes par page ; `/app/reports` : 10 par page. Réutilise le composant `Pagination` existant. Retour à la page 1 quand un filtre, la recherche ou l'onglet change. La pagination n'apparaît que si la liste dépasse une page. La liste des inspections client n'est pas paginée (inchangée).
- Correction annexe : libellé « Généré, non publié » sur les cartes d'inspection (affichait `generated`).
- Tests :
  - Vitest 57/57 (2 tests de pagination ajoutés) ;
  - Playwright `e2e/pagination.spec.ts` et les specs voisines : 16 réussis.
- Production : 149 inspections, 13 pages. Preuves : `evidence/pagination_20261209/`.

## Complément — « Choisir une inspection » (création d'intervention)
- Cause : le bouton était un simple lien vers `/app/inspections-terrain`, sans retour de sélection.
- Correction :
  - fenêtre modale `InspectionPicker` (recherche, filtres Bâtiment/Appartement dynamiques, choix unique, confirmation) ;
  - l'assistant existant s'ouvre ensuite, prérempli : titre, bâtiments, appartements, anomalies confirmées et types, clients ; anomalies non traitées présélectionnées si elles sont dans un seul bâtiment.
- Backend :
  - `GET /hub/intervention-candidates` (admin) : inspections validées ou publiées avec anomalies confirmées et nombre restant à traiter ;
  - `intervention-options` renvoie le périmètre et l'état validé ;
  - `POST /hub/interventions` refuse une inspection non validée (409) et une anomalie déjà liée à une intervention non annulée (409 ; protège aussi du double clic).
- Détail d'inspection : « Créer une intervention » actif seulement si l'inspection est validée et a au moins une anomalie confirmée.
- Tests :
  - backend 149 réussis, 1 ignoré (nouveau `test_intervention_creation.py`) ;
  - Vitest 58/58 ;
  - Playwright `e2e/intervention-picker.spec.ts` 2/2, exécuté plusieurs fois : clic, filtres, sélection, préremplissage, techniciens, créneau, double clic, associations, 409 doublon, notifications technicien et client vues dans leur interface, permissions. L'intervention de test est annulée en fin de test (rien n'est supprimé).
- Production : sauvegarde `residia_before_intervention_picker.dump`, images `*:before_intervention_picker` ; vérification en lecture seule, aucune écriture.

## Complément — résumé du plan et détail client (frontend uniquement)
- `/app/inspections` : le résumé du plan est réorganisé (`InspectionsPage.tsx`, `hub.css`) :
  - titre « Résumé du plan d'inspection » ;
  - 3 cartes égales (points photo, segments de transit, bâtiments), puis les messages ;
  - surfaces par appartement en cartes (2 colonnes sur grand écran) : façades, points, barres de couverture largeur/hauteur avec %, étiquettes ;
  - « Lancer l'inspection » en bas à droite.
  - Logique de planification inchangée ; classes et textes utilisés par les tests conservés.
- `/app/clients/{id}` (`Spaces.tsx`, `DetailPage.tsx`, `hub.css`) :
  - grille des appartements selon leur nombre (1, 2, 2 × 2, 3 colonnes), cartes de même hauteur, padding 24 px, écart 20 px ;
  - libellés alignés ; les libellés passent au-dessus des valeurs dans les cartes étroites ;
  - « Informations générales » sur toute la largeur, 24 px au-dessus, grille 4/2/1 colonnes ;
  - statut et bouton de réinitialisation alignés.
- Vérification Playwright à 1920, 1440, 1024, 768 et 390 px, aucun débordement : `evidence/ui_plan_client_20261209/{avant,apres,avant_prod,apres_prod}`.
- Tests : Vitest 58/58, TypeScript OK, ESLint 0 erreur, build OK ; Playwright accounts-apartments, application, ui-states, hub-workflow : 15 réussis, 2 ignorés.
- Production : web redéployé (image précédente `residia-web:before_ui_plan_client`).
