# Rapport global — AppDrone et simulation Saada

État documentaire arrêté le **27 novembre 2026 à 19:27 UTC**. Cette synthèse utilise le code local et les preuves déjà présentes. Aucun nouveau test, build ou vol n’a été lancé pour la préparer.

## A. Présentation et architecture

AppDrone fournit les écrans de gestion Saada, de planification/suivi de mission et de consultation des résultats. Le simulateur prépare le monde, calcule les trajets, pilote le drone SITL et produit photos, métadonnées et journaux. L’API ne lance pas de commande fournie par le navigateur : elle transmet une mission et des identifiants validés à l’exécuteur WSL.

```mermaid
flowchart LR
  U[Navigateur administrateur] --> FE[Frontend React / TypeScript]
  FE -->|API authentifiée| API[API FastAPI]
  API <--> DB[(PostgreSQL)]
  API -->|requêtes signées HMAC, HTTP local| EX[Exécuteur WSL : file et verrou]
  EX -->|script contrôlé / Docker| SIM[Gazebo + PX4 SITL + ROS 2 + MAVROS]
  SIM --> NAV[Planificateur et contrôleur]
  SIM --> CAM[Caméras RGB / profondeur]
  CAM --> YOLO[YOLO, analyse indépendante de la capture]
  SIM --> STORE[Runs : photos, sidecars, logs, checkpoint]
  STORE --> EX --> API --> DB
  API --> FE
```

Le frontend est React/TypeScript avec Vite, React Router et Three.js; les écrans Saada sont dans `frontend/src/pages/SaadaPage.tsx`, `InspectionsPage.tsx`, `AnomaliesPage.tsx` et `SaadaModelViewer.tsx`. Versions déclarées dans `frontend/package.json`: React 19.2, Router 7.9, Three.js 0.187, Vite 7.2, TypeScript 5.9 et Playwright 1.64. FastAPI expose la logique serveur et PostgreSQL conserve missions et données métier; la configuration est dans `backend/app/config.py`, les routes de simulation dans `backend/app/simulator.py`. Les versions exactes du backend et de chaque image Docker n’ont pas été vérifiées dans cette analyse.

Le backend signe les appels vers l’exécuteur avec le secret local, sans l’envoyer au navigateur (`backend/app/simulator.py:131–173`). Il transmet plan, démarrage, état et arrêt (routes vers les lignes 207–269). L’exécuteur WSL (`scripts/appdrone_executor.py`) sérialise les demandes, garde l’état persistant et appelle `scripts/run_full_inspection.sh`; celui-ci utilise Docker et le monde/configuration Saada. Dans les conteneurs, Gazebo fournit la scène et les capteurs, ROS 2 transporte les mesures, MAVROS relie ROS à PX4, et PX4 SITL exécute l’estimation et le contrôle. Les runs résident sous `Autonomous-Drone-Inspection/rosbags/`; les captures sont rattachées à la mission par checkpoint, métadonnées et sidecars.

## B. État de la simulation

Les preuves montrent que le planificateur peut valider des routes photo : le dernier prévol a validé **56 routes sur 56**, sans cible déclarée indisponible. Les runs `full_inspection_20261127_134353_28992` et `...140126_44731` ont produit respectivement 55 et 57 nouvelles photos valides. Le premier a confirmé un retour au H à 0,0150 m. Le second s’est terminé hors H à 63,2846 m après une recherche de retour épuisée. Les photos sont comptées dans le checkpoint indépendamment des résultats YOLO.

Le run `full_inspection_20261127_140126_44731/navigation.log:3013–3018` établit la chaîne d’échec : mise à jour dynamique de dégagement, segment de retour jugé non sûr, recherche arrêtée avec `search deadline after 992 nodes`, puis repli `AUTO.LAND`. Le checkpoint enregistre `landing_result.status=outside_H`, et non un succès au H. Le déclencheur de repli est donc établi; la cause profonde de l’impossibilité de trouver un autre trajet (géométrie dynamique, limites de recherche ou interaction des deux) demande encore une trace détaillée de la recherche.

