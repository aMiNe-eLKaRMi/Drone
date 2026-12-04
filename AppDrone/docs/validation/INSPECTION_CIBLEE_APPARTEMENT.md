# Inspection ciblée d'un appartement — 29 novembre 2026

Objectif : quand un administrateur sélectionne un appartement, inspecter seulement les surfaces extérieures
de ce logement, sans tout l'étage. Les points et les photos doivent être reliés au bon logement de façon
vérifiable. Une anomalie n'est attribuée à un logement, et donc à son client, que si sa position le permet.

Preuves : `docs/validation/appartement_cible_20261129/`.

## 1. Résultat

| Exigence | Statut | Preuve |
|---|---|---|
| Un appartement ne sélectionne plus tout l'étage | **CORRIGÉ ET RETESTÉ** | C5 : 28 → 4 points ; C6 : 28 → 4 points |
| Deux logements du même étage : plans disjoints, chacun sur ses propres surfaces | **VALIDÉ** (navigateur + plan exécuteur) | `plans_navigateur.json`, `plan-C5.png`, `plan-C6.png` |
| Sélection multiple sans doublon | **VALIDÉ** | C5+C6 = 8 points = union exacte de C5 et C6 |
| Logement sur plusieurs façades | **VALIDÉ** | logements d'angle : 2 façades chacun (C5 : FAC1 + FAC4 ; C6 : FAC1 + FAC2) |
| Parties communes et limites entre logements distinguées | **VALIDÉ** | entrée (5 bâtiments), acrotère (16), murs mitoyens, nez de dalle : jamais attribués |
| Attribution incertaine déclarée | **VALIDÉ** | rez-de-chaussée (C1, C2) : vue partagée avec le logement du dessus, « à confirmer » |
| Sélection bâtiment inchangée | **VALIDÉ** | B03 : 84 points, empreinte identique à l'état initial (`09dede42fc76e823`) |
| Sélection résidence inchangée | **VALIDÉ** | 1 628 vues, toutes égales aux 1 628 clés terminées de la campagne `c880868e` |
| Vol ciblé SPEED=1, retour au H | **VALIDÉ** | 2 vols, 7/7 points chacun, H à 0,085 m puis 0,005 m (§ 5) |
| Photos rattachées au bon logement dans AppDrone | **CORRIGÉ ET RETESTÉ** | défaut trouvé en vol (§ 5.1), corrigé, vol rejoué (§ 5.2) |
| Anomalie attribuée seulement si localisée | **VALIDÉ** (tests) / **NON DÉMONTRABLE** en vol | les positions YOLO actuelles ne sont pas sur le mur (§ 6) |
| Photos, données et checkpoint de la campagne terminée préservés | **VALIDÉ pour mes actions**, voir § 7 | |

## 2. Défaut initial (preuve)

`exterior_coverage.floor_grid` donnait à chaque vue de l'étage la liste de tous ses logements (`apartment_candidates`).
`city_coverage` gardait toute vue dont la liste contenait l'appartement choisi. Résultat : choisir C5 planifiait
les 28 vues des 4 façades de l'étage E01, et C6 les mêmes 28 vues (`base_C5.json`, `base_C6.json`).
L'interface l'annonçait d'ailleurs : « toutes les vues de façade de l'étage ».

## 3. Règle d'attribution (vérifiable, rien d'inventé)

Données réellement disponibles : un repère vérifié par logement (`position_odom_m`, 224/224 vérifiés) et les murs
du GLB (`Facade_*`). Le modèle ne contient ni fenêtres ni cloisons. Module : `scripts/navigation/apartment_surfaces.py`.

1. **Disposition vérifiée par étage.** Chaque repère doit être le centroïde (± 0,25 m) de la zone du plan
   d'étage qui lui est la plus proche. Résultat : 56 étages sur 56 vérifiés, écart max. 0,036 m (repères au centre
   d'un découpage 2 × 2). Un étage non conforme n'a **aucune** cellule de logement : rien n'y est attribué
   (test `test_unverified_layout_attributes_nothing`).
