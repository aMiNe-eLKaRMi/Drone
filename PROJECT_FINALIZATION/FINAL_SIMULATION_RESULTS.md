# Résultats finaux des simulations — 8 déc. 2026

Chaîne complète à chaque sortie : PX4 SITL, Gazebo, ROS 2 Humble, MAVROS (conteneur `uas_sim`), lancés par l'exécuteur (`appdrone-executor.service`) depuis AppDrone. Rendu Gazebo **logiciel** (llvmpipe, voir § 5). Une seule simulation à la fois.

## 1. Vols de validation de la phase finale (pile de test 8081)

| Mission | Périmètre | Sortie (run) | Points | Fin de sortie | Atterrissage | Désarmement | Vidéo |
|---|---|---|---|---|---|---|---|
| `7ececca4` | Appartement B12-E03-A01 (vol court) | `130607_26383` | 3/3 | terminée, mais affichée `ABORT_LANDED` (ancien code, voir § 3) | **H à 4,3 cm** | oui | 306 s, valide |
| `cf438240` | Bâtiment B12 (4 façades, 4 étages) | `131904_51333` | 109 | retour batterie (réserve 27 %) → `BATTERY_RETURN_LANDED` | **H à 0,8 cm** | oui | 898 s, valide |
| `cf438240` | idem, reprise automatique | `135253_103888` | 3 (112/112) | `MISSION_COMPLETE` | **H à 3,6 cm** | oui | 277 s, valide |

Les deux missions finissent `finished`, sans erreur active et sans incident. Chaque sortie a enchaîné décollage, navigation et évitement (OctoMap en direct), photos, vidéo, cartographie, gestion de la batterie, retour, atterrissage sur le H, contact, désarmement et import automatique dans AppDrone. Toutes ces étapes sont tracées dans les dossiers `rosbags/full_inspection_*`.

Ces vols couvrent :
- la mission courte : appartement, 3 points ;
- l'inspection d'appartement ;
- l'inspection de bâtiment en plusieurs sorties : B12, 112 points, 2 sorties avec reprise automatique après le retour batterie.

**L'inspection de façades** est couverte par B12, qui inspecte les 4 façades. Le planificateur n'a pas de périmètre « façade » isolé (périmètres : résidence, bâtiments, appartements).

## 2. Campagne de référence (production 8080, déjà validée)

Mission `cf0c7449` : 1 628/1 628 points, 16 bâtiments, 17 sorties, du 7 déc. à 20:11 au 8 déc. à 04:42. Dernière sortie sur le H à 3,8 cm. Détails : `GLOBAL_REFERENCE_CAMPAIGN_REPORT.md`. Elle n'a **pas** été relancée.

## 3. Corrections validées en vol aujourd'hui

| Problème | Cause | Correction | Preuve en vol |
|---|---|---|---|
| Faux `EMERGENCY` en fin de sortie | Retour batterie → `fault=True` → `MISSION_INCOMPLETE` → phase `EMERGENCY` | Phases `BATTERY_RETURN_LANDED` / `INCOMPLETE` / `LANDED_OUTSIDE_H` / `EMERGENCY` selon le vrai résultat d'atterrissage (`path_follower.incomplete_phase`) | B12 sortie 1 : `MISSION_INCOMPLETE BATTERY_RETURN_LANDED` |
| `ABORT_LANDED` après un succès | L'arrêt du lanceur publiait un abandon **après** l'atterrissage confirmé, ce qui renommait l'état | Abandon ignoré si l'état est terminal, posé et désarmé | B12 sortie 2 : « Abort request after terminal landing ignored; status stays MISSION_COMPLETE ». Le vol appartement, lancé avant la correction, montrait encore `ABORT_LANDED COMPLETE` |
| Ancien message d'erreur sur une mission terminée | L'API reprenait l'erreur de n'importe quelle sortie échouée de l'historique | Erreur active seulement en `failed` / `recovery_required` / `plan_failed`. Liste `incidents` séparée, affichée comme historique | Prod : campagne `finished`, erreur vide, 4 incidents en historique dont la sortie 13 `outside_H`. 0 mission `finished` avec erreur sur 30 |

