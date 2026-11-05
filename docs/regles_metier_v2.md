# Résidia V2 — parcours et règles métier

Version du 2 novembre 2026. Cette évolution conserve React, FastAPI, SQLAlchemy, PostgreSQL et Docker Compose, ainsi que la gestion du patrimoine, des achats, des invitations, des fichiers privés et des trois rôles. Le [diagnostic initial](diagnostic_metier.md) distingue les fonctions V1 conservées et les corrections nécessaires.

## 1. Inspections réalisées par les techniciens

L’administrateur choisit le bâtiment, la zone physique, les appartements destinataires et le responsable. Le technicien voit les inspections qui lui sont affectées, renseigne observations, conclusion et date de réalisation, propose des anomalies et ajoute des photos. Un autre technicien ne peut ni lire ni modifier cette inspection par son identifiant.

Trois informations distinctes sont conservées :

| Dimension | Valeurs et règle |
| --- | --- |
| Réalisation | Planifiée, en cours, terminée ou annulée |
| Validation | Brouillon, soumise, corrections demandées, approuvée |
| Publication | Non publiée ou publiée par l’administrateur |

Une soumission exige une inspection terminée, une date de réalisation, des observations et une conclusion. Le technicien ne peut plus modifier une inspection soumise ou approuvée. L’administrateur valide ou demande des corrections ; la demande de corrections exige un motif. Après correction, une nouvelle soumission et une nouvelle validation sont nécessaires. Le technicien ne publie jamais.

La publication exige une inspection terminée et approuvée, avec conclusion et destinataires explicites. Pour corriger une inspection publiée, l’administrateur retire la publication, demande les corrections, puis fait repasser le dossier par la validation. Retirer la publication suspend aussi l’accès des clients aux anciens PDF ; cela ne supprime aucune version.

## 2. Travaux terminés et problème résolu

```mermaid
flowchart LR
  A[Technicien : travaux en cours] --> B[Compte rendu et fin des travaux]
  B --> C[Administrateur : validation et clôture des travaux]
  C --> D[Demande de confirmation ou visite de contrôle]
  D --> E[Confirmation du client ou décision administrative motivée]
  E --> F[Problème résolu]
```

Le technicien déclare la fin des travaux avec un compte rendu d’au moins dix caractères. L’administrateur valide le compte rendu en clôturant l’intervention, ou la renvoie en traitement. Cette clôture ne résout jamais automatiquement le signalement ou l’anomalie, même si toutes les interventions sont clôturées.

La résolution dispose de son propre état : ouverte, confirmation attendue, contestée, contrôle requis ou résolue. La confirmation et la résolution exigent que les interventions associées soient clôturées ou annulées. Lorsqu’une visite de contrôle est imposée, elle doit être terminée et approuvée avant la résolution.

L’administrateur peut demander une confirmation avec un délai de **sept jours**. Le client peut confirmer ou expliquer la persistance. La confirmation du client résout son signalement privé. Pour une anomalie commune, chaque retour reste individuel : un client ne résout pas le problème au nom des autres destinataires. L’administrateur prend la décision finale.

Avant l’expiration des sept jours, l’administrateur doit attendre les confirmations attendues ou choisir explicitement une validation administrative anticipée avec motif. Après le délai, il peut décider avec motif sans dépendre indéfiniment d’une réponse. Il n’existe aucune clôture automatique à l’expiration. Chaque décision conserve auteur, date et motif ; les décisions administratives exigent au moins dix caractères.

Les dossiers V1 anciennement résolus sont conservés avec leur statut historique et la mention technique `legacy_unverified`. Une confirmation passée n’est pas inventée. Ils apparaissent dans les dossiers dont la résolution doit être vérifiée.

## 3. Demandes de reprise

Le bouton client « Le problème persiste » est disponible sur un signalement résolu ou rejeté, une anomalie résolue ou une intervention clôturée, à condition que le client possède encore les droits d’accès. Il crée une demande distincte avec référence `REP-…`, motif et photo facultative.

