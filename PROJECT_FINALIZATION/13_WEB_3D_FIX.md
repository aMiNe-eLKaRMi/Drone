# 13 — Correction du modèle 3D (ISS-34) et audit de l'application web

Date : 30 nov. 2026. Signalé par l'utilisateur sur `http://localhost:8080` : « Le modèle 3D n'a pas pu être chargé. »

## 1. Reproduction (navigateur réel, port 8080)

Sonde Playwright sur `/app/saada`, connectée en administrateur. Erreurs capturées dans la console :

| Erreur | Ressource |
|---|---|
| `WebAssembly.instantiate(): … violates … "script-src 'self'"` | Décodeur Meshopt de three.js (`meshopt_decoder.module.js`) |
| `Connecting to 'blob:http://localhost:8080/…' violates … "connect-src 'self'"` (×N) | Textures WebP incluses dans le GLB, lues par `fetch(blob:)` |
| `THREE.GLTFLoader: Couldn't load texture blob:…` (×N) | Même cause |

Constats :
- le fichier GLB est servi correctement : HTTP 200, 25 733 936 octets, `application/octet-stream` ;
- le fichier source est intact (SHA-256 `d185f3a9…827ac`).

**Le serveur n'était pas en cause.**

## 2. Cause racine

C'est **ma régression d'ISS-27**, celle du 30 nov. à 03:00. En ajoutant la CSP à toutes les pages, j'ai validé les en-têtes, mais pas le chargement du modèle 3D.

Le test existant (`saada-3d-viewer.spec.ts`) ne détectait pas l'échec, pour deux raisons :
- il ne vérifiait jamais l'absence du message d'erreur ;
- il n'a pas été rejoué après ISS-27.

## 3. Correctif (minimal, CSP conservée)

`frontend/security_headers.conf` :

| Directive | Avant | Après | Justification |
|---|---|---|---|
| `script-src` | `'self'` | `'self' 'wasm-unsafe-eval'` | Autorise **uniquement** la compilation WebAssembly. `eval()` JavaScript reste interdit. |
| `connect-src` | `'self'` | `'self' blob:` | Les URL `blob:` sont limitées à l'origine de la page. Elles sont créées par le chargeur GLTF à partir du GLB déjà téléchargé. |

Le reste de la politique est inchangé : `default-src 'self'`, `frame-ancestors 'none'`, `object-src 'none'`, X-Frame-Options DENY, nosniff, etc.

## 4. Vue 3D rendue observable (pour les tests)

`SaadaModelViewer.tsx` expose son état sur `.saada-view-canvas`, ce qui ne change rien pour l'utilisateur :

| Attribut | Contenu |
|---|---|
| `data-model-state` | `loading` / `loaded` / `error` |
| `data-meshes` | Nombre de maillages du GLB |
| `data-textured-materials` | Matériaux dont la texture est réellement décodée |
| `data-building-labels` | Étiquettes de bâtiment |
| `data-highlighted-buildings` | Bâtiments mis en évidence |
| `data-drone-visible` | Marqueur du drone affiché |
| `data-frames-rendered` | Images rendues |

En cas d'échec, la cause réelle est maintenant écrite dans la console (`Saada 3D model load failed`).

## 5. Nouveau test : `frontend/e2e/saada-3d-model.spec.ts`

Le test échoue si l'une des conditions suivantes n'est pas remplie :
- aucune violation CSP, `pageerror`, erreur de texture ni HTTP ≥ 400 sur les ressources ;
- état `loaded` et aucun message d'erreur ;
- plus de 50 maillages et plus de 10 matériaux texturés ;
- **16 étiquettes** de bâtiment (A à P) ;
- **pixels réels du canevas**, décodés par `e2e/png.ts` (sans dépendance interne à Playwright) : part de pixels « modèle » (saturés ou sombres) > 0,05 et plus de 150 couleurs.

Étalonnage des seuils, mesuré le 30 nov. :

| Scène | Couleurs | Part « modèle » |
|---|---|---|
| Modèle bloqué par la CSP (grille + H seulement) | 94–101 | 0,004–0,011 |
| Résidence rendue (1920, 1366, 768, 390 px) | 205–223 | 0,12–0,34 |

Le test vérifie aussi :
- la rotation par bouton et à la souris, le zoom par bouton et à la molette, le déplacement au clavier (chacun doit modifier plus de 2 % des pixels), la vue initiale et l'actualisation de la page ;
- **4 résolutions**, sans débordement horizontal ;
- sur la page Inspections, avec une mission ciblée ouverte : la mise en évidence des bâtiments ciblés (`▶ L`), la cohérence entre le marqueur du drone et la légende, et l'actualisation.

