# Résidia V2 — Catalogue des fonctionnalités

**Application :** Résidia — Gestion immobilière et maintenance après-vente  
**Version fonctionnelle étudiée :** V2, API 2.0.0  
**Date du document :** 4 novembre 2026  
**Périmètre :** fonctionnalités présentes dans le code du projet, leurs règles métier et les outils d’exploitation fournis.

Ce document recense les fonctionnalités de l’application à partir de ses écrans React, de son API et de la documentation V2. Il décrit les trois espaces : administrateur, client propriétaire et technicien. Les fonctions envisagées pour une version future figurent séparément en fin de document.

## 1. Présentation générale

Résidia centralise le patrimoine immobilier, les propriétaires, les inspections manuelles, les anomalies techniques, les signalements clients et les interventions. L’application permet de suivre un problème depuis son constat jusqu’à la confirmation de sa résolution, en conservant les échanges, les documents et les décisions.

- Interface web en français, adaptée aux ordinateurs et aux téléphones.
- Trois rôles avec des menus, des tableaux de bord et des autorisations distincts.
- Organisation du patrimoine : résidence, bâtiment, appartement et zone commune.
- Association des clients à leurs biens par l’enregistrement des achats.
- Inspections réalisées manuellement, soumises à validation puis publiées.
- Signalements privés déposés par les clients, avec photos et disponibilités.
- Organisation des travaux, des rendez-vous, des attentes et des reprises.
- Rapports d’inspection PDF versionnés et accessibles aux destinataires autorisés.
- Notifications personnelles, historique des dossiers et journal d’activité administratif.

## 2. Rôles et droits d’accès

### Administrateur

L’administrateur gère le patrimoine, les clients, les techniciens, les achats et les dossiers de maintenance. Il affecte les responsables, organise les rendez-vous, valide les inspections et les comptes rendus, publie les rapports et prend les décisions administratives de résolution ou de reprise.

### Client propriétaire

Le client consulte ses biens et les dossiers auxquels il est autorisé à accéder. Il dépose ses signalements, échange avec la société, répond aux propositions de rendez-vous, confirme le résultat des travaux et demande une reprise lorsque le problème persiste.

### Technicien

Le technicien accède aux inspections et aux interventions qui lui sont affectées, ainsi qu’aux informations nécessaires à leur réalisation. Il renseigne les constats, propose des anomalies, ajoute des photos et remet ses comptes rendus. La validation administrative et la publication restent réservées à l’administrateur.

### Matrice fonctionnelle

| Fonction | Administrateur | Client | Technicien |
| --- | --- | --- | --- |
| Profil, mot de passe et notifications | Son compte | Son compte | Son compte |
| Clients et techniciens | Création, modification, désactivation | Son profil | Son profil |
| Résidences, bâtiments et zones | Gestion | Consultation autorisée | Consultation liée aux missions |
| Appartements | Gestion | Ses biens actuels | Biens nécessaires aux missions |
| Achats et transferts | Enregistrement et historique | Informations de ses achats autorisés | Aucun accès |
| Inspections | Planification, saisie, validation, publication | Inspections publiées autorisées | Saisie des inspections affectées |
| Anomalies d’inspection | Création, suivi et décisions | Anomalies publiées qui le concernent | Proposition dans ses inspections et suivi autorisé |
| Signalements | Examen, affectation et suivi | Création et suivi de ses demandes | Consultation liée aux affectations |
| Interventions | Création, affectation, validation et clôture | Consultation et retours autorisés | Réalisation de ses missions |
| Rendez-vous | Proposition, report, confirmation et annulation motivés | Confirmation ou demande de changement autorisée | Consultation de ses créneaux |
| Résolution d’un problème | Décision motivée et organisation du contrôle | Confirmation ou contestation autorisée | Compte rendu technique |
| Demandes de reprise | Examen et organisation des nouveaux travaux | Dépôt et suivi de ses reprises | Travaux de reprise affectés |
| Rapports PDF | Publication et accès aux archives | Versions destinées à ses achats courants | Aucun espace de rapports PDF |
| Messages et documents | Publics ou internes selon le dossier | Contenu public autorisé | Contenu autorisé de ses missions |
| Envois email et journal d’activité | Consultation et actions administratives | Aucun accès | Aucun accès |

Les droits sont contrôlés par le serveur à chaque requête, y compris pour les téléchargements et l’ouverture directe d’un dossier par son identifiant. « Public » désigne un contenu visible par le client autorisé ; il ne signifie pas accessible sur Internet.

## 3. Connexion, activation et gestion du compte

### Authentification

- Connexion par email et mot de passe pour les comptes actifs et activés.
- Redirection vers l’espace correspondant au rôle après connexion.
- Protection des pages de l’application par authentification.
- Déconnexion avec révocation de la session concernée.
- Expiration des sessions après douze heures par défaut, durée configurable.
- Stockage du jeton de session dans l’onglet du navigateur.
- Limitation des tentatives de connexion et des demandes de réinitialisation.
- Messages d’erreur en français pour les identifiants incorrects et les sessions expirées.

