# Cartographie 3D par les capteurs (P4, 4 déc. 2026)

**Verdict : PARTIELLEMENT VALIDÉ.** La carte OctoMap (voxels de 0,2 m) est exportée à chaque vol et mesurée ici sur 7 vols : 4 secteurs de la campagne et les 3 profils de navigation.

**Trois objets distincts, à ne pas confondre :**
- **carte reconstruite** : OctoMap construite à partir de la profondeur ;
- **modèle architectural** : le fichier de conception GLB affiché dans AppDrone ;
- **modèle texturé** : non produit, faute de reconstruction RTAB-Map dense ou photogrammétrique.

| Run | Profil | Voxels | Taille PLY | Emprise XY (1 m²) | ≤ 0,2 m de la référence | ≤ 1 m | > 1 m (non classés) | Durée simulée |
|---|---|---|---|---|---|---|---|---|
| 20261201_175614_84837 | campagne 3348e5b1 (stable) | 242 271 | 3.6 Mo | surface_xy m² | 49 % | 53 % | 47 % | 1369 s |
| 20261201_194228_140915 | campagne 3348e5b1 (stable) | 204 652 | 3.1 Mo | surface_xy m² | 47 % | 51 % | 49 % | 1307 s |
| 20261202_000734_29013 | campagne 3348e5b1 (stable) | 231 963 | 3.5 Mo | surface_xy m² | 57 % | 61 % | 39 % | 1303 s |
| 20261202_171112_16233 | campagne 3348e5b1 (stable) | 128 784 | 1.9 Mo | surface_xy m² | 51 % | 55 % | 45 % | 573 s |
| 20261203_214436_4319 | stable | 79 147 | 1.2 Mo | surface_xy m² | 74 % | 76 % | 24 % | 370 s |
| 20261203_222337_13307 | capteurs (VO non reçue) | 115 074 | 1.7 Mo | surface_xy m² | 63 % | 67 % | 33 % | 343 s |
| 20261203_232451_26672 | capteurs + vitesse VO | 135 050 | 2.0 Mo | surface_xy m² | 68 % | 73 % | 27 % | 327 s |

Mesures : `scripts/analysis/map_quality.py`, avec pour référence la géométrie de collision statique de la résidence (382 volumes), qui n'est pas un relevé.

## Lecture
- **Précision** : 47 à 74 % des voxels sont à moins de 0,2 m de la référence, c'est-à-dire à la résolution de la carte.
- **Voxels à plus de 1 m** (24 à 49 %) : sol, végétation, mobilier urbain absents de la référence, ou erreurs de reconstruction. **Ils ne sont pas classés.** La précision des seuls bâtiments n'est donc pas isolée.
- **Densité et complétude** : taille et emprise croissent avec la durée du vol (1,2 Mo et 1 919 m² pour 6 min ; 3,6 Mo et 5 850 m² pour 23 min). La complétude par façade n'est pas mesurée.
- **Mémoire et temps** : export borné à 25 s ; la mémoire d'`octomap_server` n'a pas été mesurée isolément.

## Non validé
- Le modèle texturé : RTAB-Map reste un odomètre visuel (voir FINAL_SLAM_EKF2_VALIDATION.md).
- La comparaison au modèle architectural par façade.
- Le panneau « Carte reconstruite » d'AppDrone : non recapturé avec ces cartes dans cette session.
