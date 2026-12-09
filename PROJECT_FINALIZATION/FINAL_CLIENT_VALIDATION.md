# Validation du parcours client — 8 déc. 2026

Comptes : `yasmine@residia.demo` (client concerné) et `mehdi@residia.demo` (client non concerné). Pile isolée 8081/8001.

| Point de recette (§18) | Statut | Preuve |
|---|---|---|
| Connexion | VALIDÉ | `client-crash-probe` (bureau et mobile), `application.spec.ts` client |
| Menu | VALIDÉ | Exactement : Mes biens, Inspections, Interventions, Notifications, Mon profil (`hub-workflow.spec.ts`) |
| Consultation de ses biens | VALIDÉ | Cartes : référence, caractéristiques, dernière inspection, prochaine intervention |
| Consultation de ses inspections | VALIDÉ | Inspections publiées qui concernent ses logements uniquement ; filtres limités à ses valeurs |
| Photos visibles | VALIDÉ | Seulement les photos **validées** et associées avec certitude à **son** logement : 1 photo sur 3 dans le scénario (`BL_A13_I001.jpg`) |
| Téléchargement de ses rapports | VALIDÉ | Copie PDF personnelle : son logement seulement ; l'anomalie de façade `BL_F04…` est absente de sa copie |
| Consultation de ses interventions | VALIDÉ | Liste et détail ; les instructions internes et la liste des techniciens ne sont pas affichées au client |
| Acceptation d'un rendez-vous | VALIDÉ | Statut « Planifiée » après acceptation |
| Demande de report | VALIDÉ | Motif obligatoire (3 caractères minimum), créneau souhaité facultatif ; le rendez-vous n'est **pas** déplacé (créneau du 11/12 à 09:00 conservé jusqu'à la reprogrammation) |
| Réception d'un nouveau créneau | VALIDÉ | Notification « slot_changed » ; nouvelle réponse attendue sur le nouveau créneau |
| Notifications | VALIDÉ | Compteur de non-lues dans le menu, marquer une ou toutes comme lues (`forms-notifications.spec.ts`, Vitest) |
| Profil | VALIDÉ | `/app/profil` (audit des pages du rôle client) |
| Refus d'accès aux autres clients | VALIDÉ | 404 sur l'inspection, le rapport, la photo, l'intervention et la réponse d'un autre client ; `/app/clients`, `/app/reports` et `/app/audit` redirigent vers `/app` |

Limite : un client ne voit aucune photo tant que l'administrateur n'a pas validé les photos de son logement et confirmé leur association (`../REMAINING_ISSUES.md`).