### Activation et réinitialisation

- Création des comptes clients et techniciens par l’administrateur, sans inscription publique autonome.
- Invitation permettant à l’utilisateur de choisir lui-même son mot de passe.
- Mot de passe de douze caractères minimum, jusqu’à 128 caractères.
- Invitation à usage unique, valable quarante-huit heures par défaut.
- Fonction « Mot de passe oublié » avec lien de réinitialisation valable une heure.
- Réponse identique pour un email connu ou inconnu lors d’une demande de réinitialisation.
- Renouvellement d’une invitation depuis la fiche d’un compte non activé.
- Préparation d’une réinitialisation depuis la fiche d’un compte déjà activé.
- Invalidation des anciens liens concernés lors de leur renouvellement ; invalidation des sessions et liens encore ouverts après activation ou réinitialisation.
- En développement, consultation, copie et ouverture des liens actifs depuis le profil administrateur.

### Profil personnel

- Consultation du nom, de l’email, du téléphone et du rôle.
- Modification de son nom et de son numéro de téléphone.
- Changement de mot de passe avec vérification du mot de passe actuel et confirmation de la nouvelle saisie.
- Déconnexion de toutes les sessions après modification du mot de passe.

## 4. Gestion des clients et des techniciens

**Responsable : administrateur.**

- Listes distinctes des clients et des techniciens, avec recherche et pagination.
- Création d’un compte avec nom complet, email et téléphone ; spécialité pour un technicien.
- Normalisation des emails en minuscules et contrôle de leur unicité.
- Réutilisation d’un compte client existant lors d’un nouvel achat.
- Consultation d’une fiche détaillée avec les informations et les éléments associés disponibles.
- Modification du nom, du téléphone et de la spécialité.
- Affichage de l’état du compte : activation en attente, activé ou désactivé.
- Désactivation et réactivation d’un compte ; la désactivation révoque immédiatement ses sessions.
- Conservation des comptes dans l’historique au lieu de leur suppression.
- Sélection d’un technicien actif et ayant activé son compte pour l’affectation de travaux.

L’adresse email et le rôle ne sont pas modifiables dans les formulaires de mise à jour des comptes fournis.

## 5. Gestion du patrimoine immobilier

### Résidences

- Création, consultation et modification des résidences.
- Enregistrement du nom, de l’adresse complète et d’une description.
- Adresse structurée complémentaire : voie et numéro, ville, code postal, région et pays.
- Saisie facultative d’un couple latitude/longitude.
- Présentation des résidences en cartes ou en liste, avec recherche et pagination.
- Affichage des compteurs de bâtiments et accès aux dossiers associés prévus par les fiches.

### Bâtiments

- Création d’un bâtiment dans une résidence, avec nom et description.
- Référence stable, générée si elle n’est pas renseignée à la création.
- Consultation et modification des informations du bâtiment.
- Coordonnées géographiques facultatives, indépendantes de celles de la résidence.
- Affichage du nombre d’appartements.
- Conservation du rattachement à la résidence d’origine après création.

### Appartements

- Création d’un appartement rattaché à un bâtiment.
- Saisie de la référence, de l’étage, de la surface en mètres carrés, du nombre de pièces et de la description.
- Consultation et modification des caractéristiques.
- Affichage de la résidence, du bâtiment et du propriétaire courant lorsque les droits le permettent.
- Présentation en cartes ou en liste.
- Recherche par informations du bien, notamment sa référence et sa résidence.
- Accès depuis la fiche aux achats, inspections, anomalies, signalements, interventions et rapports autorisés associés.
- Photos et documents attachés à la fiche ; leur ajout est administratif dans l’interface fournie.
- Bouton client « Signaler un problème » avec appartement prérempli.
- Conservation du bâtiment d’origine après création de l’appartement.

Les coordonnées doivent être renseignées ensemble ou laissées vides. La latitude est comprise entre −90 et 90 et la longitude entre −180 et 180. Elles sont saisies manuellement : cette version ne calcule pas les coordonnées à partir d’une adresse.

## 6. Zones communes et localisation des dossiers

- Création et modification de zones réutilisables dans chaque bâtiment.
- Types disponibles : façade, toiture, cage d’escalier, parking, ascenseur, local technique et autre.
- Référence stable générée, nom unique dans le bâtiment, étage facultatif et description.
- Consultation des zones dans une liste et une fiche détaillée.
- Réutilisation d’une même zone dans les inspections, anomalies, signalements et interventions.
- Contrôle de cohérence entre la zone sélectionnée et le bâtiment concerné.
- Sélection obligatoire d’une zone pour une inspection de façade ou de parties communes.
- Sélection d’une zone pour les interventions sans appartement individuel.
- Choix d’une zone autorisée par un client propriétaire d’un bien dans le bâtiment concerné.