2. **Cellule de façade d'un logement** = partie du mur, sur la hauteur de son étage, dont il est le logement le plus proche.
3. **Exclus des logements :**
   - bande de 2 × 0,25 m sur chaque limite entre deux logements (mur mitoyen) ;
   - bande de 2 × 0,15 m sur chaque nez de dalle ;
   - acrotère et toiture (au-dessus du mur, jusqu'à 1,3 m) ;
   - élément rapporté au rez-de-chaussée (2,16 × 2,44 m, au centre d'une façade : l'entrée probable),
     détecté dans 5 bâtiments.
4. **Chaque zone porte son plan et ses bornes** dans le plan de vol (`apartment_surfaces`). Toute attribution
   peut donc être recalculée et contrôlée.

**Planification** (`city_coverage.apartment_views`) : seulement des vues normales. Elles pavent chaque cellule
choisie, avec une marge de 0,3 m (tolérance de prise de vue). La distance de sécurité la plus courte est préférée,
pour montrer le moins possible des voisins. Le mode bâtiment/résidence n'utilise pas ce chemin de code.

## 4. Tests

| Suite | Résultat |
|---|---|
| Simulateur `tests/navigation/test_apartment_surfaces.py` (9 tests, nouveau) | 9/9 |
| Simulateur : non-régression exterior/city coverage/résidence/runtime/renderer/preflight | 32 + 7/7 |
| Exécuteur (unittest safe_resume, process_alive) | 15/15 |
| Backend AppDrone (dont nouveau `test_unit_mission_links_photos_and_defects_only_with_geometric_proof`) | 64/64 |
| Le nouveau test backend échoue sur le code d'avant (HEAD `test_v1`) | oui : `assert [] == ['…B01-E00-A01']` |
| Navigateur `e2e/saada-apartment-scope.spec.ts` (pile isolée 8081) | 3/3 |
| Navigateur `e2e/saada-ui-flows.spec.ts` « planification par appartements » (assertion mise à jour) | 1/1 |

Plans obtenus depuis le navigateur, puis vérifiés sur le `plan.json` de l'exécuteur :

| Sélection | Points | Façades | Rattachement prévu |
|---|---:|---|---|
| C5 (E01-A01) | 4 | FAC1, FAC4 | 2 exclusives, 2 principales (97,3 % C5, reste = nez de dalle) |
| C6 (E01-A02) | 4 | FAC1, FAC2 | 2 exclusives, 2 principales |
| C5 + C6 | 8 | FAC1, FAC2, FAC4 | union exacte, 0 doublon de clé ou de pose |
| C1 (E00-A01) | 3 | FAC1, FAC4 | 3 « à confirmer » (≈ 49 % C1, 42 % C5) |
| Bâtiment C | 84 | 4 × 3 étages | inchangé |
| Résidence | 1 628 | 64 | inchangé, mêmes clés que la campagne terminée |

## 5. Vols ciblés à SPEED=1 (C2 + C6, Bâtiment C)

Lancés depuis l'interface AppDrone (8080), sur des missions de test séparées (`UAS_SIM_SPEED='1'`, fixé par l'exécuteur).
Manifeste : `SAADA-PREVIEW-42-B03-E00-A02`, `SAADA-PREVIEW-42-B03-E01-A02`. Plan : C2 = 3 points (FAC1 + FAC2),
C6 = 4 points (FAC1 + FAC2). Un point de C2 inclut 3 % de l'entrée.

### 5.1 Premier vol : `ea041bdd-6612-4a91-be04-c93ce2f58b7c` (run `full_inspection_20261129_142835_13854`)

- Vol : 7/7 points photographiés, `all_inspection_waypoints_and_revisits_completed`, `landed_on_H` à 0,085 m,
  désarmé, un seul run. Import : inspection 285.