Le dernier lancement `full_inspection_20261127_191852_22654` n’a pas décollé. Son `coverage_preflight.json` contient 56 routes validées, aucune route photo indisponible, mais `return_route: null`. Le lanceur a arrêté la mission avant de démarrer la navigation; aucun point, photo ou changement de checkpoint n’en résulte. Le résumé ne donne pas le motif interne exact de l’échec de route retour. Il n’y a donc pas de preuve récente de décollage, capture, recharge et reprise après ce lancement. Les paramètres batterie/budget ne doivent pas être déduits du run 191852 : celui-ci n’a pas volé. Le budget normal de 1 600 s est défini dans `scripts/navigation/sortie_budget.py`; le code conserve aussi le mode test limité à 600 s. La campagne doit encore démontrer en vol la politique de retour batterie et la recharge.

## C. État de l’application web

AppDrone et son API sont démarrés et sains au moment de la pause. L’adresse par défaut de l’exécuteur est `http://host.docker.internal:8765` (`backend/app/config.py:24`), adaptée à l’exécuteur sur l’hôte WSL; la signature est calculée côté serveur (`backend/app/simulator.py:131–173`). L’exécuteur a été arrêté proprement pour empêcher un nouveau lancement. Il n’existe donc pas de communication active API-exécuteur à cet instant.

Les preuves navigateur antérieures démontrent l’ouverture des écrans et des résultats d’atterrissage, ainsi qu’une demande explicite de reprise/arrêt sur des scénarios archivés. Le dernier essai de reprise du 27 novembre a atteint le lancement, puis a échoué au prévol avant vol. /app/saada, /app/inspections et /app/anomalies sont implémentés, mais tous leurs parcours ne sont pas validés de bout en bout dans cette session. Les validations récentes ne démontrent pas complètement la gestion des comptes, l’isolation client/technicien, rapports et interventions.

L’association appartement reste limitée par les métadonnées : plusieurs points restent candidats aux quatre appartements du même étage (`apartment_association="to_confirm"`). Une sélection d’appartement peut donc réellement inclure les vues partagées de l’étage; elle ne prouve pas que chaque surface ou anomalie appartient au logement sélectionné. Toute attribution au client doit rester en attente tant qu’une correspondance géométrique fiable n’existe pas.

## D. Tableau de validation

| Fonction | État | Preuve disponible | À vérifier |
|---|---|---|---|
| Préparation de plan Saada | Partiellement validée | Run 191852 : 56/56 routes photo validées | Pourquoi la route de retour est absente; conserver le détail du motif |
| Décollage et navigation | Partiellement validée | Runs avec photos les 27 nov. | Refaire après correction du prévol et démontrer stabilité/couverture prolongée |
| Capture et checkpoint | Validée sur les sorties citées | Checkpoint : 812 points distincts, 820 observations, aucun fichier référencé manquant | Continuité durable pendant plusieurs sorties consécutives |
| Retour au H | Partiellement validé / incident actif | Run 134353 : 0,0150 m; run 140126 : échec, 63,2846 m hors H | Démontrer des retours répétés et expliquer la recherche épuisée |
| Recharge et reprise automatique | À valider davantage | Historique de campagne contient des sorties successives; le dernier lancement a échoué au prévol | Deux sorties consécutives observées avec point repris exact et même mission |
| AppDrone : lancement/suivi/arrêt | Partiellement validé | Écrans et interactions Playwright archivés; mission 191852 échouée avant vol | Confirmer progression et arrêt coopératif lors d’un vrai vol après correction |
| Vue 3D et télémétrie | Partiellement validée | Composants existants et preuves d’écran archivées | Corrélation en direct pendant un vol courant |
| Anomalies et attribution | Partiellement validée | Import et galerie implémentés; métadonnées `to_confirm` présentes | Attribution fiable par surface et test complet en rôle client |
| Comptes, rôles et droits | À valider | Routes et modèles présents | Tests navigateur/API avec admin, deux clients et technicien |
| Rapports/interventions | À valider | Parcours serveur et écrans présents | Prévisualisation, destinataire test, rendez-vous et affectation |
| YOLO | Intégration présente; qualité hors périmètre | Résultats de run importables | Fine-tuning reporté, comme demandé |