La localisation physique, les appartements directement affectés et les appartements destinataires de la communication sont trois informations distinctes. Une anomalie commune peut concerner une zone sans affecter directement un appartement. Ses destinataires sont néanmoins sélectionnés explicitement.

## 7. Achats, propriétaires et transferts

**Responsable : administrateur.**

- Enregistrement d’un achat avec appartement, client, référence de l’acte et date d’achat.
- Sélection d’un client existant ou saisie de l’email et du nom d’un nouveau client.
- Création et invitation du nouveau client si aucun compte n’existe pour cet email.
- Gestion de plusieurs appartements pour un même client, y compris dans plusieurs résidences.
- Interdiction d’une date d’achat future.
- Contrôle garantissant un seul propriétaire courant par appartement.
- Notification du client lorsqu’un bien lui est associé.
- Liste des achats avec recherche par référence, client, email et appartement.
- Consultation de l’historique et de la fin de propriété précédente.
- Transfert vers un autre client avec confirmation explicite et contrôle de la chronologie.
- Conservation de l’achat précédent au lieu de son remplacement.

### Effets d’un transfert sur les droits

- L’ancien propriétaire perd l’accès aux dossiers associés au bien transféré, sous réserve de ses autres droits éventuels.
- Le nouveau propriétaire dispose de l’accès courant à son bien et aux dossiers autorisés par les règles de propriété et de publication.
- Il n’hérite pas des signalements privés de l’ancien propriétaire.
- Les versions de rapports sont liées aux achats désignés lors de leur publication : une version publiée pour l’achat précédent nécessite une nouvelle publication pour le nouveau propriétaire.
- Une ancienne demande de reprise devenue inaccessible ne permet pas de créer de nouveaux travaux au nom de l’ancien propriétaire.

## 8. Tableaux de bord et centre d’actions

### Tableau de bord administrateur

- Indicateurs de patrimoine, clients, anomalies ouvertes et interventions actives.
- Répartition des anomalies par gravité.
- Répartition des interventions par état.
- Accès aux interventions, inspections et activités récentes.
- Compteurs cliquables ouvrant les listes et dossiers correspondants.
- Centre d’actions avec les demandes sans réponse publique de l’administration et les signalements sans responsable.
- Identification des travaux sans technicien, des interventions à planifier et des rendez-vous à confirmer.
- Suivi des échéances dépassées, inspections à valider et comptes rendus à valider.
- Accès aux reprises ouvertes et aux signalements ou anomalies dont la résolution reste à vérifier.
- Listes filtrées correspondant aux compteurs du centre d’actions.

### Tableau de bord client

- Indicateurs de ses appartements, signalements ouverts, anomalies à suivre et interventions actives.
- Accès rapide au dépôt d’un signalement.
- Présentation des demandes ouvertes et de leur dernière mise à jour.
- Affichage de l’explication d’attente, de la prochaine action et de son responsable lorsqu’ils sont renseignés.
- Présentation du prochain rendez-vous avec son état de confirmation.
- Accès aux confirmations de résultat attendues et aux retours sur les travaux communs.
- Suivi des demandes de reprise ouvertes, des inspections et des notifications autorisées.

### Tableau de bord technicien

- Indicateurs des interventions actives, en retard ou terminées, et des biens concernés.
- Rendez-vous du jour avec adresse, appartement ou zone, travaux et instructions d’accès.
- Inspections affectées à renseigner ou à corriger.
- Rappel des comptes rendus à compléter.
- Accès direct aux missions et notifications personnelles.

Les retards sont calculés à partir de l’échéance de traitement, distincte du rendez-vous. Le calcul des rendez-vous du jour utilise le fuseau du serveur, configuré par défaut sur Africa/Casablanca. Le centre personnel présente une sélection de dossiers récents ; les listes donnent accès au reste.

## 9. Planification et réalisation des inspections

### Préparation administrative

- Création d’une inspection avec titre, bâtiment, type de périmètre et localisation.
- Types de périmètre : appartement, bâtiment, façade ou parties communes.
- Sélection d’une zone réutilisable lorsque le périmètre l’exige.
- Affectation d’un administrateur ou d’un technicien actif comme responsable.
- Choix de la date prévue et des appartements destinataires.
- Pour une inspection d’appartement, sélection d’un seul appartement.
- Référence automatique de type INS, liste avec recherche, pagination et filtre d’état.

### Saisie de la visite

- Consultation de l’inspection par le responsable affecté et l’administrateur.
- Saisie des observations, de la conclusion et de la date de réalisation.
- Enregistrement d’une visite en cours ou terminée.
- Ajout de photos et de documents selon les droits et l’état du dossier.
- Proposition d’anomalies depuis l’inspection.
- Impossibilité pour un autre technicien de consulter ou de modifier une inspection non affectée.

### Trois suivis distincts

