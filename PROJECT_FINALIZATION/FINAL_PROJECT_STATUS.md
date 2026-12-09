# État final du projet drone — 8 décembre 2026

> **Mise à jour du 8 déc. 2026, soir — refonte web.**
> - L'application web a été refondue et déployée en local (8080/8000, migration `gg0108`). Voir `FINAL_WEB_REDESIGN_REPORT.md`.
> - Ce qui change :
>   - une inspection par mission, nommage métier des photos, filtres interdépendants ;
>   - trois galeries de validation et un PDF provisoire puis versionné ;
>   - flux d'intervention avec plusieurs techniciens, acceptation et report par le client ;
>   - espaces client et technicien dédiés ; pages IA et Anomalies retirées ; « Zone » retirée.
> - Tests : pytest 143, Vitest 50, Playwright 21 réussis et 6 ignorés avec motif, scénario 31/31, permissions 44/44.
> - SonarQube AppDrone PASSED (bugs 30).
> - Les sections ci-dessous décrivent l'état de 15 h ; leurs mentions des pages « Analyse intelligente » et « Anomalies » sont remplacées par cette refonte.


Ce rapport est le rapport principal. Les détails sont dans les rapports cités : ils ne sont pas recopiés ici.

## 1. Résumé du projet

**AppDrone (Résidia)** est une application web de gestion immobilière : résidences, logements, signalements, inspections, anomalies, rapports PDF, interventions, notifications. Elle a trois rôles : administrateur, client, technicien. Stack : FastAPI, React, PostgreSQL, Docker.

Elle pilote **Autonomous-Drone-Inspection**, un simulateur d'inspection de façades de la Résidence Saada (16 bâtiments). Il s'appuie sur PX4 SITL, Gazebo, ROS 2 Humble et MAVROS, avec cartographie OctoMap, évitement, gestion de la batterie, retour et atterrissage sur un H, enregistrement vidéo et import des photos dans l'application.

