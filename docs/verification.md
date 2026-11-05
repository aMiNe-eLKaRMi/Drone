# Vérifications V1 réalisées le 1er novembre 2026

> Archive V1. Les résultats et règles actuels sont décrits dans [verification_v2.md](verification_v2.md).

## Résultats

| Vérification | Résultat observé |
| --- | --- |
| TypeScript et build Vite de production | Réussite, `npm run build` |
| API sur SQLite temporaire et migration Alembic | 17 tests réussis |
| Même suite sur PostgreSQL 17 dans Docker, base dédiée `residia_test` | 17 tests réussis en 7,26 s |
| Concordance du modèle et de la migration sur PostgreSQL | `alembic check` : aucune nouvelle opération détectée |
| Parcours Chrome sur une seconde instance Docker isolée | 4 tests réussis en 16,5 s |
| Recréation puis redémarrage des conteneurs de test | Appartement et fichier conservés, empreinte SHA-256 du fichier identique |
| Rendu mobile | Navigation vérifiée à 390 × 844, sans débordement horizontal du tableau de bord |
| Déploiement local Docker Compose | PostgreSQL, API et serveur web démarrés avec contrôles de santé |

La base de démonstration principale n’a pas été utilisée pour les écritures des tests. Les fixtures API utilisent une base temporaire ou `residia_test`. Les tests Chrome utilisent le projet Compose distinct `residia-e2e`, avec ses propres volumes et les ports 8081/8001. Les données initiales de l’application principale sur 8080 sont préservées.

## Suite API

Le fichier `backend/tests/test_workflows.py` vérifie :

1. Achat, invitation, activation à usage unique, connexion, réutilisation d’un email avec une casse différente et client possédant plusieurs appartements.
2. Création d’un compte, unicité de l’email et refus d’une invitation expirée.
3. Isolation entre clients par listes, identifiants, rôles, écritures et indicateurs.
4. Inspection manuelle, anomalies propres à chaque destinataire, publication, contenu PDF filtré et retrait de publication.
5. Refus des anomalies sans appartement explicite ou liées à un autre bâtiment/destinataire.
6. Signalement client, affectation, contrôle du technicien, compte rendu obligatoire et clôture réservée à l’administrateur.
7. Commentaires et notifications protégés par la ressource et le destinataire.
8. Images privées, réencodage, rejet de faux fichiers et sélection de rapport réservée à l’administrateur.
9. Transfert de propriété et révocation des accès de l’ancien propriétaire aux biens, signalements, fichiers, rapports et notifications.
10. Réinitialisation à usage unique et révocation des sessions existantes.
11. Modification du profil, refus d’une élévation de rôle, désactivation et déconnexion.
12. Persistance après renouvellement des connexions SQL et idempotence du seed.
13. Validation, recherche, pagination et conservation des ressources déjà référencées.
14. Limitation des tentatives de connexion et réponse générique de réinitialisation.
15. Absence des liens de développement dans l’API en production.
16. Résolution d’un signalement uniquement après clôture de toutes ses interventions.
17. Conservation des espaces dans un mot de passe.

Une alerte de dépréciation de Starlette concerne l’utilisation actuelle de `httpx` par `TestClient`. Elle n’empêche aucun test ; les versions employées sont documentées dans les fichiers de dépendances.

## Parcours Chrome

Le fichier `frontend/e2e/application.spec.ts` utilise l’application réelle et son API PostgreSQL, sans simulation des réponses :

- Visite des quatorze pages administratives ; création, modification et suppression d’une résidence ; absence d’erreurs JavaScript observées pendant ce parcours.
- Enregistrement d’un achat, activation avec mot de passe choisi, connexion du nouveau client, consultation de son bien, signalement, téléversement d’une photo et commentaire ; affectation par l’administrateur, travail du technicien, compte rendu et clôture validée.
- Espace client sur mobile, menu latéral, recherche de ses biens, téléchargement du PDF et absence d’une inspection non publiée.
- Création manuelle d’une inspection et d’une anomalie avec appartements explicites ; publication puis téléchargement du PDF par le client concerné.

Ces vérifications ont notamment permis de corriger une course entre le rechargement du dossier et la saisie du compte rendu. Le formulaire reste désactivé jusqu’à réception de l’état enregistré ; les autres échanges et téléversements conservent le brouillon du compte rendu.

## Persistance dans les volumes

Le script `scripts/verify_persistence.py` crée dans l’instance de test une résidence, un bâtiment, un appartement et une image privée. Après recréation et redémarrage des conteneurs PostgreSQL/API/web, il se reconnecte, relit la référence SQL et compare le SHA-256 du fichier téléchargé. Les deux contrôles ont réussi. Il supprime ensuite uniquement ses ressources temporaires.

## Éléments non vérifiés

La livraison email via un fournisseur SMTP externe n’a pas été exercée ; les invitations ont été récupérées par le mécanisme de développement réservé à l’administrateur. Les essais ont porté sur Chrome, sans campagne de compatibilité Safari/Firefox ni test de charge. Les PDF sont des vues des informations publiées courantes, pas des archives signées immuables.

Captures : [tableau de bord administrateur](dashboard-desktop.png) et [espace client mobile](dashboard-mobile.png).