| Dimension | États | Utilité |
| --- | --- | --- |
| Réalisation | Planifiée, en cours, terminée, annulée | Situer la visite sur le terrain |
| Validation | Brouillon, soumise, corrections demandées, approuvée | Contrôler le contenu avant diffusion |
| Publication | Non publiée, publiée | Ouvrir ou suspendre l’accès client |

## 10. Validation et publication des inspections

- Soumission de l’inspection pour validation après sa réalisation.
- Contrôle obligatoire d’une date de réalisation valide, d’observations et d’une conclusion.
- Notification de l’administration lorsqu’une inspection est soumise.
- Verrouillage de la modification du dossier et de ses anomalies après soumission ou approbation.
- Approbation réservée à l’administrateur, après soumission.
- Demande de corrections avec motif explicite d’au moins dix caractères.
- Notification du responsable avec la décision de validation ou les corrections attendues.
- Nouvelle saisie, soumission et validation après correction.
- Publication réservée à l’administrateur pour une inspection terminée, approuvée, avec conclusion et destinataires explicites.
- Création d’une nouvelle version du rapport à chaque publication.
- Notification des clients destinataires du rapport.
- Retrait de publication sans suppression des versions archivées.
- Suspension de l’accès client aux rapports lorsque la publication est retirée.

Pour corriger une inspection publiée, le parcours est : retrait de publication, demande de corrections, modification, nouvelle soumission, approbation puis nouvelle publication. Une ancienne version garde son contenu figé.

## 11. Anomalies constatées pendant une inspection

- Création d’une anomalie depuis une inspection modifiable, par l’administrateur ou le technicien responsable.
- Saisie du titre, de la description, de la catégorie et de la localisation.
- Catégories : fissure, humidité, corrosion, décollement, érosion et autre.
- Gravité technique : faible, moyenne, élevée ou critique.
- États de suivi : à examiner, confirmée, en cours, en attente ou résolue, selon le parcours métier.
- Sélection de la zone physique et des appartements directement affectés.
- Possibilité de ne sélectionner aucun appartement directement affecté si une zone est renseignée.
- Sélection explicite des appartements destinataires de la communication.
- Contrôle des destinataires : inclus dans ceux de l’inspection et comprenant les appartements directement affectés.
- Ajout de photos et sélection administrative des images du rapport.
- Désignation administrative d’un responsable de dossier.
- Création d’une intervention à partir de l’anomalie avec reprise des informations utiles.
- Attente expliquée, contrôle et résolution selon les mêmes règles de décision que les signalements.
- Visibilité client après publication, limitée aux anomalies qui lui sont destinées.

La gravité technique d’une anomalie et la priorité d’une intervention sont enregistrées séparément.

## 12. Signalements des clients

### Assistant de création en quatre étapes

- Étape 1 : choix d’un appartement du client ou d’une zone commune autorisée.
- Étape 2 : titre et catégorie du problème.
- Étape 3 : description, disponibilités et ajout de photos ou documents.
- Étape 4 : récapitulatif, vérification et envoi.
- Appartement prérempli lors de l’ouverture depuis sa fiche.
- Navigation entre les étapes avant l’envoi et contrôle des champs requis.
- Titre d’au moins trois caractères et description d’au moins dix caractères.
- Ajout de plusieurs fichiers et retrait d’un fichier de la sélection avant envoi.
- Conservation du brouillon textuel dans l’onglet pour le compte concerné.
- Conservation de la saisie en cas d’erreur de validation.
- Identifiant unique d’envoi évitant de recréer un signalement lors d’une répétition de requête.
- Si un fichier échoue après création, reprise des pièces restantes sur le dossier déjà créé.
- Affichage de la référence de type SIG et ouverture du dossier après enregistrement.

Les fichiers sélectionnés ne sont pas enregistrés dans le brouillon du navigateur : un rechargement de la page peut nécessiter de les sélectionner de nouveau.

### Examen et suivi

- Notification des administrateurs à la création.
- Consultation du dossier, de la catégorie, de la description, des disponibilités et des pièces jointes.
- Liste personnelle avec recherche, pagination et filtres de statut disponibles.
- États métier : nouveau, examiné, en cours, en attente, résolu ou rejeté.
- Désignation administrative d’un responsable du dossier.
- Rejet administratif avec une explication visible d’au moins dix caractères.
- Création d’une intervention liée au signalement.
- Échanges publics et ajout de fichiers pendant les états autorisés.
- Suivi de l’attente, des travaux associés, des confirmations et des reprises.

Un signalement déposé par un client dans une partie commune reste privé à ce client et aux collaborateurs autorisés. Il n’est pas diffusé automatiquement aux autres propriétaires.

## 13. Création, affectation et suivi des interventions

### Organisation des travaux