Les défauts visibles sur les photos sont proposés par un **fournisseur de référence local**. Il compare chaque nouvelle photo à 1 628 points permanents, examinés un à un pendant la campagne globale du 7–8 déc. (11 d'entre eux par la propriétaire). Les constats ne deviennent des anomalies qu'après validation humaine. **YOLO et Groq** sont conservés comme fournisseurs facultatifs, désactivés.

> Il s'agit d'un **système simulé**. Aucun essai sur drone réel n'a été fait : le projet n'est pas validé pour des inspections réelles.

## 2. Problèmes corrigés (phase finale, 8 déc.)

| Problème | Correction | Preuve |
|---|---|---|
| Sortie 13 posée à 80,3 m du H | `live_voxel_escape` : sortie d'une intrusion peu profonde de voxels en direct, sans réduire aucune marge | 6 tests ; FINAL_SIMULATION_RESULTS § 4 |
| Ancien message d'erreur sur une mission terminée | Erreur active seulement en échec ; `incidents` affichés comme historique | Prod : 0 mission `finished` avec erreur |
| Faux `EMERGENCY` en fin de sortie batterie | Phases `BATTERY_RETURN_LANDED` / `INCOMPLETE` / `LANDED_OUTSIDE_H` / `EMERGENCY` | En vol (B12, sortie 1) |
| `ABORT_LANDED` après un succès | Abandon ignoré après un atterrissage terminal confirmé | En vol (B12, sortie 2) |
| Test « comparer puis écrire » cassé depuis A-04 | Motif d'échec écrit dans une seconde requête, seulement si la première a gagné | Simulateur : 551 tests OK |
| Inspection de référence titrée « Analyse IA » et citant Groq | Titre et texte propres à la référence | Test + PDF |
| Venv de développement (211 Mo) dans l'image de prod | `.dockerignore` | Image : 697 → 410 Mo |
| Mot de passe en clair dans un script | Lu dans l'environnement | SonarQube S2068 fermé |
| 10 boutons sans `type`, une condition à deux branches identiques | Explicités | SonarQube : 42 → 31 bugs |
| `sonar_scan.sh` sans jeton | Lecture du fichier de jeton, sans affichage | Analyses faites |
| Photos de référence absentes des sauvegardes | Jeu final complet, avec restauration testée | FINAL_BACKUP_REPORT |
| 11 photos `needs_review` | Classées par la propriétaire, historique conservé | REFERENCE_DEFECT_PROVIDER_REPORT |

## 3. Problèmes non résolus

Voir `REMAINING_ISSUES.md` (section « État au 8 décembre »). Points principaux :
- la correction de la sortie 13 n'a pas encore été **déclenchée en vol** ;
- la couverture du simulateur n'est pas mesurée dans SonarQube ;
- aucune sauvegarde hors du disque C: ;
- mot de passe PostgreSQL de prod inchangé (BLOQUÉ) ;
- 29 alertes TypeScript mineures ;
- image web en root.

## 4. État de chaque fonctionnalité

| Fonctionnalité | État |
|---|---|
| Connexion, sessions, limitation des essais, CSP | Opérationnel (Playwright) |
| Résidences, logements, comptes, achat / activation | Opérationnel |
| Signalement avec photo → intervention → clôture | Opérationnel |
| Inspection manuelle, anomalies, PDF, publication, versions | Opérationnel |
| Rendez-vous, notes privées, reprise client, notifications | Opérationnel |
| Missions drone : plan, lancement, suivi 3D, arrêt, reprise multi-sorties | Opérationnel (simulation) |
| Photos, galerie, vidéo (lecture, déplacement, plein écran, téléchargement) | Opérationnel |
| Cartographie OctoMap et trajectoires | Opérationnel |
| Correspondance de référence, validation humaine → anomalie | Opérationnel |
| Fournisseurs YOLO et Groq | Conservés, désactivés (modèles présents : 2 fichiers `.pt`, 37 Mo) |
| Rendu GPU de Gazebo | Désactivé (fuite WSL) ; rendu logiciel |

## 5. Résultats des simulations

Voir `FINAL_SIMULATION_RESULTS.md` :
- appartement : 3/3 points, H à 4,3 cm ;
- bâtiment B12 : 112/112 points en 2 sorties, H à 0,8 et 3,6 cm, reprise automatique après le retour batterie ;
- campagne globale : 1 628/1 628 points en 17 sorties (non relancée).

Chaque sortie de validation s'est terminée désarmée, avec vidéo et import.

## 6. Taux de correspondance du JSON

Sur un **nouveau vol** de B12, avec les seuils inchangés (1 m, 15°, 0,70) :
- **91/112 = 81,3 %** des photos reconnues ;
- 21/21 points avec défaut reconnus avec leurs classes (fissure 5, fuite 10, gonflement 4, décollement 4, dont 2 photos multi-défauts) ;
- 21 points sans défaut non reconnus, marqués « à examiner ».

Les points d'appartement hors grille donnent 3/3 « référence introuvable ». **Ce taux mesure la reconnaissance du point de vue, pas une précision d'IA.** Détails : REFERENCE_DEFECT_PROVIDER_REPORT § 8.

## 7. Résultats des tests

| Suite | Résultat |
|---|---|
| Backend (pytest) | 130 réussis, 1 ignoré (exige une base PostgreSQL `residia_test`) |
| Frontend | `tsc` sans erreur ; vitest 33/33 |
| Simulateur (`uas_sim`, ROS) | 551 réussis, 1 ignoré (réussi depuis l'hôte) |
| Playwright 8081 | Audit 3 rôles : 0 problème ; 13 parcours métier ; vidéo 3/3 |
| Playwright 8080 | Audit 3 rôles : 72 vues, 0 problème |
| Chaîne de référence (API) | 28 étapes réussies, persistance après redémarrage |

Aucun test existant n'a été modifié ni supprimé. Ajouts :
- `test_live_voxel_escape.py`, `test_end_of_sortie_labels.py` (simulateur) ;
- un test de reprise, un test d'origine humaine et 3 assertions (backend) ;
- `saada-video-playback.spec.ts` (Playwright).

## 8. SonarQube avant / après

Les deux Quality Gates sont **PASSED**.

| Projet | Bugs | Vulnérabilités | Hotspots | Couverture |
|---|---|---|---|---|
| AppDrone | 42 → 31 | 3 → 2 | 0 | 60,2 % |
| Simulateur | 0 | 2 | 0 | 0 % (non mesurée) |

Détails et revue des alertes : `FINAL_SONARQUBE_AUDIT.md`.

## 9. Sécurité

Application locale (127.0.0.1 seulement). Routes protégées par rôle, 403 vérifiés, secrets en mode 600 et hors du dépôt. `npm audit` : 0 vulnérabilité. Deux corrections faites aujourd'hui. Voir `FINAL_SECURITY_REPORT.md`.

## 10. Performances CPU, GPU, RAM et VRAM

Machine : RTX 4060 Laptop (8 Go de VRAM), 16 Go de RAM, WSL 2.

Pendant le vol B12 :
- RAM disponible stable, 5,0–5,3 Go ;
- swap < 50 Mo ;
- simulateur à 570–960 % CPU et 5,8 Go ;
- charge moyenne de 11 à 16 ;
- **GPU et VRAM non utilisés** : rendu logiciel conservé, car le rendu GPU de WSL fuit 339 Mo/min.

Au repos : 9,7 Go de RAM disponibles, GPU à 41 °C. Les températures du CPU ne sont pas mesurables sous WSL.

## 11. Sauvegardes

Le jeu final `backups/20261208_final` contient la base de prod, la base de test, le référentiel avec ses 1 628 photos, les pièces jointes et l'état des missions.
- SHA-256 contrôlés ;
- restauration testée ;
- copie sur `C:\Users\elkar\AppDroneBackups`. **Même disque physique** : elle ne protège pas contre un formatage.

À cela s'ajoutent une sauvegarde juste avant le déploiement et la sauvegarde quotidienne automatique. Voir `FINAL_BACKUP_REPORT.md`.

## 12. Preuves de validation

- `rosbags/full_inspection_20261208_{130607_26383,131904_51333,135253_103888}/` : journaux, `landing.log`, vidéos ;
- `PROJECT_FINALIZATION/evidence_resources_b12_20261208.log` ;
- `PROJECT_FINALIZATION/evidence/sonar/{final,after}_20261208_*` ;
- `AppDrone/frontend/test-results/evidence/{final_audit_20261208,final_audit_prod_20261208,final_video_20261208}/` ;
- base de test 8081 : missions `7ececca4` et `cf438240`, anomalie 267, rapport 15 (v2), intervention 19.

## 13. Liens locaux

- Application <http://localhost:8080> · API <http://localhost:8000/docs>
- Pile de validation <http://localhost:8081> / <http://localhost:8001>
- SonarQube <http://localhost:9000>
- Comptes : `~/.config/appdrone/prod_accounts.txt` (prod) ; `DEMO_PASSWORD` dans `e2e.env` (test)

## 14. Instructions de lancement

Voir `DEMONSTRATION_GUIDE.md` §§ 1–4, et le scénario de démonstration de 25 min au § 10.

## 15. Limites restantes

- Simulation uniquement.
- La référence ne couvre que la grille de la campagne et une seule version de l'environnement.
- Aucune corrosion réelle observée ; la classe n'est testée qu'avec des fixtures.
- La fiabilité du retour sur H est bonne sur les vols récents (3/3 sorties aujourd'hui ; 16/17 sorties de la campagne, la sortie 13 s'étant posée hors H), mais elle n'est pas démontrée statistiquement.
- Rendu logiciel lent : un bâtiment ≈ 45 min, la résidence ≈ 9 h.

## 16. Verdict final de préparation à la soutenance

**PRÊT pour une soutenance en simulation**, avec les limites ci-dessus énoncées clairement.

Les points suivants sont démontrés le jour même, avec preuves :
- chaîne complète drone → application ;
- vols récents posés sur le H ;
- vidéos lisibles ;
- correspondance de référence mesurée (81,3 %), sans fausse déclaration « sans défaut » ;
- parcours métier des trois rôles ;
- production déployée et recettée ;
- sauvegardes restaurables.

Ce qui n'est **pas** acquis :
- la correction de la sortie 13 en vol réel de simulation ;
- une sauvegarde hors du disque ;
- la couverture du simulateur ;
- toute validation sur drone réel.

Aucun commit ni push n'a été effectué : ils attendent l'autorisation de la propriétaire.