- **Défaut trouvé :** les 7 photos importées étaient « à confirmer » avec des parts vides.
- **Cause :** au lancement, `preflight_city_coverage.app_mission_plan` translate les points dans le repère aligné
  du vol, ici décalé de (−53,90 ; +43,75 ; +0,25). La table des surfaces n'était pas translatée. Aucune pose réelle
  ne tombait donc sur un mur.
- **Effet :** échec prudent, aucune attribution erronée.
- **Correction :** `translate_apartment_surfaces` (zones, façades, empreintes prévues, cibles).
- **Non-régression :** `test_surface_table_follows_the_run_frame_translation`.
- **Contrôle hors ligne sur les 7 poses réelles de ce vol, avec la correction :**
  - C6 : 1 exclusive, 3 principales (98,8 / 89,3 / 92,0 %) ;
  - C2 : 3 partagées. Environ 41–47 % C2 et 34–44 % C6, plus une bande mitoyenne ; un point voit 5,4 % de l'entrée.
- **Constat :** une vue prévue exclusive est devenue principale (98,8 %) à cause de l'écart réel de pose.
  C'est pourquoi le rattachement définitif se calcule sur la pose réelle.

### 5.2 Second vol après correction : `b007607e-a64a-47cd-860e-b963adfeb8da` (run `full_inspection_20261129_144032_17005`)

- Vol : 7/7 points, `all_inspection_waypoints_and_revisits_completed`, `landed_on_H` à **0,005 m**,
  désarmement confirmé, un seul run, état `finished`. Inspection AppDrone 286.
- Rattachement des photos recalculé à l'import sur la pose réelle :

| Photo | Cible | Résultat AppDrone | Parts mesurées |
|---|---|---|---|
| initial_0000 | C2 | à confirmer | C2 38 %, C6 37 %, voisins 5 %, mitoyen 16 %, hors mur 3 % |
| initial_0001 | C6 | **C6 · exclusive** | C6 100 % |
| initial_0002 | C6 | **C6 · principale** | C6 98,3 %, nez de dalle 1,7 % |
| initial_0003 | C2 | à confirmer | C2 44 %, C6 43 %, mitoyen 9 %, **entrée (commune) 4,6 %** |
| initial_0004 | C2 | à confirmer | C2 47 %, C6 41 %, mitoyen 8 % |
| initial_0005 | C6 | **C6 · principale** | C6 92,1 % |
| initial_0006 | C6 | **C6 · principale** | C6 90,2 % |

- L'inspection 286 est liée au seul logement **C6** (`inspection_apartments`). C2 n'y est pas lié : aucune de ses
  photos n'est exclusive ou principale.
- La capture C2 (`photo-b007607e.png`) montre bien deux rangées de fenêtres de part et d'autre de la dalle.
  Le refus d'attribution exclusive correspond donc à l'image.
- L'interface (`inspection-286-photos.png`) affiche « Appartement C6 · vue exclusive / vue principale · vérifié sur la
  pose de prise de vue » pour les 4 photos de C6. Les 3 de C2 affichent « Appartements candidats : … · attribution
  à confirmer ».
- Anomalies : aucune détection YOLO dans ce run, donc aucune attribution à tester en vol (voir § 6).
- **Incident de test.** Pendant ce vol, j'ai arrêté par erreur la tâche Playwright qui suivait la mission.
  Le vol n'en dépendait pas : il est piloté par l'exécuteur et s'est terminé normalement.
  Les contrôles post-vol ont été rejoués avec `e2e/saada-mission-verify.spec.ts` (1/1).

## 6. Anomalies

- **Règle (AppDrone, `saada_surfaces.locate_point`).** Une anomalie n'est rattachée à un logement, et visible pour
  son client via `anomaly.apartments`, que si sa position est sur le mur (± 0,5 m) et dans la cellule de ce logement.
  - Sur une limite → « à confirmer » ;
  - sur une partie commune → « Partie commune » ;
  - hors mur → « attribution impossible ».