- Création par l’administrateur d’une intervention avec référence automatique de type INT.
- Saisie du titre et des travaux à réaliser.
- Localisation dans un bâtiment, un appartement ou une zone commune.
- Origine facultative : un signalement ou une anomalie, avec contrôle de cohérence.
- Possibilité d’une intervention indépendante d’un problème existant.
- Création de nouveaux travaux liés à une reprise acceptée.
- Affectation d’un technicien actif ayant activé son compte, ou conservation dans la liste des travaux à affecter.
- Sélection explicite des destinataires pour une intervention commune autonome.
- Saisie d’une date indicative, d’une échéance de traitement et de la priorité.
- Priorités : différée, normale, urgente ou immédiate.
- Changement de priorité exigeant une justification d’au moins dix caractères, conservée dans l’historique interne.
- Conservation de l’origine et du bien d’une intervention existante.
- Notification des personnes autorisées lors de la création et de l’affectation.

### Réalisation et compte rendu

- États : à planifier, planifiée, en cours, en attente, travaux terminés à valider, clôturée ou annulée.
- Transitions contrôlées selon l’état courant et le rôle.
- Consultation par le technicien de ses travaux, de la localisation et des consignes d’accès.
- Démarrage du traitement et enregistrement de la date de début.
- Saisie et mise à jour du compte rendu pendant les états autorisés.
- Photos classées en général, avant intervention ou après intervention.
- Soumission des travaux terminés avec un compte rendu d’au moins dix caractères.
- Enregistrement de la fin des travaux et notification de l’administration.
- Validation et clôture réservées à l’administrateur.
- Retour en traitement possible par l’administrateur lorsque le travail soumis doit être repris.
- Historique des changements d’état avec auteur et date.
- Annulation administrative motivée et conservation de son historique.

Une intervention terminée ou clôturée est protégée contre les modifications ordinaires. Après clôture, de nouveaux travaux passent par le parcours de reprise lorsque celui-ci s’applique.

## 14. Rendez-vous et accès aux biens

- Proposition administrative d’un créneau avec heure de début, heure de fin et technicien.
- Contrôle que la fin du créneau suit son début.
- Prise en compte des disponibilités du client et des instructions d’accès.
- Affichage distinct d’un créneau proposé et d’un rendez-vous confirmé.
- Confirmation par le client autorisé pour son intervention individuelle ou issue de sa demande privée.
- Demande motivée d’un autre créneau, y compris après confirmation.
- Confirmation administrative motivée, notamment pour organiser l’accès commun.
- Détection des chevauchements de créneaux d’un même technicien, propositions comprises.
- Maintien d’un conflit uniquement avec dérogation explicite et motif.
- Report avec motif, conservation de l’ancien créneau et remise à l’état de proposition.
- Annulation de l’intervention avec motif, mise à jour du rendez-vous et conservation de l’historique.
- Notifications sur les propositions et réponses de rendez-vous.
- Horodatages normalisés côté serveur et affichage à l’heure du navigateur.

La date indicative des travaux, le créneau du rendez-vous et l’échéance de traitement ont des fonctions différentes. Une mission reçue par le technicien ne confirme pas le rendez-vous du client. Pour une intervention commune autonome, l’accès est organisé par la société.

## 15. Mise en attente et reprise du traitement

- Mise en attente organisée par l’administrateur pour les signalements et anomalies.
- Mise en attente de ses propres travaux par le technicien affecté ou par l’administrateur.
- Motifs disponibles : matériel manquant, accès, réponse client, décision interne ou autre.
- Explication compréhensible visible par le client autorisé.
- Désignation obligatoire du responsable de la prochaine action.
- Description obligatoire de l’action attendue.
- Date future de suivi ou de relance obligatoire.
- Contrôle que la personne désignée est active et peut accéder au dossier lorsque nécessaire.
- Affichage des consignes dans les fiches et dans le suivi personnel concerné.
- Reprise du traitement avec motif.
- Retrait des anciennes consignes d’attente du suivi courant tout en conservant leur historique.

La date de suivi enregistre une relance à effectuer. Cette livraison n’installe pas de service permanent réalisant automatiquement toutes les relances à l’échéance.

## 16. Confirmation de résolution et visites de contrôle

La clôture des interventions valide les travaux. La résolution du problème fait l’objet d’une décision distincte : fermer toutes les interventions ne résout jamais automatiquement le signalement ou l’anomalie.

- Suivi dédié de la résolution : ouverte, confirmation attendue, contestée, contrôle requis ou résolue.
- Demande administrative de confirmation du résultat des travaux.
- Délai normal de retour client de sept jours, avec date limite affichée.
- Confirmation du résultat par le client autorisé.
- Signalement motivé de la persistance avant résolution.
- Pour son signalement privé, la confirmation du client résout la demande.
- Pour une anomalie commune, chaque retour reste individuel ; la décision finale appartient à l’administration.
- Décision administrative de résolution avec motif d’au moins dix caractères.
- Pendant le délai de retour, attente des confirmations ou choix explicite d’une validation administrative anticipée motivée.
- Après le délai, décision administrative motivée possible sans réponse du client.
- Absence de résolution automatique à l’expiration du délai.
- Blocage de la confirmation et de la résolution tant que des interventions restent ouvertes.
- Possibilité de planifier une inspection de contrôle avec date, responsable et motif, ou de lier une visite existante par l’API.
- Contrôle obligatoire de l’achèvement et de l’approbation de la visite imposée avant résolution.
- Conservation de l’auteur, de la date et du motif de chaque décision.
- Signalement des anciennes résolutions V1 à vérifier, sans inventer de confirmation historique.

