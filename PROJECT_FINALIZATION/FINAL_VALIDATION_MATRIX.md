# Matrice de validation finale (4 déc. 2026)

Statuts : VALIDÉ · PARTIELLEMENT VALIDÉ · NON VALIDÉ · BLOQUÉ · HORS PÉRIMÈTRE — PROJET IA INDÉPENDANT.

| # | Exigence | Statut | Preuve principale |
|---|---|---|---|
| P1.1 | ISS-64 : cause, correction, preuve sous charge et perte réelle | **VALIDÉ** | `evidence/iss64_flight` : nominal, stress (10 processus + 14 gels), `pose_loss` (protection déclenchée) |
| P1.2 | Fiabilité du démarrage (série) | **PARTIELLEMENT VALIDÉ** | Sans GZ_IP : 2 échecs / 14. Avec GZ_IP : 42/42 démarrages + 12/12 (ISS-72 corrigé), soit 54/54 ; durée 137–178 s. Les 50 cycles d'une seule série ne sont pas atteints (série arrêtée au 42e, sur blocage à l'arrêt). Fisher p ≈ 0,06 |
| P1.3 | Interruptions : WSL, PX4, MAVROS, caméra, exécuteur, concurrence, refus, arrêt, reprise, hors H, session conservée, ressources | **VALIDÉ** (rapport 15 + ce jour) | Rapport 15 ; aujourd'hui : `pose_loss`, ISS-72 (atterrissage figé), ISS-69 (PX4 au démarrage) |
| P1.3b | Redémarrage de Docker Desktop pendant une mission | **NON VALIDÉ** | Non tenté : un redémarrage brutal est interdit. Démarrage tardif de Docker traité (ISS-67) |
| P2 | Usages de la vérité terrain : contrôle, évaluation, affichage | **VALIDÉ** (inventaire) | `FINAL_NAVIGATION_VALIDATION.md` |
| P3 | VO reçue et utilisée par EKF2 ; comparaison des 3 profils | **PARTIELLEMENT VALIDÉ** | `cs_ev_vel=1`, 1 418 et 1 356 échantillons ; ATE/RPE pour 2 vols par profil ; aucun gain démontré ; vitesse seule |
| P4 | Cartographie 3D sur plusieurs secteurs | **PARTIELLEMENT VALIDÉ** | 7 cartes : 47–74 % des voxels à ≤ 0,2 m de la référence ; complétude par façade et modèle texturé non faits |
| P5 | Couverture : points ≠ surface | **VALIDÉ** | 1 628/1 628 points ; surface ≤ 92,0 % (borne haute, sans occultation) |
| P6 | Batterie, retour, atterrissage | **VALIDÉ** (antérieur) | B01 (retour sur réserve, H 0,05 m) ; campagne 3348e5b1, 6 retours |
| P7 | AppDrone, 3 rôles, bureau, tablette, mobile | **VALIDÉ** | Audit 69 pages sur 8081 et 8080, 0 problème ; ux-tour 8/8 ; ISS-73 corrigé |
| P8 | Chaîne réelle de bout en bout | **VALIDÉ** | `FINAL_END_TO_END_VALIDATION.md` |
| P9 | Sécurité, performances, UI 3D, `audit_logs` | **PARTIELLEMENT VALIDÉ** | Dépendances de l'image simulateur vulnérables, non mises à jour ; le reste est validé (`FINAL_SECURITY_AND_PERFORMANCE.md`) |
| P10 | Suites de tests | **VALIDÉ** | Simulateur 513 + ROS 75 + 1 test croisé (justifié et exécuté à part) ; backend 85 (SQLite, le test PostgreSQL passe sur la pile isolée) ; Vitest 13 ; Playwright ciblés réussis |
| P11 | Déploiement local : isolé, puis 8080/8000 | **VALIDÉ** | `FINAL_DEPLOYMENT_REPORT.md` |
| §24 | SonarQube : analyses, corrections, Quality Gate | **BLOQUÉ** | `SONAR_TOKEN` absent de la session |
| IA | Entraînement, fine-tuning, jeux de données, annotation | **HORS PÉRIMÈTRE — PROJET IA INDÉPENDANT** | Intégration et remplaçabilité : `AI_MODEL_INTEGRATION_HANDOVER.md`. Modèle actuel non validé scientifiquement (ISS-56) |

## Tests ignorés
| Test | Raison | Exécution |
|---|---|---|
| `test_attribution_copies_agree` (simulateur) | lit le code d'AppDrone, absent du conteneur | exécuté avec le fichier fourni : réussi |
| `test_simulator.py:698` (backend) | concurrence réelle, exige PostgreSQL | réussi sur PostgreSQL isolé (83/83) |
| `saada-yolo-review-chain` sans identifiants | demande `CHAIN_ANOMALY_ID` et `CHAIN_INSPECTION_ID` | exécuté avec 61/75 : réussi |
