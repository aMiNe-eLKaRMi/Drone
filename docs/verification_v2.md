# Vérification Résidia V2 — 2 novembre 2026

## Résultats observés

| Contrôle | Résultat |
| --- | --- |
| TypeScript et compilation Vite de production | `npm run build` réussi |
| Migration et suite API sur SQLite temporaire | **36 tests réussis**, 8,62 s au dernier passage |
| Même suite sur PostgreSQL 17, base isolée `residia_test` | **36 tests réussis**, 11,22 s au dernier passage |
| Concordance du modèle avec PostgreSQL | `alembic check` : aucune nouvelle opération détectée |
| Chrome avec l’application et PostgreSQL réels | **7 parcours réussis**, 21,2 s au dernier passage |
| Signalement mobile | 390 × 844, bien prérempli, validation sans perte, photo, envoi unique et absence de débordement horizontal |
| Restauration d’une sauvegarde V1, puis migration V2 | Réussie sur `residia-restore-v2-verified`, puis répétée avec la sauvegarde fraîche sur `residia-restore-release-v2` |
| Restauration d’une base V2 avec fichiers réels | **29 tables et 14 fichiers**, nombres de lignes identiques et SHA-256 de chaque fichier identique, services sains |
| Instance principale sur 8080 | API `2.0.0`, migration `7f007663d731`, 29 tables, toutes les lignes historiques conservées et trois services sains |
| Rapport de présentation historique | PDF de 23 pages régénéré avec mention explicite d’archive V1 et renvoi aux règles V2 |

Les tests API utilisent une base temporaire ou `residia_test`, jamais la base principale. Les parcours Chrome utilisent `residia-e2e`, ports 8081/8001, et ses propres volumes. Les restaurations utilisent des projets et volumes distincts, avec SMTP et seed désactivés. Les instances de test et de restauration ont été arrêtées après contrôle ; leurs volumes sont conservés. L’application principale reste accessible sur http://localhost:8080. Aucune livraison réelle d’email n’a été annoncée.

## Scénarios API

Les 17 scénarios V1 de `backend/tests/test_workflows.py` sont conservés et adaptés à la validation avant publication et à l’absence de résolution automatique. Ils continuent de vérifier les achats, invitations et mots de passe, les sessions, la confidentialité entre clients, les fichiers privés, les transferts, la recherche, la pagination, les contraintes et la persistance.

Les 19 scénarios de `backend/tests/test_business_v2.py` vérifient :

1. Lecture et saisie d’une inspection par son technicien, refus pour un autre technicien et un client avant publication, proposition d’une anomalie commune sans appartement directement affecté, soumission, demande de corrections, approbation puis publication administrative.
2. Clôture des travaux sans résolution automatique, demande de confirmation et réponse du client.
3. Décision administrative après le délai de sept jours, avec motif, auteur et date ; refus de l’anticipation sans dérogation explicite.
4. Visite de contrôle obligatoire, terminée et approuvée avant résolution.
5. Reprise motivée avec photo, protection contre les doublons, refus de lecture par un autre client, rejet motivé et conservation de l’intervention initiale.
6. Signalement d’une zone commune privé au client, distinct d’un dossier de communication commun ; clé d’envoi empêchant un doublon.
7. Proposition de créneau, confirmation client, chevauchement de technicien, report motivé, annulation et conservation des décisions ; exclusion des rendez-vous passés du prochain rendez-vous et présence des travaux sans créneau dans la liste à planifier.
8. Attente refusée sans explication, responsable, action et relance ; reprise motivée et retrait des anciennes consignes du suivi courant, avec conservation de l’historique.
9. Notes internes et fichiers associés absents des réponses et notifications client, téléchargement interdit et exclusion du PDF.
10. Modification de priorité refusée sans justification, avec historique interne conservé.
11. Deux versions de rapport avec contenu figé, maintien d’une photo après suppression de l’original, retrait des accès de l’ancien propriétaire et absence d’héritage de la version par le nouvel acquéreur.
12. Adresse structurée, rejet des coordonnées invalides ou incomplètes et stabilité de la référence d’une zone renommée.
13. Retour individuel sur une anomalie commune : une confirmation ne résout pas le problème pour tous ; le motif privé d’un autre client n’est pas exposé ; le responsable technique désigné peut consulter le dossier affecté.
14. Correspondance entre compteurs du centre d’actions et listes filtrées ; inspections du technicien.
15. Échec SMTP simulé, code d’erreur sans contenu privé, lien chiffré, reprise simulée réussie et liste réservée à l’administration.
16. Reprise acceptée donnant lieu à une nouvelle intervention ; refus d’un doublon en changeant de point d’entrée entre problème et intervention ; statuts historiques inchangés.
17. Refus de nouveaux travaux sur une reprise devenue inaccessible après transfert de propriété.
18. Erreur serveur inattendue : référence générique et absence du message privé de l’exception dans les journaux.
19. Rendez-vous du jour calculés selon le fuseau Casablanca, avec passage de minuit UTC et prise en compte des règles IANA, sans décalage fixe supposé.