Parcours principal : constat ou signalement, intervention, compte rendu du technicien, validation administrative des travaux, confirmation ou contrôle, puis décision de résolution.

## 17. Demandes de reprise après clôture

- Action client « Le problème persiste » sur un signalement résolu ou rejeté, une anomalie résolue ou une intervention clôturée, selon ses droits.
- Création d’une demande distincte avec référence de type REP.
- Motif obligatoire d’au moins dix caractères et photo facultative.
- Conservation du dossier et des interventions d’origine dans leur état historique.
- Liste et fiche de reprise avec accès au dossier initial.
- États : en attente, acceptée, rejetée ou terminée.
- Notification de l’administration et examen administratif de la demande.
- Acceptation, rejet ou fin du suivi avec décision motivée, auteur et date.
- Création de nouvelles interventions lorsque la reprise est acceptée.
- Blocage de la fin du suivi tant que des travaux de reprise restent ouverts.
- Protection contre une seconde reprise ouverte du même client sur le même problème, même en passant par une intervention associée.
- Confidentialité des demandes déposées par des clients différents sur un problème commun.
- Nouveau contrôle des droits en cas de changement de propriétaire.

## 18. Messages, photos et documents

### Échanges dans les dossiers

- Fil de commentaires sur les signalements et les interventions.
- Affichage de l’auteur, de son rôle, de la date et du contenu.
- Choix par le personnel entre message visible par le client et note interne.
- Messages clients limités au contenu public de leurs dossiers autorisés.
- Échanges du technicien dans le dossier de son intervention ; le commentaire direct sur un signalement lui est refusé par l’API.
- Notifications adaptées à l’auteur et aux destinataires autorisés.
- Conservation des échanges lorsque le dossier est fermé, avec blocage des nouveaux messages selon son état.

### Pièces jointes

- Ajout de plusieurs fichiers aux appartements, inspections, anomalies, signalements, interventions et reprises selon les droits.
- Prévisualisation des images et téléchargement authentifié des documents.
- Formats acceptés : JPEG, PNG, WebP et PDF simples.
- Taille maximale de dix mégaoctets par fichier dans la configuration fournie.
- Vérification réelle du contenu des fichiers.
- Images limitées à 24 mégapixels, redimensionnées si nécessaire et réencodées en JPEG avec suppression des métadonnées.
- PDF limités à cinquante pages et refus des PDF chiffrés, interactifs ou contenant les éléments non autorisés.
- Visibilité publique au client autorisé ou interne au personnel autorisé.
- Association possible d’un fichier à un commentaire via l’API, avec héritage de sa confidentialité.
- Classement des photos d’intervention en général, avant ou après travaux.
- Sélection administrative des images à inclure dans les rapports.
- Exclusion des fichiers internes des rapports clients.
- Suppression des fichiers selon les droits et l’état du dossier ; hors administration, suppression limitée aux propres fichiers de l’utilisateur.
- Stockage privé et autorisation contrôlée à chaque téléchargement.

Les photos attachées directement à une inspection sont partagées avec ses destinataires. Une photo réservée à certains biens doit être rattachée à l’anomalie correspondante avec les destinataires adaptés.

## 19. Rapports d’inspection PDF

- Liste des versions de rapports avec recherche et pagination.
- Accès à la fiche du rapport et téléchargement du PDF.
- Nouvelle version numérotée et datée à chaque publication administrative.
- Conservation de l’auteur de publication et des destinataires exacts, liés à leurs achats.
- Enregistrement d’un instantané des données publiques retenues lors de la publication.
- PDF comprenant l’identification de l’inspection, sa résidence, son bâtiment, sa zone, ses dates et son responsable.
- Présentation des observations, anomalies autorisées, gravités, descriptions et localisations.
- Présentation des interventions associées présentes dans cette version et des photos sélectionnées.
- Conclusion, auteur et date de publication, numéro de version et pagination.
- Filtrage du contenu pour chaque client : biens, anomalies, interventions et photos autorisés.
- Conservation de copies privées des photos sélectionnées pour ne pas casser une version archivée après suppression de l’original.
- Contenu des anciennes versions conservé malgré les modifications ultérieures des dossiers.
- Accès administratif aux archives ; accès client conditionné à la publication et à l’achat courant désigné dans la version.
- Mention historique pour les rapports V1 figés lors de la migration.

Les versions constituent des instantanés applicatifs. Elles ne comportent pas de signature électronique et ne constituent pas un archivage probatoire certifié.