## E. Avancement et travail restant

Le checkpoint courant confirme **812/1 628 points photo distincts (49,88 %), 816 restants**. Il contient 820 observations; compter les photos comme des points surestimerait la couverture de huit. Couverture complète : B01, B02, B03, B04, B05, B08, B09 et B13; B12 est partiel. Par façade : B01 32/32, 24/24, 32/32, 24/24; B02 27/27, 18/18, 27/27, 18/18; B03 24/24, 18/18, 24/24, 18/18; B04 36/36, 24/24, 36/36, 24/24; B05 32/32, 24/24, 32/32, 24/24; B06 0 partout; B07 0 partout; B08 24/24, 18/18, 24/24, 18/18; B09 24/24, 18/18, 24/24, 18/18; B10 0 partout; B11 0 partout; B12 6/32, 0/24, 0/32, 24/24; B13 27/27, 21/21, 27/27, 21/21; B14 0 partout; B15 0 partout; B16 0 partout. Le checkpoint déclare zéro vue indisponible; les 816 points sans preuve restent à traiter.

1. À la reprise, analyser les sorties internes de la recherche du trajet retour pour le run 191852 et rendre sa raison observable, sans armer.
2. Corriger uniquement la cause démontrée, garder les gardes de fraîcheur, collision et dégagement; refaire le prévol et exiger une route retour validée.
3. Effectuer un vol court depuis l’interface, valider une photo dans galerie/checkpoint, retour au H et désarmement réels.
4. Surveiller au moins deux sorties avec recharge et reprise sous la même mission; poursuivre ensuite la campagne et tenir à jour le bilan par façade.
5. Après la navigation, vérifier les rôles, accès aux photos, associations, rapports et interventions. Conserver « appartement à confirmer » tant que la preuve de surface manque.
6. Le fine-tuning YOLO est reporté; la progression doit rester fondée sur la photo valide, pas sur une détection.

### Environnement à la pause

Branches : AppDrone `test`, simulateur `main`, modifications locales conservées. Conteneurs AppDrone `residia-web-1`, `residia-api-1`, `residia-db-1` sains; `uas_sim` et `uas_sim_repair` démarrés mais sans vol; `residia-e2e-api-1` unhealthy/arrêté. Exécuteur WSL arrêté, port 8765 libre. Aucun `stop.request` actif. Espace libre observé : WSL 536 Go, Windows C: 108 Go. Première vérification : relire les journaux et la sortie de recherche de `coverage_preflight.json` du run 191852; ne pas lancer de vol avant un prévol avec trajet retour valide.

## État vérifié — 28 novembre 2026 : campagne Saada complète

Cette section remplace les compteurs et états opérationnels antérieurs.

### Résultat

Mission `c880868e-7eb0-4d77-8a2b-c7fb931100ed` : **1 628 / 1 628 points photo validés (100 %)**, 0 restant, 0 échec, 0 vue déclarée indisponible ; 1 750 observations (preuves image + sidecar vérifiées par empreinte, fonction exécuteur `_checkpoint_proofs_valid` : 1628/1628). 16 bâtiments, 64 façades complètes. État `finished` côté exécuteur et AppDrone.

