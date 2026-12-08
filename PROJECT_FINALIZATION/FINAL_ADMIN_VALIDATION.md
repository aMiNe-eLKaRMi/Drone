# Validation du parcours administrateur — 8 déc. 2026

Pile isolée 8081/8001, données existantes, aucune simulation. Preuves : `evidence/web_redesign_20261208/` (`scenario/`, `scenario2/`, `security/`, `responsive/`).

| Point de recette (§18) | Statut | Preuve |
|---|---|---|
| Connexion | VALIDÉ | Toutes les sessions Playwright ; `session-security.spec.ts` 3/3 |
| Inventaire | VALIDÉ | `application.spec.ts` « toutes les pages » (résidences, bâtiments, appartements, achats…) ; `audit-all-pages` admin |
| Gestion des clients | VALIDÉ | Fiche client avec le panneau « Appartements associés » |
| Association de plusieurs appartements | VALIDÉ | Test backend `test_client_associations_and_properties` ; Vitest « admin edits the apartments… » : sélection multiple, propriétaires non retirables, aucun doublon |
| Liste des inspections | VALIDÉ | `/app/inspections` (section 03 Résultats) et `/app/inspections-terrain` : une carte par mission |
| Filtres dynamiques | VALIDÉ | `hub-workflow.spec.ts` (filtres dépendants et réinitialisation) ; `test_dynamic_filters_only_offer_available_values` |
| Nommage des photographies | VALIDÉ | `BL_F01_E03_I001.jpg` renommé `BL_A13_I001.jpg` après correction de l'association (scénario, contrôle 1) |
| Regroupement des sorties | VALIDÉ | 141 inspections métier en production ; `cf0c7449` = 17 sorties en une inspection ; `test_sorties_of_one_mission_form_one_inspection_and_missions_stay_distinct` |
| Lecture des vidéos | VALIDÉ | Section Vidéos : une vidéo par sortie, lecture, téléchargement. Une sortie sans vidéo l'indique explicitement |
| Validation des photographies | VALIDÉ | Scénario : 3/3 validées par la visionneuse ; barre de progression |
| Anomalie → normal | VALIDÉ | Scénario, contrôle « anomaly → normal » |
| Normal → anomalie | VALIDÉ | Scénario, contrôle « normal → anomaly » |
| Modification des types | VALIDÉ | Fissure, puis Fissure + Fuite (multi-type) |
| Historique (auteur, date) | VALIDÉ | Événements `photo_classification_events` (4 sur la photo 2 de l'inspection 367) |
| Génération PDF | VALIDÉ | Aperçu provisoire, puis « APERÇU AVANT PUBLICATION » une fois tout validé (`FINAL_PDF_VALIDATION.md`) |
| Publication du rapport | VALIDÉ | V1 publiée ; publication refusée (409) tant que des photos ne sont pas validées |
| Création d'une intervention | VALIDÉ | Assistant en 4 étapes depuis l'inspection |
| Affectation de plusieurs techniciens | VALIDÉ | Amine Idrissi et Nora Mansouri |
| Proposition de rendez-vous | VALIDÉ | Créneau futur obligatoire ; un client notifié une seule fois |
| Réception d'une demande de report | VALIDÉ | Notification `postpone_requested` reçue par l'administrateur ; motif et créneau souhaité visibles |
| Modification du rendez-vous | VALIDÉ | Nouveau créneau ; l'ancien et la réponse de report restent dans l'historique |
| Envoi des notifications | VALIDÉ | Clients concernés seulement ; techniciens affectés ; administrateurs pour les reports et les annulations |

Actions d'administration supplémentaires vérifiées : « Confirmer : aucune anomalie », « Laisser à examiner », validation groupée (jamais de confirmation automatique d'anomalie, bouton « Confirmer l'anomalie » désactivé sans type), correction de l'association.
