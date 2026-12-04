# 15 — Scénarios d'échec : validation

Date : 30 nov. 2026. Tous les rejeux ont lieu sur la **pile isolée** (8081, base `residia-e2e`) et sur le simulateur partagé, en dehors de toute donnée utilisateur. Les checkpoints et les preuves sont conservés. Rien n'a été supprimé.

Outils créés :

| Spec | Rôle |
|---|---|
| `e2e/saada-failure-injection.spec.ts` | Planifie et lance une mission d'un logement, injecte la panne **une fois le drone à plus de 2 m**, puis vérifie l'état affiché |
| `e2e/saada-sitl-loss-close.spec.ts` | Procédure de perte SITL via l'interface |
| `e2e/saada-close-without-flight.spec.ts` | Clôture sans nouveau vol via l'interface |

**Règles vérifiées dans tous les cas** :
- aucune mission en échec n'est présentée comme « terminée » ;
- aucun atterrissage n'est revendiqué sans preuve du contrôleur de vol ;
- pas de mission bloquée indéfiniment « en cours ».

## 1. Rejoués en direct pendant cette reprise

| Scénario | Comment | Résultat observé | Défaut révélé → correction |
|---|---|---|---|
| **Extinction de WSL pendant un démarrage** (réel, mission utilisateur du 30 nov., 11:46) | Arrêt du système (journal : « The system will power off now! ») | Mission en échec, aucun décollage. Message faux « rendu non demandé ». Exécuteur verrouillé sans issue visible. | ISS-37 (message), ISS-38 (état affiché et clôture sans vol), ISS-40 (panneau faux « hors H 0,00 m »). Mission clôturée via l'interface. |
| **Perte du simulateur PX4** (armé, sur le H) | `pkill -KILL` du processus PX4 | Le suiveur passe en failsafe, puis **mission « en cours » plus de 35 min**. Après interruption : `recovery_required`, atterrissage **non confirmé**, désarmement non confirmé. | **ISS-47** : chien de garde PX4 dans le lanceur, fin de run bornée, arrêt de la session sans aéronef, éligibilité SITL. Résolu via l'interface : confirmation de perte SITL, puis clôture (`px4_kill_armed_on_pad_run1/recovery/`). |
| **Arrêt coopératif** | `POST /stop` pendant le transit (mission `beb057c4`) | Retour au H, posé, désarmé ; mission « arrêtée par l'opérateur après la sortie » | — |
| **Arrêt entre deux sorties** | `POST /stop` au départ d'une sortie (mission `999c16ad`) | **Refusé à tort** deux fois (« vol déjà terminé ») | **ISS-44** corrigé (`live.json` périmé) ; arrêt accepté ensuite |
| **Redémarrage de l'exécuteur pendant une mission** | `systemctl --user restart` pendant le démarrage d'une sortie (missions `999c16ad` et `14741cff`) | Le vol n'est pas interrompu (`KillMode=process`) ; l'exécuteur reprend le suivi | — |
| **Prévol refusant d'armer** (profondeur muette) | Défaillance réelle, 1 run sur 24 | Armement refusé (sûr). Run classé à tort « atterrissage non stabilisé ». | **ISS-41** : classé `startup_failed` / `communication_preflight_refused_arming` |
| **Atterrissage hors H** | Réel (vol capteurs 5, repli de sécurité après délai de planification) | `outside_H` à 90,2 m **exact** (vérité terrain), mission en échec, reconnaissance de l'atterrissage via la procédure existante | ISS-45 (cause, ouvert) |
| **Retour non planifiable dans le délai** | Réel (même vol) | Repli `AUTO.LAND` sur place, pas de route non vérifiée | ISS-45 |
| **Plan qui ne correspond plus aux preuves** | Réel (vols capteurs 2 et 4) | Photos refusées comme preuves, checkpoint non avancé, aucune couverture revendiquée | ISS-42, ISS-43 |

## 2. Couverts par des tests et validations antérieurs (non rejoués aujourd'hui)

| Scénario | Preuve existante |
|---|---|
| Exécuteur hors ligne (interface désactivée, état affiché) | `e2e/executor-offline.spec.ts` |
| Perte SITL puis reprise au checkpoint | `e2e/saada-b13-sitl-recovery-resume.spec.ts` (B13) |
| Atterrissage hors H puis reprise dans une nouvelle session | `e2e/saada-outside-h-restart-live.spec.ts` |
| Échec au sol puis reprise | `e2e/saada-ground-abort-resume-live.spec.ts` |
| Prévol interrompu puis reprise | `e2e/saada-retry-unarmed-preflight-live.spec.ts` |
| Pression mémoire (retour coopératif) | Vol L13/L14 du 30 nov. : garde déclenchée à 3 458 Mo, posé à 0,022 m (05 §2) ; pré-contrôle des ressources (ISS-28, 6 tests) |
| Batterie faible et budget de sortie | `sortie_budget.py`, réserve de retour (tests `tests/navigation`) ; sorties terminées sur réserve (05) |
| Double import, idempotence | `bb0103_simulator_import_idempotence` ; tests backend `test_simulator.py` |
| Échec d'import | Bandeau « Import des résultats incomplet » (`InspectionsPage`) ; tests backend |
| Échec d'enregistrement vidéo | `test_flight_video.py` ; état « Échec de la vidéo » affiché |
| Échec de capture | Preuves refusées (sidecar, SHA-256, tolérance de pose) : `capture_evidence.py` ; vols capteurs 2 et 4 ci-dessus |