| Bâtiment | FAC1 | FAC2 | FAC3 | FAC4 | Total |
|---|---|---|---|---|---|
| B01 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B02 | 27/27 | 18/18 | 27/27 | 18/18 | 90/90 |
| B03 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B04 | 36/36 | 24/24 | 36/36 | 24/24 | 120/120 |
| B05 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B06 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B07 | 27/27 | 18/18 | 27/27 | 18/18 | 90/90 |
| B08 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B09 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B10 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B11 | 32/32 | 28/28 | 32/32 | 28/28 | 120/120 |
| B12 | 32/32 | 24/24 | 32/32 | 24/24 | 112/112 |
| B13 | 27/27 | 21/21 | 27/27 | 21/21 | 96/96 |
| B14 | 24/24 | 18/18 | 24/24 | 18/18 | 84/84 |
| B15 | 32/32 | 28/28 | 32/32 | 28/28 | 120/120 |
| B16 | 27/27 | 21/21 | 27/27 | 21/21 | 96/96 |

### Sorties 27–28 novembre (après corrections)

| Run | Nouveaux points | Cumul | Premier point repris | Motif du retour / batterie | Atterrissage / désarmement |
|---|---:|---|---|---|---|
| 202921_51949 | 0 (113 déjà validés, checkpoint dégradé) | 812 | — | `frame_sync_invalid` à 24 % (surcharge hôte causée par mes tests) | hors H 32,8 m / oui |
| 205752_107339 | 123 | 935 | B12/FAC1/E00/0.8125 | batterie 27,0 % ≤ 27,1 % | H 0,038 m / oui |
| 212207_117825 | 72 | 1 007 | B16/FAC2/E02 → B11/FAC3/E00 | batterie 25,0 % ≤ 25,6 % | H 0,025 m / oui |
| 214901_127954 | 43 | 1 050 | B11/FAC3/E00/0.9375 | sortie de plancher non récupérée (dérive hauteur PX4) | hors H 68,7 m / oui |
| 220649_158553 | 124 | 1 174 | B11/FAC1/E00/0.0625 | batterie 22,0 % ≤ 22,6 % (plancher récupéré en 3 s) | H 0,028 m / oui |
| 223143_169175 | 106 | 1 280 | B07/FAC1/E00/0.0556 | batterie 23,0 % ≤ 26,0 % | H 0,020 m / oui |
| 225612_179001 | 86 | 1 366 | B06/FAC1/E00/0.0625 | batterie 26,0 % ≤ 26,0 % | H 0,024 m / oui |
| 231953, 232149, 232333 | 0 | 1 366 | — | PX4 « gz_bridge timed out waiting for clock » ×3 (reprise auto 2/2 puis arrêt) | jamais armé, au sol sur H |
| 232932_221489 | 131 | 1 497 | — | batterie 24,0 % ; `frame_sync_invalid` au retour (swap épuisé) | hors H 25,2 m / oui |
| 20261128_011237_39618 | 131 | **1 628** | B10/FAC1/E00/0.0625 | tous les points terminés (batterie 26 %) | H 0,064 m / oui |

La recharge simulée et la reprise automatique au premier point sans photo valide ont été observées entre toutes les sorties réussies consécutives (205752→212207, 220649→223143→225612). Chaque photo est écrite dans le checkpoint pendant le vol (compteur vérifié en vol).

### Causes établies et corrections