## 20. Notifications, emails et traçabilité

### Notifications dans l’application

- Liste personnelle des notifications avec date, titre et message.
- Compteur de notifications non lues dans la navigation.
- Accès direct au dossier concerné.
- Marquage individuel comme lu ou de toutes les notifications comme lues.
- Actualisation du compteur à la navigation et toutes les trente secondes.
- Notifications sur les événements pris en charge : nouveau signalement, message, affectation, validation, publication, avancement, rendez-vous, résolution et reprise.
- Filtrage selon le destinataire et les droits courants ; confidentialité des notes internes et des dossiers privés.

### Envois email

- Envoi SMTP des invitations et des liens de réinitialisation lorsque le service est configuré.
- File persistante pour conserver les travaux d’envoi et leurs échecs.
- Écran administratif avec destinataire, type, statut, tentatives, code d’erreur et dates de suivi.
- États : en attente, en échec, envoyé ou expiré.
- Action administrative pour réessayer un envoi depuis sa fiche.
- Commande d’exploitation traitant les envois en attente dont la date de reprise est atteinte.
- Délai de reprise croissant après échec, plafonné à vingt-quatre heures.
- Protection contre le renvoi d’un lien consommé, révoqué ou expiré.
- Conservation du compte et de l’achat même lorsque l’envoi échoue.
- Chiffrement du lien dans la file et retrait du contenu chiffré après envoi ou expiration.

Le premier essai d’envoi est synchrone. Aucun worker permanent n’est installé. La livraison à un fournisseur SMTP externe reste à vérifier ; un envoi accepté par le serveur SMTP ne prouve pas sa réception en boîte de réception.

### Historique et journal d’activité

- Journal administratif des actions importantes : auteur, action, ressource et date.
- Recherche, pagination et consultation du détail d’une entrée du journal.
- Historique des états des interventions avec ancien état, nouvel état, auteur et date.
- Historique métier des décisions, mises en attente, reprises, rendez-vous, reports et annulations.
- Conservation des anciennes et nouvelles priorités et de leurs motifs dans les événements internes.
- Masquage des événements internes pour les clients et filtrage des retours individuels dans les dossiers communs.
- Référence d’erreur serveur permettant un rapprochement avec les journaux techniques, sans exposer le contenu privé de la requête.

## 21. Navigation et fonctions communes de l’interface

- Menu latéral adapté au rôle, avec navigation mobile ouvrable et refermable.
- Tableau de bord, listes, fiches détaillées et retour vers la liste.
- Accès au profil et aux notifications depuis la barre supérieure.
- Recherche supérieure dirigée vers les biens pour l’administration et les clients, ou les interventions pour les techniciens.
- Recherche dans les listes et filtres de statut lorsqu’ils sont disponibles.
- Pagination des listes, avec douze éléments par page dans l’interface fournie.
- Conservation des critères de recherche et filtres dans l’URL.
- Bascule entre cartes et tableau pour les résidences, appartements et techniciens.
- Compteurs de résultats et badges de statut, gravité, publication ou activation.
- Formulaires contextuels de création et de modification.
- Sélecteurs filtrés en fonction des biens, bâtiments, inspections et personnes autorisés.
- États de chargement, messages de liste vide, erreurs et nouvelle tentative sur les écrans prévus.
- Messages de succès ou d’échec après les actions.
- Dates et nombres présentés en français.
- Confirmation avant les suppressions proposées dans l’interface.

### Conservation et suppression

La suppression administrative est prévue pour les résidences, bâtiments, appartements, inspections et anomalies. Elle peut être refusée lorsque des données liées ou les contraintes de la base protègent la ressource. Les inspections publiées et leurs anomalies nécessitent un retrait de publication préalable. Les comptes sont désactivés ; les achats, interventions, rapports et reprises sont conservés par les parcours fournis.

## 22. Sécurité, persistance et outils d’exploitation

Les éléments de cette section sont des fonctions techniques et des commandes d’exploitation. Ils ne correspondent pas tous à des boutons dans l’application.

### Protection des données

- Mots de passe hachés avec Argon2id ; aucun mot de passe client envoyé en clair.
- Sessions et liens d’action aléatoires, avec empreinte en base, expiration et révocation.
- Contrôles d’accès centralisés par rôle, propriété, affectation et destinataire.
- Isolation des clients sur les dossiers, fichiers, notifications et rapports.
- Validation des champs côté serveur et contraintes d’intégrité de la base.
- Transactions et verrouillages pour les opérations sensibles, notamment achats et consommation des liens.
- Contrôle des types et tailles des fichiers, stockage privé et réponses empêchant leur mise en cache.
- Limitation persistante des tentatives d’authentification.
- Refus de démarrer en production avec la clé de développement, un secret trop court, le jeu de démonstration activé, SMTP absent ou une URL frontale sans HTTPS.

### Stockage, démarrage et maintenance

