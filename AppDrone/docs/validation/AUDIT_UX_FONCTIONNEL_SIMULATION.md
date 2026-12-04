# Audit UX, fonctionnel et simulation — 28 novembre 2026

> **État :** l'audit est terminé, sauf une limite : la fuite mémoire de Gazebo n'est pas corrigée (cause confirmée ; la correction demande une décision, voir section 8). Le projet **n'est donc pas déclaré terminé**.

## 1. Résumé

| Domaine | Résultat |
|---|---|
| Nouvelle nomenclature (Bâtiment A…P, appartements A1…) | CORRIGÉ ET RETESTÉ : migration `dd0105` appliquée sur la base réelle après sauvegarde. Les identifiants et les références simulateur sont inchangés. |
| Journal d'audit gonflé (1 006 710 lignes « Run Saada importé ») | CORRIGÉ ET RETESTÉ |
| Création simultanée d'appartements (5 requêtes sur 8 rejetées en 409) | CORRIGÉ ET RETESTÉ (défaut introduit par la nomenclature, puis corrigé) |
| Double `<main>` et double marge sur les pages Anomalies, Saada et Inspections | CORRIGÉ ET RETESTÉ |
| Tableau de bord par rôle, vue 3D (lettres des bâtiments, boutons, clavier) | CORRIGÉ ET RETESTÉ (navigateur) |
| Fuite mémoire Gazebo | CAUSE CONFIRMÉE au sol (pilote GPU WSL d3d12), pas encore corrigée |
| Vol de bout en bout depuis le navigateur (C5 + C6) | VALIDÉ : 28 photos, atterrissage à 0,042 m du H, désarmé, import dans la bonne mission |
| Arrêt depuis l'interface pendant un vol (D5) | VALIDÉ : retour au H à 0,027 m, désarmé, aucune nouvelle sortie |
| Redémarrage des services sans perte de données | VALIDÉ |

## 2–3. Architecture et services

L'architecture et les versions sont inchangées par rapport à `AUDIT_GLOBAL_20261128.md`.

**Pile réelle :** `residia-web-1`, `residia-api-1` et `residia-db-1` sont en bon état (healthy) après redéploiement. La migration courante est `dd0105`.

**Pile isolée :** `residia-e2e-*` (ports 8081/8001, base séparée, Mailpit).

## 6. Tests navigateur

| Suite | Pile | Résultat |
|---|---|---|
| `ux-tour.spec.ts` (nouveau, 8 tests : 3 rôles × 6 pages, une seule zone principale, aucune référence technique affichée, codes A/A1, tablette et mobile sans défilement horizontal, tableau de bord par rôle, vue 3D) | isolée | 8/8 |
| `application` + `business-v2` | isolée | 7/7 (sélecteurs mis à jour sur les nouveaux libellés ; date de rendez-vous unique par exécution) |
| `accounts-apartments` + `forms-notifications` | isolée | 4/4 (vérifie en plus B6 → `B02-E01-A02` et E16 → `B05-E03-A04`) |
| `session-security` + `ui-states` (hors mission) | isolée | 7/7 |
| `ui-states` (télémétrie) + `gallery` | réelle, lecture seule | 8/8 |
| sondes de rôles, de plantage client, de titres et d'anomalies | isolée | réussies |

Les captures après correction se trouvent dans `audit_ux_20261128/apres/`. Les captures avant correction sont celles de l'audit précédent, dans `saada_app_audit_20261128/` et `audit_20261128/`.

## 7. Tests API

`frontend/e2e/api_nomenclature_probe.py` (pile isolée uniquement) passe **17/17** (`audit_ux_20261128/api_nomenclature_probe_final.log`).

Il couvre :
- les codes automatiques ;
- la lettre conservée quand le nom contient « Bâtiment C » ;
- les doublons ;
- les données invalides ;
- le code imposé par la requête, refusé ;
- les droits client ;
- 8 créations simultanées ;
- l'ordre des listes.

Backend : **63/63**. Les nouveaux tests sont `test_nomenclature.py` (8) et `test_dashboard_portfolio.py` (2). Une assertion d'audit unique a été ajoutée à `test_simulator.py`.

## 8. Simulation : mémoire de Gazebo (au sol, sans vol)

Mesures dans `audit_ux_20261128/gz_memory_variants.log` :

| Variante | Croissance | Images reçues |
|---|---|---|
| ogre2 + GPU D3D12 (référence) | 344 à 346 Mo/min | 40 RGB et 40 profondeur en 10 s |
| ogre2 + rendu logiciel llvmpipe | **0 Mo/min** | 39 RGB et 39 profondeur en 10 s (images bien produites) |
| ogre (v1) | Gazebo s'arrête au démarrage | — |

**Conclusion :** la fuite se situe dans la chaîne de rendu GPU de WSL (pilote Mesa d3d12), et non dans Gazebo ni dans la caméra.