1. **Recherche du retour (prévol 191852)** : plafond de 25 000 nœuds atteint avec frontière ouverte (pas épuisée). `safety/trajectory.py` : résultat structuré (found/exhausted/node_cap/deadline), budget de retour borné (200 000 nœuds), même planificateur au prévol et en vol. Rejeu : route trouvée (46 310 nœuds, 4 s, 7 segments contrôlés).
2. **Retour en vol (140126, 63 m)** : A* trop lent sur la carte vivante → repli historique contrôlé à la marge nominale → drone 1 mm dans l’enveloppe d’un toit → AUTO.LAND. `safety/obstacles.py` : élagage exact des voxels inclus dans un volume statique (décisions identiques testées, A* ~5× plus rapide) ; repli à marge de retour d’abord ; sortie d’enveloppe peu profonde vérifiée (`safety/recovery.py`).
3. **Plancher geofence** (214901) : l’estimation de hauteur PX4 (GPS) dérive de ±1,3 m ; l’évasion verticale visait seulement +0,55 m. Cible portée à plancher +1 m (mêmes contrôles) ; récupérée en 3 s ensuite.
4. **PX4 « timed out waiting for clock »** : gz_bridge n’attend que 10 s l’horloge après le spawn de la caméra de profondeur. Correctif idempotent (`patch_px4_workqueue_diagnostics.py`) : 120 s ; plus aucun échec ensuite. Une sortie non armée prouvée au sol est relancée automatiquement (≤ 2).
5. **Mémoire hôte** : le serveur Gazebo croît d’environ 300–430 MB/min (déjà présent le 26 nov.) ; en fin de sorties longues le swap s’épuisait pendant le retour (32,8 m et 25,2 m hors H). Retour anticipé quand mémoire disponible + swap < 2,5 Go (`host_memory_reserve`, compté comme retour planifié). La cause interne de la croissance Gazebo n’est pas identifiée (capture nuage de points et GPS écartées par mesure).
6. **Statuts** : run jamais armé → `return_result=not_attempted` ; retour planifié (batterie, budget, mémoire, points terminés) avec atterrissage H ≤ 0,5 m et désarmement → `succeeded` ; motif de prévol exact.
7. **Exécuteur** : faux négatifs de vivacité (lecture /proc vide) → mission relabellisée pendant un vol ; vivacité robuste + réadoption. Service systemd `appdrone-executor` : ajout `KillMode=process` (un redémarrage ne tue plus une campagne).
8. **Découpage** : estimation ×1,9 trop haute ; sorties ~155 points, arrêtées par la réserve batterie (22–27 %) ; réserve de retour live depuis la position.

### Incidents causés pendant la session (réparés)

- Le nettoyage a retiré `environment.glb`, que la revalidation hache : checkpoint réduit à 143 au début du run 202921. GLB recréés en liens physiques (85 runs, empreinte enregistrée vérifiée), checkpoint 812 restauré depuis sauvegarde automatique ; aucune photo perdue.
- Tests navigateur/backend lancés pendant un vol : surcharge (Chrome headless ~400 % CPU) et atterrissage hors H (202921). L’observateur Playwright interroge désormais l’API page fermée.

### Après redémarrage de la machine (28 nov.)

Docker Desktop a démarré les conteneurs avant que les dossiers WSL soient disponibles : montages vides (secret exécuteur, rosbags) → AppDrone « exécuteur hors ligne ». Correction : `cd AppDrone && docker compose up -d --no-deps --force-recreate api simulator-files`. Ce cas se reproduira à chaque redémarrage tant qu’une étape de démarrage ne recrée pas ces conteneurs.

Preuves : `docs/validation/saada_campaign_20261127_soir/` (journaux Playwright, captures, `sorties.jsonl`), `NOTE_TRAVAIL_20261127.md`, `NETTOYAGE_ROSBAGS_20261127.md`.

## Audit de l’application — 28 novembre 2026

Essais navigateur Playwright (formulaires et boutons visibles), sur la pile isolée `residia-e2e` (ports 8081/8001, base séparée, `FRONTEND_URL` isolé) pour les écritures, et sur l’application réelle (8080) pour les parcours Saada. `SMTP_HOST` est vide : aucun courriel réel n’est envoyé (les envois sont enregistrés `SMTP_NOT_CONFIGURED`). Preuves : `docs/validation/saada_app_audit_20261128/` et `saada_campaign_20261127_soir/`.