## 3. Rejeux en vol avec injection de panne (pile isolée, logement L13)

| Scénario | Run | Déroulé mesuré | État affiché | Verdict |
|---|---|---|---|---|
| **PX4 tué, armé sur le H** (essai 1) | `…220151_52113` | Failsafe du suiveur, puis attente **indéfinie** (> 35 min « en cours ») | Après interruption : `recovery_required`, atterrissage `null` | Défaut **ISS-47** révélé |
| **PX4 tué en vol à 4,28 m** (essai 2) | `…224141_62411` | Chien de garde inopérant : ma sonde se trouvait elle-même (`pgrep -f`). Après interruption, la fin de run bornée a fonctionné (`navigation_kept_running_for_recovery`). | `recovery_required`, atterrissage `null`, désarmement `false` | Sonde corrigée (`pgrep -x px4`) ; procédure SITL via l'interface |
| **PX4 tué en vol à 2,83 m** (essai 3, correctifs complets) | `…225917_67850` | `px4_process_absent_confirmed` (3 sondes) → fin de run → `landing_unconfirmed` → `simulation_stopped_after_px4_loss` → statut écrit, **sans intervention manuelle** | **`recovery_required` en ≈ 2,5 min**, jamais « terminée » | **VALIDÉ**. Clôturée via l'interface (perte SITL sans progression, ISS-47) |
| **Lancement concurrent** | — | Pendant que la mission PX4 était verrouillée, `POST /start` d'une autre mission → **HTTP 409** « Une autre mission utilise déjà le simulateur » | — | **VALIDÉ** (refus attendu) |

| **Liaison MAVROS coupée en vol à 4,29 m** | `…231036_70465` | Le suiveur détecte l'absence de données PX4 fraîches (`frame_sync_invalid: px4:no_fresh_acquisition`) ; **PX4 applique son failsafe** et se pose sur place ; le wrapper relance `mavros_node` (« MAVROS exited, restarting in 2s »), ce qui permet à la fin de run de vérifier contact et désarmement | `recovery_required`, **`outside_H` à 6,19 m**, désarmé | **VALIDÉ** : aucun faux succès, atterrissage déclaré exactement |
| **Caméra coupée en vol à 4,43 m** (`camera_bridge`) | `…2318*` | Les points sont déclarés « terminés » (échecs de capture, à analyser) ; le retour n'est **pas planifiable dans les 45 s** (perception de profondeur perdue) → repli : atterrissage sur place | `recovery_required`, **`outside_H` à 100,4 m**, désarmé | **Comportement sûr, mais à améliorer** : même symptôme qu'ISS-45, y compris en profil **stable** |
| **Atterrissage hors H reconnu puis re-verrouillé** | missions MAVROS et caméra | La reconnaissance opérateur était écrasée 50 s plus tard par une réconciliation périmée ; exécuteur bloqué (409 sur les vols suivants) | Avant : « échec » côté API, verrou côté exécuteur | **ISS-49** corrigé ; reconnaissance stable vérifiée (60 s) |

| **Redémarrage de l'exécuteur en vol à 4,36 m** | `…232827_75054` | `systemctl --user restart` en vol ; le lanceur continue (`KillMode=process`), l'exécuteur reprend le suivi | **`finished`**, posé sur le H à **0,013 m**, désarmé | **VALIDÉ** |
| **Double clic sur « Lancer » + lancement concurrent** (`saada-ui-flows`) | `…20261201_002601_80650` | Double clic → **une seule** requête de départ (`[202]`) ; départ concurrent d'une autre mission **mis en file**, jamais en vol simultané, puis annulé. Le vol lui-même : prévol de communication **refusé** (`px4:no_fresh_acquisition`) | Après correctifs : `startup_failed` / `communication_preflight_refused_arming`, `flight_attempted: false` ; mission fermée via l'interface | **Double lancement : VALIDÉ.** Partie « arrêt en vol » non atteinte (pas de décollage) ; défauts **ISS-50** révélés et corrigés |
| (préalable) sélecteur de test périmé | — | La spec cherchait le bâtiment par référence ; l'interface affiche « Bâtiment C » | — | Spec corrigée (résolution du libellé par l'API) |

| **Ressources insuffisantes au départ** (réel, mission bâtiment, 3 tentatives) | — | Pré-contrôle ISS-28 : 10 434 puis 10 491 Mo disponibles < 10 500 Mo (navigateur de test ouvert et conteneurs Hadoop présents) → **aucun démarrage** ; une autre fois, refus par le pilote de sorties avant la sortie 1 | D'abord `recovery_required` (verrouillé) → après correctif **`failed`**, exécuteur libéré | **Refus VALIDÉ** ; **ISS-51** corrigé (deux messages de refus reconnus comme sûrs). Le seuil n'a pas été abaissé : la mission a été relancée via l'API sans navigateur ouvert pendant le vol. |

Les rejeux suivants sont complétés au fil des exécutions (§4).

## 4. Autres rejeux en vol


Voir §4 (complété au fil des exécutions) : PX4 tué en vol (au-dessus de 2 m) avec le nouveau chien de garde, perte de MAVROS (communication et télémétrie), perte de la caméra, redémarrage de l'exécuteur en vol, double lancement et vol concurrent.
