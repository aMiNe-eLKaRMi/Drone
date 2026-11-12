# Saada : retour prématuré, run 20261106_182046_20519

Les corrections sont appliquées, avec conservation des modifications locales.
**Les vols après correction restent bloqués avant Gazebo par l'accès Docker.**
Aucune ligne de journal ne permet donc d'annoncer deux nouvelles captures ou un
nouvel atterrissage validés. Les données du run fourni permettent en revanche
de démontrer le déclencheur et de corriger son verdict d'atterrissage.

## Premier déclencheur, valeurs et code

Journal original : `rosbags/full_inspection_20261106_182046_20519/navigation.log`.

| Ligne | Observation réelle |
|---|---|
| 188–190 | Fin du décollage au premier franchissement de hauteur, puis WP_0001 actif, OFFBOARD armé, distance 7,621 m. |
| 218 | Position odom `(2.194303,-0.551472,1.977330)` : récupération de géorepérage. |
| 219–222 | `Return corridor obstructed`, puis commande explicite AUTO.RTL. |
| 248–253 | Désarmement demandé, état désarmé puis verdict `landed_outside_H`. |

La première condition est **Z=1,977329971 m < Z_min intérieur=2,008844834 m**,
soit 31,5 mm sous la limite. `Recovery.update()` dans
`scripts/navigation/safety/recovery.py` teste `fence.contains(position,safe=True)` ;
`NavigationGuard.monitor()` lui confie la navigation à cette sortie d'enveloppe.
La marge de sécurité n'est pas modifiée par cette correction.

Le seuil de retour batterie est **15 %**, le seuil critique **10 %**. L'échantillon
batterie précédent le déclencheur vaut **78 %**. Aucun échantillon du bag n'est
sous 53 %. La batterie n'a donc pas déclenché ce retour. Le mode avant transition
est OFFBOARD, armé ; AUTO.RTL arrive après l'erreur du garde. Le waypoint est actif
depuis environ 10 s : ni son délai de 120 s ni le délai de récupération de 20 s
ne sont expirés à cette transition. Les empreintes de plan publiées/reçues sont
identiques ; le plan n'est pas vide.

Le bag montre un autre défaut d'enchaînement : à la première annonce « Takeoff
altitude reached », la vitesse physique est encore **3,95994 m/s**, principalement
ascendante. Le code passait auparavant à la première vue descendante dès
`z >= takeoff_z-0.3`, sans attendre de stabilisation. La hauteur physique monte
ensuite vers 10 m avant de redescendre sous l'enveloppe.

Le nouveau départ exige une distance au point de montée <0,3 m, une vitesse
<0,25 m/s, une télémétrie de vitesse fraîche, OFFBOARD armé et une tenue pendant
la durée de stabilisation existante. Après 60 s sans stabilisation, l'échec est
explicite ; il ne lance pas une inspection fictive. Les oscillations EKF et la
stabilité en vol après ce changement restent à mesurer : elles ne sont pas
annoncées résolues par les tests hors simulation.

## Pourquoi le corridor a été rejeté

Le SDF chargé contient **408 volumes**, relus dans `world.sdf` du run. Sa
translation world -> odom est `[-54.194480740,43.904125836,0.008844834]`.
Les coordonnées des collisions sont déjà en monde Gazebo : elles ne reçoivent
pas une seconde rotation `map_pose`.

Le contrôle reproduit avec ces volumes donne :

- premier segment depuis le H vers WP_0001 : libre ;
- cible de récupération : Z=2,258844834 m ;
- garde au sol virtuelle globale : Z>=1,968844827 m ;
- pose enregistrée au voisinage de l'erreur : Z=1,803607161 m ;
- intersection de ce segment avec les 408 volumes statiques : aucune ;
- test initial avec garde au sol : rejet ; remontée verticale avec garde au sol
  seule exemptée : libre.