**Confirmé** : le rendu logiciel produit le même nombre d'images (39 contre 40 en 10 s) sans aucune croissance de la mémoire. La fuite vient donc de la chaîne de rendu GPU de WSL (pilote Mesa d3d12), et non de Gazebo ni de la caméra. Pistes de correction, à valider en vol :
- une version plus récente de Mesa ou du pilote WSL ;
- le rendu logiciel, à condition que la cadence des images reste suffisante.

Le retour anticipé sur réserve mémoire reste une **protection, pas une correction**.

## 8 bis. Essai en vol du rendu logiciel

Le rendu logiciel a été activé pour un seul vol, via `APPDRONE_GZ_RENDERER=software` (nouvelle option de l'exécuteur ; la valeur par défaut reste `gpu`). Mission de test `510acc64-3c20-4b43-9646-e60975244445`, runs `…211833_8974`, `…211959_9296` et `…212126_9620`.

**Résultat : ÉCHEC sûr.** Le drone n'a jamais été armé : il est resté sur le H, désarmé, sans photo.

**Cause :** une sécurité volontaire du lanceur refuse de voler si la caméra est rendue en logiciel (`[GAZEBO_GPU_RENDERER] ERROR: Gazebo camera renderer is software: llvmpipe`).

Conformément à la consigne, cette sécurité **n'a pas été assouplie**. L'exécuteur est revenu en GPU (le fichier de configuration du test a été supprimé et le service redémarré).

**Décision à prendre :** soit accepter des captures rendues en logiciel (il faudra alors revoir cette sécurité et mesurer la charge CPU en vol), soit essayer une version plus récente du pilote Mesa ou WSL. D'ici là, le retour sur réserve mémoire reste la protection en place.

## 9. Identifiants et preuves

- Sauvegarde de la base avant migration : `AppDrone/data/backups/residia_before_nomenclature_20261128.dump` (32 tables).
- Correspondance anciens noms → nouveaux codes : `audit_ux_20261128/correspondance_nomenclature.csv` (240 appartements).
- Les relations sont identiques avant et après la migration : 12 achats, 56 missions, 2 234 pièces jointes.
- **Vol C5 + C6** (`audit_ux_20261128/vol_chaine_C5_C6.log`) :
  - mission `ac7faf87-9856-42c7-b4c0-c2de504fdd5c`, run `full_inspection_20261128_205216_1380` ;
  - le simulateur a reçu exactement `SAADA-PREVIEW-42-B03-E01-A01` et `-A02` (fichier `target_manifest.json`) ;
  - toutes les vues ont été réalisées (`all_inspection_waypoints_and_revisits_completed`) ;
  - atterrissage `landed_on_H` à 0,042 m, désarmement confirmé ;
  - inspection n° 281 (Bâtiment C, terminée, 29 photos), 1 candidate YOLO affichée « Bâtiment C · Façade 4 · Étage 1 · Appartement à confirmer » ;
  - **une seule** ligne d'audit d'import malgré 14 minutes de consultation de l'état ;
  - captures : `chaine-selection-C5-C6.png`, `chaine-photo-ac7faf87.png`.
- **Vol avec arrêt D5** (`vol_arret_D5.log`) :
  - mission `2ba91f10-3aad-4e6a-9ef8-b603dd3b678c`, run `full_inspection_20261128_210730_6043` ;
  - arrêt `operator_requested_return_to_H` ;
  - atterrissage `landed_on_H` à 0,027 m, désarmé ;
  - 3 photos, inspection n° 282 (Bâtiment D) ;
  - un seul run, donc aucune sortie après l'arrêt.
- **Redémarrage** (`docker compose restart`) : utilisateurs, résidences, bâtiments (codes inclus), appartements, achats, inspections, pièces jointes (2 370 fichiers présents sur le disque), anomalies et missions sont **identiques** avant et après.
- Le checkpoint `c880868e` est inchangé (`a8eb8d6d80248558`, 1 628 points). DataSum est inchangé (1 628 photos, 179 Mo).

## 10–12. Problèmes, causes et corrections

1. **Audit à chaque consultation.**
   - Cause : `GET /missions/{id}` réimporte les runs terminés et écrivait une ligne d'audit même sans nouveauté (environ 330 000 par jour, table de 235 Mo).
   - Correction : l'audit n'est écrit que si l'import ajoute quelque chose.
   - Test : il échouait avant (3 lignes au lieu de 1) et passe après.
   - Les lignes existantes sont conservées.
2. **Collision de codes en création simultanée.**
   - Cause : deux créations lisent le même numéro maximal.
   - Correction : verrou de ligne sur le bâtiment ou la résidence parent pendant l'attribution du code.
3. **Ordre des listes.**
   - Les bâtiments s'affichaient de P à A ; ils sont maintenant triés par code.
   - Les appartements sont triés par numéro de code.
   - La recherche porte aussi sur le code.
4. **Appartement déplacé dans un autre bâtiment.** Il reçoit le code suivant de ce bâtiment (test ajouté).
5. **Accessibilité.**
   - Les pages Anomalies, Saada et Inspections avaient une deuxième zone principale (`<main>`) et une double marge.
   - Dans la vue 3D, les icônes de rotation s'affichaient « 0 », les étiquettes étaient illisibles et les boutons empilés. Ces trois défauts sont corrigés et vérifiés sur capture.
6. **Tests rendus fragiles par le renommage.** Les sélecteurs ont été mis à jour sans retirer aucune vérification.

## 13. Améliorations UX/UI

- **Tableau de bord :**
  - une vue d'ensemble de 7 indicateurs adaptée au rôle ;
  - les actions « à réaliser » ne montrent que les files non vides ;
  - un panneau « Inspections par drone » (en cours, prêtes, terminées, en échec) remplace la bannière décorative ;
  - les connexions et les imports sont retirés de « Dernière activité » ;
  - le doublon « Appartements suivis » est supprimé.
- **Vue 3D :**
  - une lettre par bâtiment, à taille constante à l'écran ;
  - les bâtiments sélectionnés ou ciblés par la mission sont mis en évidence ;
  - des boutons zoomer, dézoomer et tourner (44 px) ;
  - la scène est utilisable au clavier (flèches).
- **Formulaires et listes :** les libellés « A1 · Bâtiment A · Jasmin · Les Jardins d’Anfa » et l'inventaire Saada sont organisés par étage, avec des pastilles A1, A2…

## 14. Nomenclature

Les règles sont implémentées dans `backend/app/nomenclature.py` et dans la migration `dd0105` :
- un code de bâtiment est unique dans sa résidence, un code d'appartement est unique dans son bâtiment ;
- le numéro d'un appartement suit sa position (étage, puis rang) ;
- les codes sont attribués automatiquement à la création ;
- la colonne `reference` et les identifiants internes ne changent jamais, donc les API, le simulateur, les exports et DataSum ne sont pas affectés.

Côté interface, `frontend/src/naming.ts` traduit les références techniques des photos et des anomalies en libellés courts.

## 15. Fichiers modifiés

**Backend :**
- `app/nomenclature.py` (nouveau)
- `alembic/versions/dd0105_short_codes.py` (nouveau)
- `app/models.py`, `app/presentation.py`, `app/api.py`, `app/simulator.py`, `app/main.py`
- tests : `test_nomenclature.py`, `test_dashboard_portfolio.py`, `test_simulator.py`

**Frontend :**
- `src/naming.ts` (nouveau)
- `src/components.tsx`, `src/types.ts`, `src/styles.css`
- pages : `Dashboard`, `ActionCenter`, `AnomaliesPage`, `SaadaPage`, `SaadaModelViewer`, `InspectionsPage`, `RecordsPage`, `DetailPage`, `EntityForm`, `TicketWizard`
- tests : `e2e/ux-tour.spec.ts`, `saada-chain-codes.spec.ts`, `api_nomenclature_probe.py` (nouveaux) ; `application`, `business-v2`, `accounts-apartments`

**Simulateur :**
- `scripts/appdrone_executor.py` : fonction `gz_renderer()`, option `APPDRONE_GZ_RENDERER`, `gpu` par défaut
- `tests/simulation/test_executor_renderer.py` (nouveau ; 18/18 avec les tests de l'exécuteur)

## 16. Non testé

| Élément | Raison |
|---|---|
| Vol complet en rendu logiciel (`LIBGL_ALWAYS_SOFTWARE=1`) | Non effectué : il faut vérifier la charge CPU et la cadence des images en vol |
| Redémarrage complet de l'hôte Windows/WSL | Non effectué (seuls les services Docker ont été redémarrés) |
| Lecteur d'écran et contraste mesuré | Non effectués |

## 17. Problèmes restants

- La fuite mémoire de Gazebo reste à corriger. La cause est confirmée au sol (pilote GPU d3d12) ; l'essai en vol du rendu logiciel est bloqué par une sécurité volontaire (section 8 bis). Une décision est nécessaire.
- L'attribution des anomalies à un appartement reste indémontrable sans limites géométriques ; elle reste « Appartement à confirmer ».
- Une deuxième mission lancée pendant un vol est mise en file au lieu d'être refusée.
- Il n'existe pas d'envoi des rapports par email.

## 18–19. Démarrage et état final

```
cd /home/amine/Project/AppDrone && docker compose up -d
systemctl --user start appdrone-executor
```

À l'arrêt de cette phase :
- la pile réelle était en bon état, avec la migration `dd0105` appliquée ;
- l'exécuteur était actif ;
- aucun vol n'était en cours ;
- la pile isolée a été arrêtée (ses données sont conservées).
