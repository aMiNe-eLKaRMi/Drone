# Matrice de validation finale — 8 déc. 2026

Légende : **VALIDÉ** (preuve exécutée aujourd'hui ou campagne terminée), **PARTIEL** (validé avec une limite écrite), **BLOQUÉ** (impossible sans décision ou ressource du propriétaire).

| # | Exigence | Statut | Preuve |
|---|---|---|---|
| 1 | Campagne de référence 1 628 points conservée (63/86/72/0/64 ; 271 avec défaut / 1 357 sans ; 0 à examiner ; 14 multi) | VALIDÉ | `image_defects.json` inchangé hors les 11 classifications humaines ; GLOBAL_REFERENCE_CAMPAIGN_REPORT |
| 2 | 11 classifications humaines intégrées avec historique | VALIDÉ | `annotations.jsonl` (1 633 lignes d'origine intactes + 11), `human_review` ; tests 13/13 + 4/4 |
| 3 | Vol court (appartement, 3 points) | VALIDÉ | `7ececca4` : H à 4,3 cm, désarmé, vidéo |
| 4 | Inspection d'appartement | VALIDÉ | idem, 3/3 `reference_not_found` → à examiner |
| 5 | Inspection de bâtiment, plusieurs sorties | VALIDÉ | `cf438240` B12 : 112/112, 2 sorties, H à 0,8 cm et 3,6 cm |
| 6 | Inspection de façades | VALIDÉ | B12 couvre ses 4 façades (pas de périmètre « façade » isolé dans le planificateur) |
| 7 | Chaîne drone : décollage, navigation, évitement, photos, vidéo, carte, batterie, retour, H, contact, désarmement, import | VALIDÉ | FINAL_SIMULATION_RESULTS § 1 |
| 8 | Incident sortie 13 : cause et correction sans désactiver de protection | PARTIEL | Cause trouvée (voxels en direct, échappement statique seul) ; `live_voxel_escape` 6/6 tests ; **pas encore déclenché en vol** |
| 9 | Ancienne erreur sur une mission terminée | VALIDÉ | Prod : 0 mission `finished` avec erreur sur 30 ; campagne : 4 incidents en historique |
| 10 | Faux libellés EMERGENCY / ABORT_LANDED | VALIDÉ | En vol : `BATTERY_RETURN_LANDED` (B12 s1) ; « abort ignored, stays MISSION_COMPLETE » (B12 s2) |
| 11 | Fournisseur de référence : 81,3 % de correspondance sur B12, seuils inchangés | VALIDÉ | REFERENCE_DEFECT_PROVIDER_REPORT § 8 |
| 12 | Cas du fournisseur (renommé, cadrage, position, orientation, environnement, métadonnées, indisponible, import répété, redémarrage, reprise) | VALIDÉ | Tests backend ; reprise et redémarrage ajoutés ; persistance réelle après redémarrage de l'API et de PG |
| 13 | Corrosion | PARTIEL | Fixtures de test uniquement ; 0 cas réel (0/1 628), rien de fabriqué |
| 14 | Aucun appel YOLO ou Groq, aucun doublon | VALIDÉ | 0 requête, 0 jeton ; 112 tâches = 112 clés ; 0 anomalie en double |
| 15 | Vidéos : fichier, HTTP, Chromium | VALIDÉ | FINAL_VIDEO_VALIDATION (3/3 Playwright, 206, ffprobe, faststart) |
| 16 | Playwright : toutes les pages × 3 rôles × 3 largeurs | VALIDÉ | 24 pages × 3 largeurs, 0 problème (`test-results/evidence/final_audit_20261208`) |
| 17 | Parcours métier E2E | VALIDÉ | 13 tests Playwright métier + chaîne de référence (28 étapes) sur données B12 réelles |
| 18 | Persistance PostgreSQL après redémarrage | VALIDÉ | API + PG redémarrés : anomalie, rapport v2, intervention, tâches intacts |
| 19 | Suites de tests | VALIDÉ | Backend 130 + 1 ignoré (exige une base `residia_test`) ; frontend tsc + vitest 33/33 ; simulateur 551 + 1 ignoré (réussi depuis l'hôte) |
| 20 | GPU | PARTIEL | Rendu logiciel conservé : fuite GPU WSL mesurée (ISS-02) ; RAM stable en vol |
| 21 | Sécurité | VALIDÉ | FINAL_SECURITY_REPORT ; 2 corrections (mot de passe en clair, venv dans l'image) |
| 22 | Sauvegarde, SHA-256, restauration | PARTIEL | Restauration testée ; copie sur `C:`, **même disque physique** |
| 23 | SonarQube | PARTIEL | Quality Gates PASSED ; bugs 42 → 31, vulnérabilités 3 → 2 ; couverture du simulateur non mesurée |
| 24 | Déploiement local prod | VALIDÉ | FINAL_DEPLOYMENT_REPORT |
| 25 | Mot de passe PostgreSQL de prod (A-18) | BLOQUÉ | Changement coordonné non autorisé |
| 26 | Commit / push | En attente | Autorisation du propriétaire requise |

## Refonte web — 8 déc. 2026 (soir)

Détail : `FINAL_WEB_REDESIGN_REPORT.md`. Preuves : `evidence/web_redesign_20261208/`.

| # | Exigence (mission « refonte ») | Statut | Preuve |
|---|---|---|---|
| W1 | Sauvegardes avant migration (prod, e2e, sources, images) | VALIDÉ | `backups/20261208_web_redesign/` + SHA256SUMS ; dump de prod refait juste avant le déploiement |
| W2 | Migration `gg0108` reproductible et réversible | VALIDÉ | Copie de prod restaurée : upgrade → downgrade → upgrade, compteurs identiques |
| W3 | Nommage métier des photos (§2) | VALIDÉ | `BA_A01_I001.jpg` / `BA_F01_E02_I001.jpg` ; renommage à la correction ; fichier, SHA-256 et JSON intacts |
| W4 | Filtres dynamiques interdépendants (§3) | VALIDÉ | `hub-workflow.spec.ts`, test backend des facettes |
| W5 | Une inspection par mission, titres, couverture, tri (§4) | VALIDÉ | 141 inspections métier ; `cf0c7449` : 17 sorties, 1 628/1 628 points |
| W6 | « Planifier une inspection » retiré (§5) | VALIDÉ | `hub-workflow.spec.ts` |
| W7 | Photos et vidéos par sortie (§6) | VALIDÉ | Section Vidéos ; tests backend et Vitest |
| W8 | « Zone » retirée de l'interface et du PDF (§7) | VALIDÉ | Menu, formulaires, fiches, PDF ; données conservées (WR-08) |
| W9 | Galeries, validation, historique, validation groupée sûre (§8) | VALIDÉ | Scénario 31/31 ; Vitest (la validation groupée ne confirme jamais d'anomalie) |
| W10 | PDF provisoire, aperçu, publication versionnée, copie client (§9) | VALIDÉ | `FINAL_PDF_VALIDATION.md` |
| W11 | Pages IA et anomalies retirées, redirections ; YOLO et Groq désactivés (§10) | VALIDÉ | Redirections testées ; `AI_ANALYSIS_ENABLED=false`, fournisseur `reference` |
| W12 | Appartements associés à un client (§11) | VALIDÉ | Test backend et Vitest |
| W13 | Flux d'intervention complet (§12) | VALIDÉ | `FINAL_INTERVENTION_WORKFLOW_REPORT.md` |
| W14 | Espace client (§13) | VALIDÉ | `FINAL_CLIENT_VALIDATION.md` |
| W15 | Espace technicien et diagramme (§14) | VALIDÉ | `FINAL_TECHNICIAN_VALIDATION.md` |
| W16 | Design et responsive à 5 résolutions (§15) | VALIDÉ | `FINAL_UI_UX_REPORT.md` ; 45 captures, 0 débordement |
| W17 | Permissions côté serveur, URL directes (§16) | VALIDÉ | 44/44 (`security/results.json`) |
| W18 | Scénario complet obligatoire (§18) | VALIDÉ | 31/31 deux fois (inspections 367 et 373) |
| W19 | Annulation avec motif (§18) | VALIDÉ | 12/12 |
| W20 | Persistance après redémarrage (§18) | VALIDÉ | État identique avant et après le redémarrage |
| W21 | Suites : pytest, Vitest, tsc, ESLint, build, Playwright (§19) | VALIDÉ | 143 + 1 ignoré ; 50/50 ; 0 erreur ; 0 erreur ; OK ; 21 réussis + 6 ignorés motivés |
| W22 | SonarQube (§20) | PARTIEL | Voir `FINAL_SONARQUBE_AUDIT.md` (couverture du simulateur, WR-04) |
| W23 | Déploiement en production locale (§21) | VALIDÉ | 8080/8000, `gg0108`, vérifications finales sans données fictives |
| W24 | Aucune simulation, aucune suppression, aucun commit | VALIDÉ | Aucune commande de vol ; pièces jointes 6 528 avant et après ; aucun commit ni push |