La descente a donc fait passer le **départ** du corridor sous sa garde virtuelle.
Cette condition suffit à expliquer le rejet, indépendamment d'un mur. L'OctoMap
exact utilisé dans ce cycle n'est pas enregistré : aucune absence d'obstacle
dynamique n'est affirmée. La correction garde son contrôle actif.

Le nouveau traitement autorise seulement une **remontée verticale**, avec XY
réancré sur la position courante, à l'intérieur du géorepérage horizontal. Il
vérifie les volumes bruts, les marges d'obstacles et les voxels dynamiques. Il
n'autorise ni traversée basse ni passage dans un vrai sol/mur. Pour un autre
corridor bloqué, il cherche un connecteur intérieur puis réutilise le A* existant.
Si aucun trajet sûr n'existe, la procédure d'atterrissage reste disponible.

Le garde, la génération du monde et le prévol utilisent désormais la même
fermeture des surfaces minces et déduplication des volumes. En run, ils lisent
le SDF réellement chargé ; son SHA256 est attaché au profil. Pour la navigation
sur vérité Gazebo, un retour d'urgence sûr utilise le suiveur/A* en odom ; il
n'est plus délégué aveuglément à l'origine estimée de PX4. Une pose ou une carte
invalide conserve le repli d'atterrissage.

Voir `collision_evidence.json`, `short_preflight.json` et
`first_sortie_preflight.json` : respectivement 408 volumes, 2 trajets courts
validés, et 8 trajets de première sortie validés avec retour monde `[54,-44,4.5]`.
Ces résultats sont statiques, pas des vols.

## Le verdict « hors H » était prématuré

Le centre réel du H est monde `[54,-44,0.025]`, issu du JSON associé au GLB.
Les métriques ci-dessous retirent `world_to_odom` une seule fois, sans réappliquer
la transformation Blender -> Gazebo.

À l'instant du verdict ligne 253 :

- écart horizontal : **0,548790 m** ;
- hauteur monde de l'origine modèle : **1,292348 m**.

Le signal « au sol/désarmé » a donc été évalué avant la fin de la chute/pose
physique. **À la fin du bag**, les dernières poses sont stables vers :

```text
monde = [54.277438474, -43.884464906, 0.018965306]
écart horizontal au H = 0.300533634 m
```

Le résultat physique final de ce run est donc **sur H à moins de 0,5 m**, malgré
l'échec de l'inspection (zéro point terminé, zéro capture). Le verdict historique
« hors H » ne doit pas remplacer la cause initiale de retour.

Le code attend maintenant une pose physique basse et stable, pendant 0,5 s,
avant de figer le verdict ; attente bornée à 5 s. Une pose non fraîche ou non
stabilisée produit « non confirmé ». Le désarmement applicatif et le nettoyage
de fin vérifient aussi le contact physique, au lieu du seul drapeau PX4. La
procédure de nettoyage peut lire directement les poses Gazebo si le suiveur n'est
pas encore lancé. Les commandes OFFBOARD sont uniques et limitées en fréquence,
sans processus CLI retardés qui pourraient réengager ce mode pendant LAND.

Les rapports conservent séparément `initial_return_reason`, `recovery_trigger`
et `landing_result` (écarts et position monde). Un ancien journal sans ce contrôle
physique reste étiqueté comme verdict historique non revérifié. Les journaux
originaux n'ont pas été réécrits ; `diagnosis.json` contient l'audit corrigé.

## Sorties et reprise de couverture

Une couverture de 1 626 images nécessite au moins **2 439 s** pour les seules
stabilisations de 1,5 s, sans transit, capture, inférence ni retour. Aucune
estimation d'autonomie saine et représentative n'est déduite du vol instable.
Le minimum batterie de 53 % ne sert pas de motif inventé pour son interruption.

La commande complète enchaîne désormais des sorties plafonnées à **8 vues**, via
le même lanceur et le même planificateur/suiveur. `SORTIE_MAX_POINTS` permet de
changer ce plafond ; **8 n'est pas une autonomie mesurée**. Les seuils batterie
15/10 % restent actifs. Chaque nouveau run SITL constitue une nouvelle sortie
simulée après retour et arrêt du précédent.