- Base PostgreSQL cible, avec SQLite disponible pour le développement et les tests.
- Conservation distincte de la base et des pièces jointes dans des volumes persistants avec Docker.
- Migrations de schéma Alembic appliquées au démarrage prévu par Docker.
- Migration V1 vers V2 conservant les données et identifiants historiques.
- Création du premier administrateur par une commande dédiée.
- Données fictives de démonstration activables, avec insertion évitant les doublons lors des démarrages suivants.
- Boutons de remplissage des comptes de démonstration uniquement lorsque ce mode est activé.
- Lancement par Docker Compose ou environnement de développement local.
- Contrôle de santé de l’API et de sa connexion à la base via `/api/health`.
- Documentation interactive de l’API via `/api/docs`, schéma OpenAPI et interface ReDoc.

### Sauvegarde et restauration

- Script de sauvegarde coordonnée de PostgreSQL et des fichiers privés.
- Arrêt temporaire de l’API pendant la sauvegarde et redémarrage en finalisation.
- Inventaire des nombres de lignes et des empreintes des fichiers et archives.
- Vérification des empreintes d’une sauvegarde.
- Restauration sur une instance distincte avec projet, ports et volumes séparés.
- Refus d’écraser une base cible déjà renseignée ou un volume de fichiers non vide.
- Vérification des archives, restauration des données et fichiers, puis comparaison des nombres de lignes et empreintes.
- Application des migrations et contrôles de santé de l’instance restaurée.
- Résultat de restauration enregistré dans un fichier de contrôle.

La planification des sauvegardes, leur rétention et la copie hors machine restent à organiser par l’exploitation. Aucun antivirus externe, MFA ou service de supervision hébergé n’est fourni dans cette version.

## 23. Évolutions prévues, absentes de la version actuelle

Les fonctions suivantes sont citées dans la documentation comme des évolutions futures. Elles ne doivent pas être présentées comme déjà disponibles.

| Évolution | Situation dans Résidia V2 |
| --- | --- |
| Carte interactive et géocodage | Adresses et coordonnées manuelles présentes ; aucune carte ou recherche automatique de coordonnées |
| Regroupement de signalements en incidents communs | Dossiers et reprises présents ; aucun module de regroupement d’incidents |
| Registre des équipements et garanties | Aucun module dédié |
| Maintenance préventive récurrente | Aucun planificateur ni génération automatique d’interventions préventives |
| Drone, missions, ROS2, PX4 ou Gazebo | Aucun pilotage, simulation ou import de mission |
| Détection d’anomalies par intelligence artificielle | Constats et anomalies renseignés manuellement |
| Vue 3D et référentiels de position locale | Aucun composant 3D fourni |

Les sélecteurs de formulaires sont limités à mille éléments par catégorie. Les tableaux de bord personnels présentent des listes limitées. Les rapports ne sont pas signés et les automatismes d’exploitation nécessitent une configuration externe.

## 24. Sources et portée de l’inventaire

### Sources principales

- [Présentation et périmètre du projet](../README.md).
- [Règles métier V2](regles_metier_v2.md).
- [Guide d’exploitation](exploitation.md).
- [Évolutions futures](evolutions_futures.md).
- [Vérifications V2 documentées](verification_v2.md).
- [Navigation et écrans](../frontend/src/pages/Layout.tsx), [listes](../frontend/src/pages/RecordsPage.tsx), [fiches](../frontend/src/pages/DetailPage.tsx) et [formulaires](../frontend/src/pages/EntityForm.tsx).
- [Tableaux de bord](../frontend/src/pages/Dashboard.tsx), [centre d’actions](../frontend/src/pages/ActionCenter.tsx) et [assistant de signalement](../frontend/src/pages/TicketWizard.tsx).
- [Parcours métier de l’interface](../frontend/src/pages/BusinessPanels.tsx) et [profil](../frontend/src/pages/ProfilePage.tsx).
- [API de gestion](../backend/app/api.py), [actions métier](../backend/app/business.py) et [règles des workflows](../backend/app/workflows.py).
- [Authentification](../backend/app/auth.py), [sécurité](../backend/app/security.py) et [autorisations](../backend/app/access.py).
- [Fichiers privés](../backend/app/files.py), [versions de rapports](../backend/app/report_versions.py), [génération des PDF](../backend/app/reports.py) et [file email](../backend/app/mail_queue.py).
- [Script de sauvegarde et restauration](../scripts/backup_restore.py).
- [Tests des parcours](../backend/tests/test_workflows.py) et [tests métier V2](../backend/tests/test_business_v2.py).

### Portée

L’inventaire résulte d’une lecture du code et de la documentation du projet au 4 novembre 2026. Il ne constitue pas une nouvelle exécution des tests de l’application ni une vérification d’une instance déployée. Les résultats d’essais existants sont consignés dans les documents de vérification du projet. L’ancien rapport de présentation V1 reste une archive ; les règles V2 sont celles utilisées ici.
