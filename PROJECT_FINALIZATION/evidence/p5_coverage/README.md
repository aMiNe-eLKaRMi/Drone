# P5 : couverture en points ≠ couverture en surface (campagne 3348e5b1)

| Mesure | Valeur | Source |
|---|---|---|
| Points d'inspection photographiés | 1 628 / 1 628 (100 %) | checkpoint, `exterior_coverage.json` |
| Façades | 64 / 64 | idem |
| **Surface de façade dans le champ des photos** | **8 352,8 / 9 079,2 m² = 92,0 %** | `surface_coverage.json` |
| Façade la moins couverte | B07-FAC4 : 86,4 % (18 photos) | idem |
| Façades sous 80 % | 0 | idem |

Méthode (`scripts/analysis/surface_coverage.py`, 2 tests) : empreinte du champ de la caméra (sténopé, 1280×720, FOV H 75°) sur le plan de la façade, à la pose d'exposition enregistrée, coupée par le rectangle de façade issu de la géométrie exportée, puis grille de 0,1 m.

**92 % est une borne haute.** Ne sont pas pris en compte : occultations (balcons, arbres, autres bâtiments), angle rasant, flou, résolution au sol. Pour une photo exploitable, la surface réelle est inférieure.
Les logements restent « Attribution à confirmer ». Le plan de 1 628 points n'a pas été modifié. Lecture seule de DataSum.
