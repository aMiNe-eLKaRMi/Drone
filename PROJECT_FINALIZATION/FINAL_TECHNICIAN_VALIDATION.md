# Validation du parcours technicien — 8 déc. 2026

Comptes : `amine@residia.demo`, `nora@residia.demo`. Pile isolée 8081/8001.

| Point de recette (§18) | Statut | Preuve |
|---|---|---|
| Connexion | VALIDÉ | `role-inspections-probe`, `audit-all-pages` technicien |
| Menu | VALIDÉ | Exactement : Tableau de bord, Mes interventions, Notifications, Mon profil |
| Statistiques du tableau de bord | VALIDÉ | Total, terminées, en cours, en retard, annulées, planifiées ou en attente ; calculées par `/hub/technician/stats` à partir des affectations réelles |
| Diagramme circulaire | VALIDÉ | Catégories exclusives : une intervention en retard n'est comptée qu'en « En retard ». Couleurs : vert terminée, bleu en cours, orange planifiée ou en attente, rouge retard, gris annulée. Légende en tableau avec nombres et pourcentages ; la somme est égale au total (`hub-workflow.spec.ts`) |
| Actualisation après finalisation | VALIDÉ | Terminées 1 → 2, puis 2 → 3 lors du second passage du scénario |
| Consultation de ses interventions | VALIDÉ | Liste filtrée sur ses affectations ; onglets En cours et à venir, En retard, Terminées, Annulées, Toutes |
| Techniciens associés | VALIDÉ | Le détail liste les autres techniciens de l'intervention |
| Démarrage | VALIDÉ | Seulement depuis « Planifiée » (créneau accepté par tous les clients concernés) |
| Finalisation | VALIDÉ | « Terminée » ; client et administrateurs notifiés ; jamais « en retard » ensuite |
| Annulation avec motif obligatoire | VALIDÉ | Vide → 422, moins de 5 caractères → 422, bouton désactivé dans l'interface ; motif enregistré dans l'historique ; client et administrateur notifiés |
| Modifications incohérentes ou concurrentes | VALIDÉ | Verrou `lock_version` : une version périmée renvoie 409 ; aucune transition depuis « Terminée » ou « Annulée » (409) |
| Pas de modification du rendez-vous | VALIDÉ | `POST /reschedule` par un technicien renvoie 403 |
| Notifications | VALIDÉ | Affectation, nouveau créneau, annulation |
| Refus d'accès aux interventions non affectées | VALIDÉ | 404 en API, absentes de la liste ; détail d'inspection interdit (404) ; `/app/inspections` redirige vers `/app` |