Le checkpoint `rosbags/saada_campaign_<identité>/coverage_checkpoint.json` est
lié au GLB, à la configuration source et aux paramètres caméra. Ses mises à jour
sont atomiques. Une vue n'est acquise qu'après une capture traitée, puis un retour
posé et désarmé sur le H avec preuve physique. Une détection YOLO vide reste un
résultat traité valide. La sortie suivante omet les clés déjà acquises. Le bilan
`exterior_coverage.json` du même dossier agrège les vues ; l'association des
fenêtres aux 224 appartements reste à confirmer.

Sans nouvelle photo, sans atterrissage confirmé, après interruption opérateur ou
en cas de panne critique, la campagne s'arrête. Les progrès déjà vérifiés restent
sauvegardés. Les motifs initiaux et les résultats d'atterrissage de chaque sortie
sont conservés. Les sorties lointaines, la durée globale, l'autonomie et la reprise
en vol réel restent à valider ; aucune réussite de campagne n'est annoncée ici.
Mini City et les profils Saada alternatifs ne sont pas convertis en campagne.

## Commandes et essais réellement effectués

Depuis `/home/amine/Project/Autonomous-Drone-Inspection` :

```bash
# Qualification de deux vues distinctes, à 4,5 m et 6,5 m
MISSION_PROFILE=short bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb

# Couverture par sorties avec reprise, commande conservée
bash scripts/run_full_inspection.sh gazebo_simulation/worlds/environments/residence_saada.glb
```

Les deux commandes ont été tentées ; elles sortent avec code 1 avant Gazebo :

```text
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
```

Journaux : `flight_short.log` et `flight_complete.log` dans ce dossier.
Aucune nouvelle sortie, capture ou preuve de progression en vol ne peut être
fournie dans cette session. Les deux points courts et le retour ont été contrôlés
statiquement avec les 408 volumes du run fourni. Le lanceur de campagne ne crée
ni n'avance de checkpoint lorsque Docker est inaccessible.

Tests hors ROS : **106 exécutés, 102 réussis, 4 ignorés** dans
`tests_navigation.log`. Les modules nécessitant pytest/geometry_msgs et les tests
ROS du pipeline restent bloqués sur cet hôte. Le message « GLB sans couleurs »
dans la sortie des tests provient d’une fixture de refus d’import, pas du modèle
Saada chargé. Les neuf tests ciblés couvrent la
remontée basse sans exemption des vrais obstacles, les volumes SDF et le repère,
le départ stable, l'attente de pose physique, la séparation des motifs, les
commandes de mode et la reprise protégée du checkpoint. Ils ne constituent pas
une validation de deux captures en vol.

## Fichiers de cette intervention

- `scripts/navigation/path_follower.py`, `flight_gates.py` : départ stabilisé,
  commandes de mode bornées, verdict de pose différé et motifs séparés.
- `scripts/navigation/land_and_wait.py` : preuve physique avant désarmement/arrêt.
- `scripts/navigation/safety/recovery.py`, `safety/ros_guard.py` : remontée
  contrôlée, trajets de récupération et traces de transition.
- `scripts/navigation/safety/collisions.py`, `scripts/simulation/prepare_world.py`,
  `scripts/navigation/city_coverage.py`, `preflight_city_coverage.py` : volumes
  cohérents avec le SDF chargé.
- `scripts/navigation/mission_plan.py` : empreinte incluant physique et home.
- `scripts/navigation/saada_sorties.py`, `scripts/run_full_inspection.sh` : sorties
  bornées, checkpoint et reprise après H vérifié.
- `scripts/analysis/write_run_status.py` : cause initiale et atterrissage séparés.
- `scripts/navigation/README.md`, `tests/navigation/test_saada_return.py` et ce
  dossier d'audit.

Le GLB, le JSON de génération, les configurations locales, les profils caméra,
le rendu et l'absence du quadrillage ont été conservés.
