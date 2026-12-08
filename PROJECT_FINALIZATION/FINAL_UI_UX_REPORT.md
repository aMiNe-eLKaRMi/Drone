# Interface et expérience utilisateur — 8 déc. 2026

## Système visuel (§15)

- **Feuille de style.** `frontend/src/hub.css` (préfixe `hx-`) étend l'identité Résidia : vert forêt, fond clair, cartes blanches.
- **Échelle d'espacement unique** : 4, 8, 12, 16, 24, 32 px (`--s1` à `--s6`). Rayons de 8 et 12 px, deux niveaux d'ombre.
  - Les espacements des panneaux, des sections Saada et des cellules de tableau existantes ont été harmonisés ; l'inventaire était trop serré.
- **Hiérarchie.**
  - En-tête de page : surtitre, titre de 28 px, description.
  - Héros de détail avec actions, puis navigation par ancres collante.
  - Sections en cartes.
- **Composants** :
  - cartes d'inspection (titre, date, bâtiments, appartements, photos, vidéos, constats, anomalies validées, statut de validation et du rapport, avertissement de couverture) ;
  - pastilles de statut (point et libellé, jamais la couleur seule) ;
  - barres de progression, indicateurs, onglets ;
  - modales (en feuille basse sur mobile), visionneuse plein écran, barre d'actions groupées ;
  - squelettes de chargement, états vides illustrés, alertes d'erreur.
- **Animations légères** : apparition (`hx-fade`, `hx-pop`), survol des cartes, chatoiement des squelettes.
  - Toutes sont désactivées avec `prefers-reduced-motion`.
- **Accessibilité** :
  - dialogues `role="dialog"` et `aria-modal` ;
  - libellés `aria-label` sur les contrôles sans texte ;
  - navigation au clavier dans la visionneuse (Échap, ←, →) ;
  - texte secondaire à au moins 4,5:1 (`--ink-2`).

## Diagramme du technicien

Méthode « dataviz » : forme circulaire pour une répartition en parts exclusives, couleurs d'état imposées par la mission, palette passée au validateur.

| Contrôle du validateur | Résultat |
|---|---|
| Luminosité | PASS |
| Séparation pour daltoniens | PASS (ΔE ≥ 10) |
| Vision normale | PASS (ΔE ≥ 15) |
| Contraste | PASS (≥ 3:1) |
| Saturation du gris « annulée » | FAIL attendu : ce gris neutre est imposé par la mission |

- Le premier orange (`#b9741c`) a été remplacé par `#b8860b` : trop proche du rouge (ΔE 12), il a été corrigé avant livraison.
- Chaque catégorie a une icône et un libellé. Un tableau légende donne les nombres et les pourcentages.
- Au survol, l'arc s'épaissit et le centre affiche la catégorie.
- Un espace de 2 px sépare les arcs.

## Responsive

Captures à 1920×1080, 1440×900, 1024×768, 768×1024 et 390×844 : 9 pages (4 administrateur, 3 client, 2 technicien) × 5 résolutions = 45 captures, rangées dans `evidence/web_redesign_20261208/responsive/`.

- **Aucun débordement horizontal** (contrôle `scrollWidth`) et **aucune erreur JS ou HTTP**.
- Sur mobile, les grilles passent sur 1 colonne et les galeries sur 2.
- Les actions du héros prennent toute la largeur ; la navigation par ancres défile horizontalement.

Défauts trouvés en inspectant les captures, puis corrigés avant livraison :

| Défaut | Correction |
|---|---|
| Champ de recherche : icône au-dessus du champ (règle globale `label { flex-direction: column }`) | Forcé en ligne |
| Diagramme : icônes de légende géantes (`.hx-donut svg` touchait aussi les icônes ; `svg { display: block }` de Tailwind) | Sélecteurs ciblés |
| Pastilles de statut empilées (règle `span` de liste trop large) | Sélecteur `:first-child` |
| Navigation par ancres collante qui masquait les cartes | Collée en haut, fond opaque |
| Libellés anglais (« crack ») à côté des types | Retirés |
| « Bâtiment A » en double dans les filtres (deux résidences) | Nom de la résidence ajouté quand le code est ambigu |
| Inspections sans photo affichées « À valider » | Statut « Sans photographie » ou « Rapport publié » |
| Interventions anciennes « Créneau non défini » | Date affichée avec « horaire non précisé » |

## Pages retirées ou redirigées

- `/app/analyse-ia` et `/app/anomalies` redirigent vers `/app/inspections`.
- Pour un client ou un technicien, `/app/clients`, `/app/reports`, `/app/audit` et les autres listes d'administration redirigent vers `/app`.
- Pour un technicien, `/app/inspections` redirige vers `/app` et `/app/inspections/:id` vers `/app/interventions`.
