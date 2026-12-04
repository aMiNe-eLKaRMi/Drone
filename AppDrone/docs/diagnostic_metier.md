# Diagnostic des parcours Résidia — 2 novembre 2026

Cette revue porte sur le code existant, les autorisations et les tests V1. Les sources ont été conservées dans une archive locale avant modification ; la base Docker existante reste la référence à préserver.

| Demande | Existant constaté | Correction ou ajout nécessaire | Fichiers principaux |
| --- | --- | --- | --- |
| Inspection par le technicien | Responsable assignable, mais lectures et écritures réservées à l’admin | Accès par affectation, saisie, soumission, validation distincte de la réalisation et publication admin | access.py, api.py, models.py, DetailPage.tsx |
| Résolution | Clôture de la dernière intervention résout automatiquement le problème | Supprimer cette déduction, conserver une décision explicite et les retours client ; visite de contrôle | services.py, modèles métier, interface de dossier |
| Reprise | Reprise administrative d’une intervention terminée seulement | Demande client distincte et motivée, photo, examen et prévention des doublons | nouveaux modèles et routes métier |
| Parties communes | Localisation libre et anomalies obligatoirement rattachées à un appartement | Zones réutilisables ; séparation lieu, appartements affectés et destinataires | models.py, schemas.py, access.py, formulaires |
| Localisation future | Adresse libre et étage | Adresse structurée, références stables, coordonnées facultatives validées, sans carte | modèles et formulaires de patrimoine |
| Gravité / priorité | Deux champs, mais recopie automatique côté interface | Choix indépendant et justification des changements de priorité | EntityForm.tsx, DetailPage.tsx, api.py |
| Planification | Une date et un technicien | Créneau, échéance distincte, proposition/confirmation, reports motivés et conflits | modèle Intervention, services, interface |
| Attente | Statut sans explication obligatoire | Motif, responsable, prochaine action et relance | progression et dossiers |
| Notes internes | Commentaires tous visibles dans le dossier autorisé | Visibilité explicite, restrictions sur commentaires, fichiers, notifications et PDF | Comment, Attachment, access.py, presentation.py, reports.py |
| Tableaux de bord | Indicateurs globaux calculés en base | Files d’actions et prochains rendez-vous propres à chaque rôle | api.py, Dashboard.tsx |
| Signalement mobile | Formulaire unique ; photos après création | Parcours court, brouillon conservé, préremplissage et identifiant d’envoi | nouveau parcours et formulaire client |
| Rapports versionnés | Un rapport par inspection ; PDF recalculé depuis les données courantes | Publications immuables avec destinataires, données et copies privées des photos | Report, reports.py, migration |
| Exploitation | Volumes persistants, envoi SMTP synchrone sans reprise | Sauvegarde/restauration essayée sur une instance séparée, file email avec erreurs et reprise | scripts d’exploitation, file email |
| Évolutions futures | Champs de provenance manuelle | Documenter incidents regroupés, équipements, carte et prototype ; aucune intégration dans cette phase | documentation |
| Livraison | 17 scénarios API et 4 parcours Chrome consignés pour V1 | Migrer sans perte, adapter les tests aux nouvelles règles et vérifier les parcours | migrations, tests API et navigateur |

Les contrôles de propriété courante, les invitations à usage unique, le hachage des mots de passe, les contraintes d’unicité et le service de fichiers privés sont conservés et étendus.