Les tests de concurrence simultanée ne constituent pas une campagne de charge : les transactions et verrouillages PostgreSQL sont utilisés, mais aucune mesure de performance sous forte charge n’est revendiquée.

## Parcours Chrome

Les tests Playwright utilisent Chrome installé sur la machine et le serveur réel, sans simulation de réponses métier.

| Parcours | Points vérifiés |
| --- | --- |
| Administration du patrimoine | Dix-sept pages, création/modification/suppression d’une résidence et absence d’erreur JavaScript pendant la visite |
| Achat jusqu’aux travaux | Achat, invitation, activation à usage unique, connexion client, signalement avec photo, réponse, affectation, compte rendu technicien, clôture et demande de confirmation distincte |
| Consultation mobile | Biens privés, filtres, menu, téléchargement PDF et inspection non publiée absente |
| Publication manuelle | Création d’inspection et d’anomalie, zone, appartements affectés et destinataires distincts, soumission, approbation et PDF client |
| Inspection technicien commune | Saisie de visite, anomalie sans appartement affecté, photo, soumission, impossibilité de publication directe, validation administrative puis consultation par le client destinataire |
| Attente, rendez-vous, notes et reprise | Attente avec responsable client, reprise motivée, proposition et confirmation, note et fichier internes invisibles au client, reprise client avec photo et rejet motivé |
| Signalement mobile complet | Bien prérempli depuis sa fiche, description trop courte conservée, correction, photo, vérification et un seul dossier créé |

Ces essais ont permis de corriger les libellés accessibles des sélecteurs et un problème d’ouverture des formulaires avant réception du catalogue des collaborateurs. Les actions qui nécessitent ces options restent désactivées pendant leur chargement.

## Restaurations réellement exercées

La première sauvegarde V1 contenait 21 tables et aucun fichier. La restauration vérifie les nombres de lignes exacts avant migration, puis leur conservation après migration vers les 29 tables V2. Les identifiants et associations historiques restent présents ; les nouvelles tables reçoivent leurs données de reprise. Un premier essai avait révélé un ordre incorrect entre l’ajout d’une colonne et la création d’une contrainte PostgreSQL ; la migration a été corrigée et les essais suivants ont réussi sur des cibles neuves.

Une seconde sauvegarde provient des parcours navigateur V2 : 29 tables et 14 fichiers privés réellement téléversés. Sa restauration sur `residia-restore-files-v2` a conservé exactement tous les nombres de lignes et les empreintes individuelles des fichiers, avec API et serveur web sains. Cet essai couvre les fichiers V2 ; la source V1 initiale était vide de pièces jointes.

Une nouvelle sauvegarde principale a été réalisée immédiatement avant sa mise à jour. La migration `7f007663d731` a été appliquée sur l’instance locale principale, avec contrôles de santé réussis. Le guide [exploitation.md](exploitation.md) fournit les commandes reproductibles, les contrôles, la conservation séparée de la clé et la procédure de retour à V1. Les sauvegardes durables locales sont conservées dans `backups/avant-v2-20261102/` et `backups/essai-fichiers-v2-20261102/`, avec une archive du code V1 dans le même dossier parent. Leurs empreintes ont été revérifiées après copie. Le contrôle de livraison de la base principale est conservé dans `backups/avant-v2-20261102/release-check.json`. Le dossier est exclu du dépôt et restreint en accès local ; il ne remplace pas une copie hors machine. Les copies créées dans `/private/tmp` servent aux essais et ne constituent pas une politique de rétention.

## Limites constatées

- La livraison vers un SMTP externe n’a pas été testée. Le succès de la reprise en test repose sur un serveur simulé ; la commande de reprise existe, sans worker permanent installé.
- Les essais navigateur portent sur Chrome. Pas de campagne Safari/Firefox, de test de charge ni d’essai sur téléphone physique.
- Les versions de rapports sont des instantanés applicatifs non signés. Les anciennes versions V1 sont figées lors de la migration ; leur contenu original exact ne peut pas être reconstitué en l’absence d’archives antérieures.
- Les sauvegardes et restaurations sont vérifiées localement ; ordonnanceur, rétention, chiffrement et copie hors machine restent à configurer pour une exploitation réelle.
- La suite signale une dépréciation Starlette liée à `httpx` dans `TestClient`. Les 36 tests réussissent malgré cet avertissement.
- Les données et comptes restent ceux d’un environnement de démonstration local. Aucun déploiement public, carte, drone ou traitement IA n’a été réalisé.