## 4. Incident de la sortie 13 (atterrissage à 80,3 m du H)

- **Cause réelle** (run `024401_295080`, `navigation.log` lignes 3102–3108) :
  - une mise à jour de la carte (révision 1803) a placé des voxels **en direct** de la façade à 1,6–1,85 m du drone, pour une marge de 2,0 m ;
  - le drone était hors de toute enveloppe **statique** (0,15 m au-delà de la boîte `box_0072` élargie) ;
  - l'échappement d'enveloppe ne traitait que les conflits statiques : refus `no_static_conflict`, puis `GEOFENCE_FAILSAFE`, puis `AUTO.LAND` sur place.
- **Correction** : `safety/recovery.py::live_voxel_escape`, appelée par `ros_guard._start_envelope_escape` quand l'échappement statique refuse avec `no_static_conflict`. Elle n'accepte que des cas strictement sûrs :
  - intrusion ≤ 0,4 m (`tracking_margin`) ;
  - aucun conflit statique ni de sol ;
  - mouvement qui s'éloigne des voxels, sans jamais descendre ;
  - distance aux voxels qui ne diminue jamais le long du trajet ;
  - cible libre (statique, direct et sol) et dans la géobarrière sûre.

  Même budget (3 échappements), mêmes contrôles à chaque pas, même délai. **Aucune marge réduite, aucune protection désactivée.** Les autres cas atterrissent toujours.
- **Tests** : `tests/navigation/test_live_voxel_escape.py` passe à 6/6, avec la géométrie de l'incident (façade à 1,75 m : dégagement de 0,55 m vers l'extérieur, marge de 2 m rétablie) et des refus :
  - intrusion profonde ;
  - drone coincé entre deux façades ;
  - conflit statique ;
  - sol ;
  - aucun voxel ;
  - géobarrière ;
  - intégration au garde-fou.
- **Limite honnête** : la situation ne s'est pas reproduite pendant les vols B12 (0 échappement, 0 `GEOFENCE_FAILSAFE`). La correction est validée par les tests, pas encore en vol.

## 5. Ressources pendant le vol B12 (RTX 4060 Laptop, 16 Go)

Échantillons toutes les 5 min (`evidence_resources_b12_20261208.log`) :

| Mesure | Valeur pendant le vol |
|---|---|
| RAM utilisée / disponible | 10,3–10,6 Go / 5,0–5,3 Go, **stable** sur 35 min (aucune fuite) |
| Swap | 5 → 47 Mo (sur 4 Go) |
| `uas_sim` | 570–960 % CPU, 5,7–5,9 Go |
| Charge moyenne | 11–16 |
| GPU | 0 Mo, 0 %, 52 °C : non utilisé |

- **GPU** : le chemin GPU de WSL (Mesa/D3D12) fuit environ 1,4 Mo par image de caméra rendue, soit 339 Mo/min à 4 Hz (ISS-02, mesuré le 30 nov.). Le rendu logiciel llvmpipe ne fuit pas (0 Mo/min, confirmé ci-dessus).
- **Décision** : rester en rendu logiciel (`APPDRONE_GZ_RENDERER=software`, réversible). Le GPU n'est pas assez stable sous WSL pour ce projet.
- **Non mesuré** : les températures du processeur, que WSL n'expose pas.

## 6. Suites de tests du simulateur

`uas_sim`, ROS sourcé : **551 réussis, 1 ignoré**. Le test ignoré compare les copies d'AppDrone, qui ne sont pas montées dans le conteneur ; lancé depuis l'hôte, il réussit (1/1).

Un échec trouvé puis corrigé : `test_reconcile_terminal_write_is_compare_and_set` vérifie le SQL exact de l'écriture « comparer puis écrire ». A-04 (7 déc.) y avait ajouté la colonne `error`. L'écriture du motif d'échec se fait maintenant dans une seconde requête, seulement si la première a gagné. Le test n'a pas été modifié, et l'exécuteur a été redémarré hors vol.
