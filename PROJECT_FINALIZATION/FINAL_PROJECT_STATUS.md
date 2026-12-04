# État final du projet (4 déc. 2026)

**En production locale (8080/8000), validé.** Le projet n'est pas terminé sur trois points : SonarQube bloqué, VO et cartographie partielles, dépendances de l'image simulateur à mettre à jour. Détail : `FINAL_VALIDATION_MATRIX.md`.

## Défauts corrigés cette session (02_ISSUES_TRACKER)
| ISS | Sujet | Validation |
|---|---|---|
| 64 | Perte de pose en vol : `path_follower` saturé, pas Gazebo | vols nominal, stress et contre-épreuve |
| 67 | Montages Docker vides après démarrage tardif | unité systemd qui réessaie |
| 68 | Plantages sur atterrissage nul ou checkpoint vide | tests |
| 69 | Abonnements gz-transport de PX4 perdus au démarrage | GZ_IP : 54/54 démarrages (contre 2 échecs / 14) ; effet probable, non prouvé |
| 70 | VO jamais reçue par EKF2 | ULog : `cs_ev_vel` actif, vol posé sur H |
| 71 | Galerie : campagnes en sous-dossier invisibles | API isolée et production |
| 72 | Confirmation d'atterrissage figée 37 min (DDS mémoire partagée) | 12 cycles + 1 vol |
| 73 | Tableaux hors écran en tablette | audit 3 rôles × 3 largeurs |
| 74 | Contextes WebGL et textures non libérés | test mémoire 20 visites |

## Ouvert
- **SonarQube** : `SONAR_TOKEN` absent. Lancer `sonar_scan.sh` depuis un shell qui l'exporte.
- **ISS-56 (IA)** : le détecteur ne détecte pas les fissures réelles. Hors périmètre, projet IA indépendant.
- **Image simulateur** : pillow, protobuf, setuptools, etc. vulnérables ; reconstruction et revalidation nécessaires.
- **VO** : vitesse seule, aucun gain démontré ; pas de profil sans GNSS.
- **Cartographie** : pas de modèle texturé ni de complétude par façade.
- **Démarrage** : la cause racine de la perte d'abonnement gz-transport n'est pas établie.

## Décisions à prendre par l'utilisateur
1. Commit et push : rien n'a été commité. Diffs dans `backups/20261204_predeploy/`.
2. Purge de `audit_logs` (1 007 468 lignes, sans croissance) : non faite.
3. Exporter `SONAR_TOKEN` dans la session.
4. Ce qui a été touché par erreur, puis restauré : mes tests Playwright ont réécrit 37 captures de `AppDrone/docs/validation/`. Elles ont été restaurées depuis la sauvegarde de début de session ou depuis git ; les captures du jour sont dans `evidence/p7_playwright/overwritten_docs_20261204/`. Les deux rapports du test de chaîne ont été déplacés dans `evidence/p8_chain/`.