Le dossier initial et ses interventions restent dans leur état historique. L’administrateur accepte, rejette ou termine la reprise avec un motif visible. Une reprise acceptée permet de créer une nouvelle intervention liée à cette demande ; l’ancienne intervention n’est pas réécrite. La reprise ne peut être terminée tant qu’un travail de suivi reste ouvert.

Une reprise en attente ou acceptée empêche une seconde demande du même client sur le même problème, y compris en passant du signalement à une intervention associée. Le verrouillage du dossier d’origine protège ce contrôle sur PostgreSQL. Les reprises de clients différents sur un problème commun restent privées à chacun.

Le rejet d’un signalement ou d’une reprise exige un motif visible. Une reprise devenue inaccessible après transfert ne permet pas de créer des travaux au nom de l’ancien propriétaire.

## 4. Parties communes et communication

Chaque bâtiment peut contenir des zones réutilisables : façade, toiture, cage d’escalier, parking, ascenseur, local technique ou autre zone nommée. Une zone possède une référence stable, un nom unique dans son bâtiment, un type, un étage facultatif et une description.

Trois informations sont séparées :

- Le **lieu physique** : zone et localisation descriptive ; une inspection commune ou de façade doit sélectionner une zone.
- Les **appartements directement affectés** par une anomalie : cette liste peut être vide si une zone est précisée.
- Les **appartements destinataires de la communication** : sélection explicite, incluse dans les destinataires de l’inspection et comprenant les appartements directement affectés.

Un propriétaire courant d’un appartement destinataire peut consulter l’inspection publiée et les anomalies qui lui sont destinées. Les listes d’appartements renvoyées au client sont filtrées selon ses propres biens. Une intervention commune autonome exige des destinataires explicites. Les signalements d’une zone commune déposés par un client restent des demandes privées de ce client ; ils ne sont pas diffusés automatiquement aux autres propriétaires du bâtiment.

Les photos attachées directement à une inspection sont partagées avec ses destinataires. Pour une photo réservée à un sous-ensemble, il faut l’attacher à l’anomalie correspondante avec les bons destinataires. Les notes et fichiers internes restent réservés au personnel autorisé.

## 5. Localisation et priorités

Les résidences disposent de champs d’adresse structurée : voie, ville, code postal, région et pays, en complément du texte d’adresse historique. Résidences et bâtiments peuvent recevoir une latitude et une longitude, toutes deux facultatives et renseignées ensemble : latitude entre −90 et 90, longitude entre −180 et 180. Aucune coordonnée n’est générée à partir d’une adresse.

Les bâtiments et zones ont des références stables. Le bâtiment, la zone, l’étage, l’appartement et la description conservent des sens distincts. Les limites et l’intégration future sont décrites dans [les évolutions futures](evolutions_futures.md).

La gravité qualifie l’importance technique de l’anomalie. La priorité fixe l’ordre de prise en charge d’une intervention : différée, normale, urgente ou immédiate. La gravité n’est pas recopiée dans la priorité. L’administrateur doit justifier un changement de priorité ; ancienne valeur, nouvelle valeur, auteur et date restent dans l’historique interne.

## 6. Rendez-vous et attente

L’échéance de traitement (`due_at`) est distincte du rendez-vous (`scheduled_start` et `scheduled_end`). L’ancienne date indicative ne vaut ni créneau défini ni confirmation. Les horodatages API comportent un fuseau, sont normalisés en UTC et sont présentés à l’heure du navigateur. Le tableau des rendez-vous du jour utilise le fuseau serveur `TZ`, par défaut `Africa/Casablanca`, avec les données IANA épinglées dans les dépendances.

La proposition de rendez-vous désigne un technicien actif, un début, une fin, les disponibilités client et les instructions d’accès autorisées. L’interface affiche clairement « proposé, non confirmé ». Le client peut confirmer son rendez-vous privé ou demander un changement, y compris après confirmation. Pour une intervention commune autonome, l’administrateur organise et confirme l’accès avec motif.