| Fonctionnalité | Test effectué | Résultat | Erreur corrigée | Preuve | Limite restante |
|---|---|---|---|---|---|
| Connexion / déconnexion / session | Formulaire visible, 4 comptes (admin, 2 clients, technicien), déconnexion | OK | Specs : boutons de rôle supprimés → formulaire | `application.spec.ts`, `business-v2.spec.ts` | Limite 10 connexions/15 min par compte : lancer les suites par lots |
| Espace client et technicien | Connexion client/technicien desktop et mobile | OK après correction | **Écran blanc après connexion (React #130)** : entrée de menu `reopens` sans icône (`Layout.tsx`) | `client-crash-probe.spec.ts` | — |
| Utilisateurs | Création technicien, modification, désactivation, connexion refusée côté serveur, réactivation | OK | — | `accounts-apartments.spec.ts` | — |
| Achat → activation → signalement photo → intervention → clôture | Parcours complet navigateur | OK | Environnement : liens d’activation pointaient vers 8080 | `application.spec.ts` | — |
| Résidences / bâtiments / zones / appartements | 18 pages admin sans erreur ; création/modification/suppression d’une résidence ; formulaire vide refusé ; double clic = 1 enregistrement | OK | — | `page-titles-probe`, `forms-notifications.spec.ts` | — |
| Client multi-appartements | Association de 2 appartements Saada (B02, B05) ; le client voit exactement ces 2 ; dissociation effective | OK | — | `accounts-apartments.spec.ts` | — |
| Droits côté serveur | Matrice API : admin, 2 clients, technicien, anonyme ; accès direct aux fiches, PDF de rapports, photos Saada | Aucune fuite | — | `e2e/access_matrix.py` | `/saada/tree` et `/action-center` filtrés par rôle (vérifié) |
| Inspections (listes par rôle) | `/app/inspections` client et technicien | OK après correction | **Client/technicien recevaient la page Saada admin vide** ; inspections manuelles admin déplacées vers « Inspections terrain » | `role-inspections-probe.spec.ts` | — |
| Planification Saada (résidence, bâtiment, appartement) | Sélection, calcul du plan, avis de portée réelle « Appartement à confirmer » | OK après correction | **Plan appartement B03-E01 en échec** : pas de connecteur de départ à la marge de retour (couloir étroit) → recherche élargie (≤ 8 cellules) et repli à la marge d’inspection | `saada-ui-flows.spec.ts` (`01-plan-appartements.png`) | — |
| Lancement / double clic / vols concurrents | Double clic : 1 seule requête ; 2e mission mise en file, jamais en vol simultané, annulable avant décollage | OK | Libellé « Annulée avant décollage » (au lieu de « Mission terminée ») | `saada-ui-flows.spec.ts` | Le 2e lancement est accepté en file (pas refusé) |
| Arrêt demandé | Bouton visible + confirmation ; retour au H 0,039 m, désarmé, 9 photos conservées | OK | Approche H bloquée en centrage par la dérive verticale PX4 → critère de stabilité accepte un drone centré légèrement bas | `saada-stop-active.spec.ts` (`02`, `03`) | Validé en test unitaire, à revoir au prochain vol |
| Exécuteur indisponible | Service arrêté : message « hors ligne », calcul de plan désactivé | OK | Après redémarrage machine : montages Docker vides → recréer `api` et `simulator-files` | `executor-offline.spec.ts` (`04`) | Recréation manuelle tant qu’aucune étape de démarrage ne le fait |
| Vue 3D / télémétrie | Position réelle et âge de la mesure pendant un vol | OK | — | `02-vol-suivi-3d.png` | Marqueur drone petit au zoom initial |
| Historique / progression / galerie / photo | 1 750 photos de campagne | OK après correction | **Galerie chargeait toutes les photos → `ERR_INSUFFICIENT_RESOURCES`, panneau de reprise absent** : chargement à la visibilité + pagination par 60 | `saada-outside-h-probe.spec.ts` | — |
| Reprise après atterrissage hors H / échec de démarrage | Actions visibles et vérifications serveur | OK | Bouton « Réessayer après échec avant armement » ; statuts « Aucun décollage » | `saada-campaign-sorties.spec.ts` | — |
| Anomalies | Affichage des candidats YOLO, photo, mission/run, lien inspection, attribution | OK | — | `anomalies-probe.spec.ts` (`05`) | Toutes « Appartement à confirmer » (pas de limites de logement) ; qualité YOLO hors périmètre |
| Rapports | Prévisualisation/publication PDF au client concerné, téléchargement | OK | — | `application.spec.ts` | Pas d’envoi de rapport par email dans l’application (rien à rediriger vers un destinataire de test) |
| Rendez-vous / techniciens / interventions | Rendez-vous confirmé, note privée, reprise client motivée, technicien zone commune | OK | — | `business-v2.spec.ts` | — |
| Notifications / journal | Liste, « Tout marquer comme lu » (29 → 0) ; journal sans erreur | OK | — | `forms-notifications.spec.ts` | — |
| Tests unitaires/API | Backend 48/53, simulateur navigation 293/298, analyse 31/32 | 5+5+1 échecs **antérieurs** (vérifiés sans mes changements) | — | — | Ces échecs anciens restent à traiter |

Le fine-tuning et la qualité YOLO restent hors périmètre ; une détection non résolue ne bloque plus la validation d’une sortie (run 011237 : 131/131 points, candidat non résolu).

## Correction — 28 novembre 2026 : 44 points sans preuve valide

L’affirmation « 1 628 / 1 628 points avec preuves valides » des sections précédentes est inexacte. Le checkpoint compte bien 1 628 clés dans `completed`, mais pour **44 points** la seule observation est listée dans `rejected_evidence` du même checkpoint :

- 36 points du run `full_inspection_20261125_165239_118789` : « exposure left the validated waypoint tolerance » (0,51 à 0,78 m) ;
- 8 points du run `full_inspection_20261120_190044_58549` : « stable coverage key mismatch ».

Répartition : B01/FAC1 E00–E03 (32), B01/FAC2 E03 (4), B05/FAC3 E00 (8). La vérification utilisée (`_checkpoint_proofs_valid`) contrôle l’existence et l’empreinte des fichiers, pas leur rejet ; elle ne détecte donc pas ce cas.

**Couverture réelle avec preuve valide : 1 584 / 1 628.** Le checkpoint n’a pas été modifié. Action nécessaire : retirer ces 44 clés de `completed` par une revalidation corrigée, puis les rephotographier par une sortie ciblée.

Les 1 584 photos valides sont regroupées dans `/home/amine/Project/DataSum` (une par point, `index.csv`, `metadata/`, `README.md` ; script : `Autonomous-Drone-Inspection/scripts/analysis/build_datasum.py`).

## Rectification — 28 novembre 2026 (audit) : 1 628 / 1 628 points avec preuve valide

La section « Correction : 44 points sans preuve valide » ci-dessus est **inexacte** et est remplacée par celle-ci. Les 44 photos listées dans `rejected_evidence` y ont été inscrites par d’anciennes vérifications : `commit()` ajoute les rejets de chaque sortie sans jamais les réévaluer. Le vérificateur actuel (`capture_evidence.verify_run`, tolérance de pose 0,3 m inchangée) les accepte toutes (36/36 et 8/8) ; leur erreur de pose est ≤ 0,204 m (médiane 0,094 m). L’ancien rejet venait du calcul de la position attendue, qui appliquait deux fois la rotation optique de la caméra.

- Couverture avec preuve valide selon le vérificateur actuel : **1 628 / 1 628**.
- Le checkpoint n’a pas été modifié (empreinte `a8eb8d6d…` inchangée).
- Correction du code : la revalidation remplace désormais `rejected_evidence` par le verdict courant et conserve les anciens dans `rejected_evidence_history` (vérifié sur une copie : 1 628 points, 0 rejet courant, 44 en historique, rien retiré).
- `DataSum` contient 1 628 photos ; les 44 sont signalées dans la colonne `checkpoint_history` de `index.csv`.

Détails : `AUDIT_GLOBAL_20261128.md`.
