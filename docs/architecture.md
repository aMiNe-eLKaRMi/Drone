# Architecture Résidia V2

## Déploiement conservé

```mermaid
flowchart LR
  B[React / TypeScript] -->|API et jeton Bearer| N[Nginx]
  N --> F[FastAPI / OpenAPI]
  F -->|SQLAlchemy / Alembic| P[(PostgreSQL 17)]
  F --> U[(Fichiers privés et photos de versions)]
  F --> Q[(File email chiffrée)]
  Q --> S[SMTP configuré]
```

Le navigateur utilise `/api` sur le même hôte. Les contrôles d’accès restent côté serveur dans `access.py`. Les opérations de dossier sont dans `api.py`, les actions métier dans `business.py` et leurs règles dans `workflows.py`. Les routes spécifiques précèdent les routes génériques. La validation des entrées est centralisée dans `schemas.py` ; `presentation.py` filtre les réponses selon le rôle.

## Modèle principal

```mermaid
erDiagram
  RESIDENCE ||--o{ BUILDING : contient
  BUILDING ||--o{ APARTMENT : contient
  BUILDING ||--o{ ZONE : contient
  USER ||--o{ PURCHASE : achete
  APARTMENT ||--o{ PURCHASE : historique
  BUILDING ||--o{ INSPECTION : inspecte
  ZONE o|--o{ INSPECTION : situe
  INSPECTION }o--o{ APARTMENT : destinataires
  INSPECTION ||--o{ ANOMALY : constate
  ZONE o|--o{ ANOMALY : situe
  ANOMALY }o--o{ APARTMENT : affecte
  ANOMALY }o--o{ APARTMENT : informe
  USER ||--o{ TICKET : signale
  APARTMENT o|--o{ TICKET : situe
  ZONE o|--o{ TICKET : situe
  TICKET o|--o{ INTERVENTION : origine
  ANOMALY o|--o{ INTERVENTION : origine
  ZONE o|--o{ INTERVENTION : situe
  INTERVENTION }o--o{ APARTMENT : destinataires
  USER o|--o{ INTERVENTION : technicien
  INTERVENTION ||--o{ STATUS_CHANGE : trace
  INSPECTION ||--o{ REPORT : versions
  REPORT ||--o{ REPORT_RECIPIENT : destinataires_figes
  PURCHASE ||--o{ REPORT_RECIPIENT : achat_de_publication
  USER ||--o{ REOPEN_REQUEST : demande
  REOPEN_REQUEST o|--o{ INTERVENTION : travaux_de_suivi
  USER ||--o{ EMAIL_DELIVERY : destinataire
```

Une pièce jointe a exactement un parent parmi six : appartement, inspection, anomalie, signalement, intervention ou reprise. Elle peut aussi être associée à un commentaire du même dossier, dont elle respecte la visibilité. Un commentaire a exactement un parent signalement ou intervention. Une reprise a exactement un parent signalement, anomalie ou intervention. Les événements métier et décisions de résolution conservent les actions au-delà du dernier état du dossier.

## Rôles et propriété

Une propriété courante est un achat dont `ended_at` est absent. L’index partiel empêche deux propriétaires courants d’un appartement ; la transaction de transfert verrouille le bien et termine l’ancien achat. Toutes les lectures recalculent les droits : une session ouverte ne conserve pas un accès périmé.

L’administrateur gère le patrimoine, les dossiers et les publications. Le technicien intervient uniquement dans ses missions et inspections affectées, et consulte les données de contexte nécessaires. Le client consulte ses biens courants, ses demandes privées et les dossiers publiés destinés à ses biens. L’accès à une zone de son bâtiment autorise un signalement privé sur cette zone ; il ne donne pas accès aux signalements des voisins.

Les notes et fichiers internes exigent les droits du personnel sur le dossier. Leur contenu n’apparaît ni dans la réponse client, ni dans les notifications client, ni dans les instantanés de rapport. L’accès aux fichiers passe toujours par l’API ; aucun volume d’upload n’est servi comme répertoire public.

## Publications immuables

`report_versions.py` fige les données publiques et les destinataires à la publication. Les photos sélectionnées disposent d’une copie privée par empreinte. `reports.py` génère le PDF depuis cet instantané filtré. La contrainte `(inspection_id, version)` garantit l’unicité ; le verrouillage de l’inspection sérialise les publications.

Une version client doit correspondre à son achat courant exact, enregistré dans `ReportRecipient`. L’ancien propriétaire perd l’accès après transfert ; le nouveau n’hérite pas des versions antérieures. Le retrait de publication suspend l’accès client même aux versions conservées. Les instantanés historiques V1 sont marqués comme capturés lors de la migration.

## Transitions et concurrence

Les transitions de travaux conservent `StatusChange`. Une fin de travaux exige un compte rendu, puis une validation administrative pour clôturer. Les décisions de résolution sont séparées et ne sont pas déduites d’un changement de statut d’intervention. Les créneaux et confirmations sont également distincts de l’échéance de traitement.

Sur PostgreSQL, les achats et liens à usage unique restent protégés par verrouillage et contraintes. Les publications et progressions verrouillent le dossier. La création de reprise verrouille le problème canonique, même lorsqu’elle part d’une intervention liée ; la recherche de doublons reste propre au client. La proposition de rendez-vous verrouille le technicien avant le contrôle des chevauchements. Le signalement utilise une clé d’envoi unique persistée.

## Exploitation et extension

La migration `7f007663d731` préserve les enregistrements V1. Son retour arrière exige une restauration, pour ne pas supprimer les historiques V2. Le script de sauvegarde coordonne PostgreSQL et le stockage privé ; le script de restauration impose une cible isolée et vérifie les empreintes. La file email conserve les échecs avec un lien chiffré et permet une reprise manuelle ou par commande.

Les [règles métier](regles_metier_v2.md), le [guide d’exploitation](exploitation.md) et les [résultats de vérification](verification_v2.md) détaillent les comportements et limites. Les [évolutions futures](evolutions_futures.md) réservent les incidents regroupés, la maintenance préventive, la carte et le prototype drone/IA, sans implémentation dans cette phase.