Les chevauchements des créneaux d’un technicien sont détectés, propositions comprises. Le maintien d’un conflit demande une dérogation explicite et un motif. Tout report exige un motif, conserve l’ancien créneau et remet la confirmation à l’état de proposition. L’annulation exige également un motif et conserve l’historique.

Une mise en attente exige un motif parmi matériel manquant, accès, réponse client, décision interne ou autre ; une explication compréhensible ; le responsable de la prochaine action ; l’action attendue ; une date future de suivi. Le personnel ne peut pas contourner ces exigences par une simple modification du statut. L’administrateur organise l’attente des problèmes ; le technicien peut renseigner l’attente de son intervention affectée. Le bouton « Reprendre le traitement » exige un motif, retire les anciennes consignes d’attente du suivi courant et les conserve dans l’historique. Le technicien peut reprendre ses propres travaux ; la reprise d’un signalement ou d’une anomalie reste administrative.

## 7. Messages, fichiers et rapports

Avant l’envoi d’un commentaire, le personnel choisit « message client » ou « note interne ». Un client ne peut pas créer ni consulter une note interne. Le contrôle porte sur la réponse API, les fichiers associés, leur téléchargement et leurs notifications. Un fichier associé à une note interne hérite de cette confidentialité. Un fichier interne ne peut pas être sélectionné pour un rapport client.

Chaque publication produit une nouvelle version numérotée du rapport, avec auteur, date, destinataires exacts, données publiques et photos sélectionnées. Le PDF utilise cet instantané ; modifier le dossier courant ne modifie pas le contenu d’une version existante. Les images retenues sont copiées dans un stockage privé adressé par empreinte, afin que la suppression de l’original ne casse pas une ancienne version.

L’accès d’un client à une version exige un achat courant correspondant à **l’achat identifié lors de cette publication**. L’ancien propriétaire perd l’accès après transfert. Le nouveau propriétaire n’hérite pas d’une version publiée pour un achat antérieur ; une nouvelle publication doit le désigner. L’administrateur conserve l’accès aux archives. Ces versions ne constituent pas une signature électronique ni un archivage probatoire certifié.

Les rapports V1 deviennent des versions historiques figées au moment de la migration. Leur instantané mentionne cette origine ; une date de capture actuelle ne prétend pas reconstituer exactement le contenu d’un ancien PDF non archivé.

## 8. Utilisation quotidienne

Le tableau administrateur propose des listes filtrées correspondant aux compteurs : demandes sans réponse publique de l’administration, dossiers sans responsable, travaux sans technicien, interventions à planifier, propositions à confirmer, échéances dépassées, inspections et comptes rendus à valider, reprises ouvertes et résolutions à vérifier. Les échéances dépassées reposent sur l’échéance de traitement.

Le client voit ses demandes ouvertes, la dernière mise à jour, l’explication de l’attente, la prochaine action, son prochain créneau et les confirmations à fournir. Les retours sur les travaux communs disposent d’un accès direct. Le technicien retrouve ses rendez-vous du jour, l’adresse, la zone, les travaux, les instructions d’accès, ses inspections à renseigner et ses comptes rendus en cours.

Le signalement mobile suit quatre étapes : bien ou zone autorisée ; type du problème ; description, disponibilités et photos ; vérification et envoi. Le bien est prérempli depuis sa fiche. Le brouillon est conservé dans l’onglet pour le compte concerné ; une validation incorrecte ne vide pas la saisie. Une clé d’envoi unique empêche de recréer un signalement lors d’une répétition de requête. Si un téléversement échoue après création, la reprise utilise le dossier déjà créé. La référence `SIG-…` est affichée après enregistrement.

Les données de démonstration ajoutent des zones communes et une inspection affectée à un technicien, sans inventer d’adresse précise ni de coordonnées. Les données déjà présentes sont conservées. Les essais et leurs limites figurent dans [la vérification V2](verification_v2.md).
