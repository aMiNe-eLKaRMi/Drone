# 22 — Restauration de la galerie historique (ISS-39)

Date : 1er déc. 2026. Statut : **corrigé et déployé sur la production locale 8080**.

## 1. Situation de départ

- Les runs de la campagne `c880868e` ont été effacés le 29 nov. La galerie de la mission, construite à partir des dossiers `inspection_frames` des runs, était donc **vide**, et `gallery.spec.ts` échouait.
- Les photos validées existent toujours dans **DataSum** : 1 628 photos, une par point d'inspection, construites depuis le checkpoint. Chacune est accompagnée de :
  - son sidecar d'origine ;
  - une ligne d'`index.csv` (clé du point, run source, requête, SHA-256 de l'image et du sidecar, erreur de pose) ;
  - un `README.md` de provenance.

## 2. Règles appliquées

| Exigence | Mise en œuvre |
|---|---|
| Ne pas modifier DataSum | Montage `../DataSum:/simulator/datasum:ro` dans les deux API. Une écriture dans le conteneur est refusée : `Read-only file system`, vérifié. Les tests vérifient que les empreintes d'un DataSum de test sont identiques avant et après. |
| Ne rien déplacer, supprimer ni dupliquer | L'image complète est lue depuis DataSum. Les miniatures (320 px, environ 4,7 Ko contre 72 Ko) sont produites **en mémoire** (cache LRU de 600 entrées), jamais écrites sur disque. |
| Intégrité | Chaque image est comparée au SHA-256 d'`index.csv` avant envoi. Une photo modifiée est refusée (409), jamais affichée (test). |
| Rattachement à la mission | Une photo n'est listée pour une mission que si **son propre sidecar** porte `inspection_context.mission_id = appdrone_<mission>`. Résultat : 1 628/1 628 photos rattachées à `c880868e`. |
| Bâtiment, façade, étage | Lus dans la clé de point du checkpoint, recopiée dans `index.csv`. |
| Logement | DataSum indique `to_confirm` pour **toutes** les photos. L'interface affiche donc « À confirmer » et la liste des logements candidats présents dans le champ ; aucun logement n'est attribué. |
| Anomalies | Une anomalie importée est rattachée à une photo seulement si elle porte **le même run et la même clé de point**. Une détection du même point lors d'un **autre** run est signalée à part (« photo correspondante non conservée »). |
| Trajectoires, vidéos | Non disponibles : les runs ont été effacés. L'interface le dit ; rien n'est reconstitué. |
| Rôles | Accès réservé à l'administrateur, comme la galerie des runs : elle montre toute la résidence. Client et technicien reçoivent 403 (test). |
| Performance | Pagination par 60 côté serveur. Les miniatures ne sont demandées qu'à l'affichage (IntersectionObserver), l'image complète seulement à l'ouverture. |

## 3. Fichiers

- Backend :
  - `app/archive_gallery.py` : routes `GET /api/saada/missions/{id}/archive` et `GET …/archive/frames/{nom}?thumbnail=true` ;
  - `app/config.py` : `simulator_datasum_path` ;
  - `app/main.py`.
- Frontend :
  - `src/pages/ArchivedGallery.tsx` ;
  - branchement dans `InspectionsPage.tsx`, uniquement quand la mission n'a plus de photos de runs ;
  - styles.
- `docker-compose.yml` : montage en lecture seule.
- Tests : `backend/tests/test_archive_gallery.py` (4 tests). `frontend/e2e/gallery.spec.ts` n'a **pas** été modifié.

## 4. Vérifications

| Vérification | Résultat |
|---|---|
| Backend (SQLite, puis PostgreSQL jetable) | 4/4 tests de la galerie ; suite complète 78/78 puis 79/79 |
| API 8001 | 1 628 photos, 16 bâtiments ; image complète 72 Ko servie en 5 ms ; miniature 4,7 Ko en 28 ms ; empreinte identique au fichier DataSum |
| **`gallery.spec.ts` sur 8080** | **Réussi**, assertions inchangées : 60 cartes, puis 120 ; aucune miniature chargée tant que la galerie est hors écran (≤ 60 exigé) ; photo 100 visible ; dialogue « Détail de la capture » avec image |
| Capture | `AppDrone/docs/validation/audit_20261128/galerie-pagination.png`. L'ancienne version est conservée dans `backups/20261201_phase3_gallery/`. |

## 5. Limites

- Une seule photo par point : DataSum ne garde que la meilleure observation. Les 1 750 observations du checkpoint ne sont pas toutes disponibles.
- Le logement exact reste à confirmer, comme dans le checkpoint.
- 25 anomalies importées de cette campagne portent un run et une clé de point. Elles n'apparaissent sur une photo que si cette photo vient du même run.