**Preuve que le test détecte la panne** : sur la pile isolée, avec le nouveau code de la vue et **l'ancienne CSP**, le test **échoue**. Il signale 414 erreurs bloquantes : WASM et `connect-src blob:`.

| Exécution | Résultat | Preuves |
|---|---|---|
| 8081, ancienne CSP (contrôle) | **Échec attendu** | `evidence/iss34_3d/control_old_csp/` |
| 8081, CSP corrigée | **2/2** | `evidence/iss34_3d/e2e_fixed/` |
| **8080 après déploiement** | **2/2** + `csp-headers` 1/1 | `evidence/iss34_3d/prod_8080_after_deploy/` |

Mesures (8081) :

| Mesure | Valeur |
|---|---|
| Pixels modifiés par la rotation au bouton | 16 % |
| Pixels modifiés par la rotation à la souris | 25 % |
| Pixels modifiés par le zoom (bouton / molette) | 55 % / 58 % |
| Pixels modifiés par le déplacement au clavier | 14 % |

## 6. Rendu navigateur et rendu Gazebo : deux mécanismes distincts

| | Vue 3D du navigateur | Caméra Gazebo |
|---|---|---|
| Moteur | three.js / WebGL dans Chromium | Ogre 2 dans `uas_sim` |
| Rendu | GPU de l'hôte, via le navigateur | **Logiciel** (llvmpipe), choisi pour ISS-02 |
| Fichier | `residence_saada_colored_web.glb` (servi par Nginx) | `residence_saada.glb` + monde SDF |

Il n'y a aucune interaction entre les deux. La panne d'ISS-34 venait uniquement de la CSP. Les deux ont été vérifiés séparément :
- navigateur : tests ci-dessus ;
- Gazebo : `check_gazebo_renderer.py --mode software` → `llvmpipe (LLVM 15.0.7)`.

## 7. Audit fonctionnel et visuel (nouveau test `e2e/audit-all-pages.spec.ts`)

Le test parcourt chaque lien de navigation de chaque rôle, sur ordinateur (1440 px) et sur mobile (390 px) :
- administrateur : 11 pages ;
- client : 8 pages ;
- technicien : 4 pages.

Il échoue sur :
- erreur JS, erreur console ou violation CSP ;
- requête en échec, HTTP ≥ 500 ou 4xx inattendu ;
- page quasi vide, absence de titre h1, texte `undefined`, `NaN` ou `[object Object]` ;
- débordement horizontal ;
- **cellule de tableau hors de l'écran** ;
- bouton sans nom accessible.

Chaque page est capturée.

Problèmes découverts et corrigés :

| ID | Problème | Correctif | Vérification |
|---|---|---|---|
| ISS-35 | **Mobile** : les tableaux (journal, clients, interventions, rapports, inspections, tableau de bord) défilaient dans leur cadre. La colonne **État** et les dates étaient invisibles, sans indice visuel. | Sous 780 px, chaque ligne devient une carte (titre, puis informations et état). | Le nouveau contrôle détectait 15 cas, puis 28 sur le tableau de bord. **0** après correction, sur 8081 et 8080. |
| ISS-36a | Fil d'Ariane « Tableau de bord » sur `/app/inspections-terrain`, et titre « Inspections » identique à la page Saada | « Inspections terrain » dans les deux cas | Captures |
| ISS-36b | Heure de la vue 3D en format US (« 03:12:21 AM ») | `toLocaleTimeString("fr-FR")` | — |
| ISS-36c | Vignette photo bloquée sur « Chargement » en cas d'erreur ; photo de détection affichée « indisponible » pendant son chargement | État d'échec explicite (« Photo indisponible ») et état de chargement distinct | `tsc` |

Constats sans correction :
- le panneau « Liens de développement » du profil administrateur apparaît parce que la production locale tourne en `ENVIRONMENT=development` (limite connue) ;
- dans les captures pleine page, le menu latéral s'arrête avant le bas de la page : c'est un artefact de capture (menu fixe), pas un défaut.

## 8. Fichiers modifiés

| Dépôt | Fichiers |
|---|---|
| AppDrone, frontend | `security_headers.conf`, `src/pages/SaadaModelViewer.tsx`, `src/pages/InspectionsPage.tsx`, `src/pages/Layout.tsx`, `src/pages/RecordsPage.tsx`, `src/styles.css` |
| AppDrone, tests navigateur | nouveaux : `e2e/saada-3d-model.spec.ts`, `e2e/audit-all-pages.spec.ts`, `e2e/png.ts` ; modifiés : `e2e/forms-notifications.spec.ts`, `e2e/ui-states.spec.ts` (voir 09 §3) |

Copies d'origine : `backups/20261130_phase2_web3d/`.