- **La vue d'où le défaut a été vu ne suffit jamais.** Validé par le test backend : 4 positions synthétiques,
  dont 1 attribuée et 3 refusées.
- **En vol :** les détections YOLO récentes en base (anomalies 95–99) ont une `world_position` à environ 0,6 m de la caméra,
  à environ 4,5 m du mur. Elles ne sont donc jamais attribuées. La qualité et la localisation YOLO sont hors périmètre.
  Cela reste la principale limite pour démontrer en vol une attribution positive.

## 7. Préservation des données

- Checkpoint de la campagne `c880868e` : sha256 `a8eb8d6d80248558…` inchangé, 1 628 clés.
- DataSum : 1 628 photos, 179 Mo, inchangé.
- Aucune mission historique modifiée ou relancée.
- **Constat indépendant de ce travail.** Le 29 novembre à 13:55:18–24 (avant cette session), une suppression récursive
  exécutée sous le compte `amine` a vidé les dossiers `rosbags/full_inspection_*`. Seuls les sous-dossiers appartenant
  à root ont survécu. Ni Claude ni le code n'ont lancé d'appel à ce moment, et aucun code de nettoyage n'existe dans les
  dépôts.
  - Perdus : 95 des 97 runs référencés par le checkpoint `c880868e`.
  - Toujours disponibles : les copies DataSum et les photos importées dans AppDrone.
  - Rien n'a été restauré ni modifié.

## 8. Limites restantes

1. **Pas de fenêtres ni de cloisons dans le modèle.** Les cellules sont déduites des repères (centroïdes vérifiés),
   pas d'un plan d'architecte.
2. **Rez-de-chaussée.** Le géorepérage maintient la caméra à environ 2,95 m. Une photo ciblée montre donc environ
   autant le logement du dessus : jamais exclusive, toujours « à confirmer ».
   La bande 0–1,3 m n'est pas photographiée.
3. **Couverture d'une cellule.** Environ 88–92 % en largeur (marges de 0,3 m) et 77–100 % en hauteur. Les bandes
   près des dalles et des angles restent hors champ, pour ne pas photographier les voisins.
4. **Façades à décroché** (≈ 1 m de saillie sur les grandes façades). La caméra est plus loin du mur, donc environ
   3 % de nez de dalle reste visible : vue « principale », pas « exclusive ».
5. **Anomalies YOLO** : voir § 6.
6. **Modes bâtiment/résidence.** Les photos restent rattachées à l'étage (« à confirmer »), sans table de surfaces.
   C'est volontaire, pour ne pas modifier les plans des campagnes existantes.
7. **Code dupliqué.** Les règles d'attribution existent dans `apartment_surfaces.py` (simulateur) et
   `saada_surfaces.py` (AppDrone), avec des constantes identiques.

## 9. Fichiers modifiés

- **Simulateur :**
  - `scripts/navigation/apartment_surfaces.py` (nouveau) ;
  - `scripts/navigation/city_coverage.py` (mode appartement) ;
  - `scripts/navigation/exterior_coverage.py` (synthèse par logement) ;
  - `scripts/navigation/preflight_city_coverage.py` (translation des surfaces) ;
  - `scripts/appdrone_executor.py` (`apartment_scope`, logement non couvert calculé sur ses propres vues) ;
  - `tests/navigation/test_apartment_surfaces.py`.
- **AppDrone :**
  - `backend/app/saada_surfaces.py` (nouveau) ;
  - `backend/app/simulator.py` (rattachement photo par pose réelle, anomalie par position, plan compact) ;
  - `backend/tests/test_simulator.py` ;
  - `frontend/src/pages/InspectionsPage.tsx`, `frontend/src/components.tsx`, `frontend/src/styles.css` ;
  - `e2e/saada-apartment-scope.spec.ts` et `e2e/saada-mission-verify.spec.ts` (nouveaux), `e2e/saada-ui-flows.spec.ts` (assertion adaptée au nouveau
    comportement), `e2e/saada-chain-codes.spec.ts` (dossier de preuves paramétrable).
