# Résidia — Rapport de présentation fonctionnelle et technique V1

**Projet :** application web de gestion immobilière et de maintenance après-vente.

**Version décrite :** archive de la première version web (V1), avec inspections et observations saisies manuellement.

**Évolution du 2 novembre 2026 :** ce rapport et son PDF décrivent V1. Les règles actuelles sont dans [le dossier fonctionnel V2](regles_metier_v2.md), avec les résultats dans [la vérification V2](verification_v2.md). La clôture automatique et les rapports recalculés décrits plus bas sont remplacés dans V2.

**Date du rapport :** 1er novembre 2026.

Ce rapport décrit les fonctionnalités présentes dans le code du projet, leur utilisation et les règles qui les encadrent. Les résultats de tests cités correspondent aux vérifications consignées dans `docs/verification.md` lors de la réalisation de cette version.

## 1. Présentation générale

Résidia est une application destinée à une société qui commercialise des appartements et souhaite continuer à accompagner les propriétaires après leur achat. Elle centralise les informations sur le patrimoine immobilier, les clients, les visites d’inspection, les problèmes constatés et les travaux de maintenance.

Le projet répond à un besoin de continuité du service : une fois l’appartement vendu, la société conserve un dossier organisé du bien et dispose d’un espace pour communiquer avec son propriétaire. Le client peut consulter les informations qui le concernent et déclarer un problème. Les techniciens utilisent leur propre espace pour traiter les interventions qui leur sont confiées.

L’application comprend une interface web, un serveur métier, une base de données relationnelle et un stockage privé pour les photos et documents. Les formulaires enregistrent réellement les données ; les tableaux de bord et les listes les relisent depuis la base.

La société et les personnes présentes dans l’environnement de démonstration sont fictives. Le nom utilisé pour cette démonstration est « Résidia Immobilier ».

## 2. Objectifs et périmètre de la version

### 2.1. Objectifs métier

Le premier objectif est de structurer le patrimoine selon une organisation commune : résidence, bâtiment puis appartement. Le deuxième est de relier chaque achat à un client, en conservant les changements de propriétaire. Le troisième est de suivre l’état des biens et de transformer les observations ou les demandes des résidents en interventions traçables.

L’application vise également à rendre les échanges plus lisibles. Chaque demande dispose de son dossier, de ses pièces jointes, de ses commentaires et, lorsqu’une intervention existe, de son avancement. La société peut ainsi consulter les actions réalisées et communiquer les résultats utiles au propriétaire concerné.

### 2.2. Fonctions comprises

La version comprend la gestion des comptes, du patrimoine, des achats, des inspections manuelles, des anomalies, des signalements, des interventions, des rapports PDF, des notifications et de l’historique des actions. Elle comprend aussi les règles d’accès, la validation des fichiers et les éléments nécessaires au lancement local avec Docker.

L’enregistrement d’un achat correspond à une association administrative entre un appartement et son acquéreur, avec une date et une référence. Cette version ne constitue pas un système de paiement en ligne, de comptabilité, de facturation ou de signature électronique d’actes.

### 2.3. Place du projet drone

Le document initial du projet présente une perspective d’inspection par drone et de traitement d’images. La version web décrite ici sert à organiser le suivi immobilier et la maintenance. Les inspections, les photos et les anomalies sont renseignées par des utilisateurs.

Les champs de provenance `source`, `external_reference` et `source_metadata` ont été prévus pour une évolution ultérieure. Aucun pilotage de drone, lancement de mission, raccordement ROS2/PX4/Gazebo ou modèle d’intelligence artificielle n’est développé dans cette version. Une inspection enregistrée actuellement possède une provenance manuelle.

## 3. Utilisateurs et répartition des responsabilités

Trois rôles structurent l’application. Le rôle définit les opérations autorisées ; la relation de l’utilisateur avec le bien ou l’intervention détermine les dossiers auxquels il peut accéder.

| Domaine | Administrateur | Client | Technicien |
| --- | --- | --- | --- |
| Comptes clients et techniciens | Créer, modifier, désactiver et inviter | Gérer son profil personnel | Gérer son profil personnel |
| Résidences, bâtiments et appartements | Gérer le patrimoine | Consulter ses appartements | Consulter les références nécessaires aux missions affectées |
| Achats et propriétaires | Enregistrer les achats et transferts | Consulter les informations accessibles depuis ses biens | Aucun accès à la gestion des achats |
| Inspections et anomalies | Planifier et renseigner | Consulter les résultats publiés qui le concernent | Aucun accès à la gestion globale des inspections |
| Signalements | Examiner, répondre et organiser leur traitement | Créer et suivre ses demandes | Intervenir par le dossier de maintenance affecté |
| Interventions | Créer, affecter, suivre, valider ou demander une reprise | Consulter et commenter les interventions autorisées | Traiter uniquement les interventions affectées |
| Rapports PDF | Publier, retirer et télécharger | Télécharger les rapports autorisés | Aucun accès global aux rapports d’inspection |
| Notifications | Consulter ses notifications | Consulter ses notifications | Consulter ses notifications |
| Journal d’audit | Consulter le journal global | Aucun accès global | Aucun accès global |

L’administrateur conserve la responsabilité de publier les résultats et de valider la clôture des interventions. Le technicien peut être désigné responsable d’une inspection, mais la saisie et la publication des inspections restent gérées dans l’espace administrateur de cette version.

## 4. Organisation du patrimoine immobilier

### 4.1. Résidences

Une résidence constitue le premier niveau d’organisation. Sa fiche contient un nom, une adresse et une description. L’administrateur peut créer une résidence, consulter son détail, modifier ses informations et supprimer une fiche qui n’est pas déjà utilisée par d’autres données.

La liste peut être affichée sous forme de cartes ou de tableau. Les cartes présentent notamment l’adresse, le nombre de bâtiments et le nombre d’appartements. Ces nombres sont calculés depuis les relations enregistrées.

### 4.2. Bâtiments

Chaque bâtiment appartient à une résidence. Il possède un nom ou une référence et une description. L’administrateur dispose d’une liste et d’une fiche de détail pour organiser les bâtiments de chaque ensemble résidentiel.

La résidence d’un bâtiment existant ne peut pas être changée par une simple modification. Cette règle évite de déplacer indirectement des appartements et leurs dossiers historiques vers une autre résidence.

### 4.3. Appartements

Chaque appartement est rattaché à un bâtiment. Sa fiche contient les informations suivantes :

| Information | Utilité |
| --- | --- |
| Référence unique | Identifier le bien dans les listes, achats et interventions |
| Bâtiment et résidence | Situer le bien dans le patrimoine |
| Étage | Localiser l’appartement dans le bâtiment |
| Surface | Décrire sa superficie en mètres carrés |
| Nombre de pièces | Compléter la description du logement |
| Description | Ajouter les informations utiles sur le bien |
| Photos et documents | Conserver les pièces jointes privées du dossier |
| Propriétaire courant | Identifier le client actuellement associé au bien |

Le détail d’un appartement rassemble aussi les éléments liés auxquels l’utilisateur a droit : achats, inspections, signalements et interventions. La société obtient ainsi une lecture du dossier à partir du bien lui-même.

La surface et le nombre de pièces doivent être positifs. Le bâtiment d’un appartement existant ne peut pas être remplacé par une simple modification de fiche. Une recherche et un basculement entre cartes et liste facilitent la consultation.

## 5. Gestion des comptes et des profils

### 5.1. Création et administration des comptes

L’administrateur crée les comptes des clients et des techniciens. Les informations principales sont le nom, l’email et le téléphone. Une spécialité peut être renseignée pour un technicien, par exemple la plomberie, l’étanchéité ou les revêtements.

L’email est normalisé en minuscules et doit être unique. L’application évite ainsi de créer plusieurs comptes pour la même personne à cause d’une différence de casse dans l’adresse.

L’administrateur peut modifier les informations autorisées et désactiver un compte. La désactivation coupe l’accès et révoque les sessions existantes, tout en conservant les liens historiques avec les achats, les demandes et les interventions. Les comptes ne sont pas supprimés par le parcours courant.

### 5.2. Activation du compte

Un nouveau compte reçoit un lien d’activation personnel. L’utilisateur choisit lui-même son mot de passe ; l’administrateur ne lui attribue pas de mot de passe en clair.

Dans la configuration livrée, une invitation expire après 48 heures et ne peut être utilisée qu’une fois. Lorsqu’une invitation est renouvelée, l’ancien lien encore actif de même nature est invalidé.

Si un serveur SMTP est configuré, l’application peut envoyer le lien par email. En développement, un mécanisme réservé à l’administrateur permet de récupérer les liens dans son profil et après la création d’un nouveau compte. Cette liste n’est pas accessible aux clients ou techniciens et n’est pas exposée en mode production.

### 5.3. Connexion et déconnexion

La connexion utilise l’email et le mot de passe. Le serveur vérifie également que le compte est actif et activé. Après connexion, l’utilisateur rejoint l’espace correspondant à son rôle.

Une session possède une durée de validité de 12 heures dans la configuration par défaut. La déconnexion révoque la session utilisée. Une session expirée ou révoquée impose une nouvelle authentification.

### 5.4. Mot de passe oublié et modification du profil

Un utilisateur peut demander un lien de réinitialisation depuis l’écran de connexion. Le message de réponse est identique pour un email connu ou inconnu. Le lien expire après une heure et son utilisation invalide les sessions existantes.

Depuis son profil, l’utilisateur peut modifier son nom et son téléphone. Son email d’identification reste en lecture seule dans cet écran. Il peut aussi changer son mot de passe en fournissant l’ancien. Le nouveau mot de passe doit contenir au moins 12 caractères ; les espaces font partie du mot de passe et sont conservés.

## 6. Gestion des achats et des propriétaires

### 6.1. Enregistrement d’un achat

L’administrateur sélectionne un appartement, indique la date d’achat et la référence de l’acte, puis choisit un client existant ou saisit les informations d’un nouveau client.

Si l’email existe déjà et correspond à un compte client actif, ce compte est réutilisé. Si aucun compte n’existe, le serveur crée le client et prépare une invitation d’activation. Un client peut donc posséder plusieurs appartements sans disposer de plusieurs comptes.

Après l’enregistrement, le bien devient accessible depuis l’espace du propriétaire. Une notification interne lui annonce l’association de son appartement. Une date d’achat future est refusée.

### 6.2. Transfert et historique de propriété

Un appartement ne peut avoir qu’un propriétaire courant dans ce modèle. Si le bien est déjà vendu, un nouvel achat exige une confirmation explicite de transfert vers un autre client.

Le transfert termine la propriété précédente et crée une nouvelle ligne d’achat. L’ancien enregistrement reste conservé avec sa date de fin. Une contrainte en base empêche la présence simultanée de deux propriétaires courants pour le même appartement.

Le serveur vérifie les droits à partir de la propriété courante à chaque consultation. L’ancien propriétaire perd donc l’accès au bien et aux dossiers associés qui exigeaient cette propriété, y compris les fichiers et les rapports. Ses anciennes lignes d’achat peuvent rester consultables dans les limites prévues pour son propre historique.

Les signalements privés de l’ancien propriétaire ne deviennent pas les demandes du nouveau. Le serveur évite également de créer une intervention issue d’un ancien signalement si le bien a changé de propriétaire entre-temps ; l’administrateur doit alors créer une intervention indépendante adaptée à la situation.

## 7. Planification et réalisation des inspections

### 7.1. Types d’inspection

L’administrateur peut organiser une inspection d’un bâtiment, d’une façade, d’une partie commune ou d’un appartement. Le formulaire permet de préciser la localisation et de choisir un responsable actif.

Le responsable est une personne identifiée dans l’application. Les constats sont saisis à partir d’une visite ou d’observations humaines ; aucune analyse d’image automatique n’est exécutée.

### 7.2. Informations conservées

Une inspection comprend une référence générée, un intitulé, le bâtiment, le type de zone, la localisation, le responsable, une date prévue, une éventuelle date de réalisation, un statut, les observations et la conclusion. Elle possède aussi des photos, des anomalies liées et un état de publication.

Les appartements destinataires sont sélectionnés explicitement. Pour une inspection ciblant un appartement, un seul appartement doit être sélectionné. Pour une zone partagée, plusieurs appartements du même bâtiment peuvent être concernés.

### 7.3. États de l’inspection

| État | Signification |
| --- | --- |
| Planifiée | Visite enregistrée et à réaliser |
| En cours | Inspection commencée ou en cours de documentation |
| Terminée | Inspection réalisée, avec une date de réalisation valide |
| Annulée | Visite abandonnée ou annulée |

Terminer une inspection exige une date de réalisation renseignée qui ne soit pas future. La publication nécessite en plus une conclusion et au moins un appartement destinataire.

### 7.4. Préparation et publication

L’administrateur peut compléter un dossier avant de le rendre visible aux clients. Une inspection non publiée reste inaccessible dans leur espace.

Une fois l’inspection terminée, il publie son rapport pour les propriétaires concernés. Il peut retirer cette publication afin de corriger le dossier. Les modifications de l’inspection, de ses anomalies et de leurs photos sont bloquées tant que la publication reste active, ce qui impose une action volontaire avant correction.

## 8. Saisie et suivi des anomalies

Une anomalie représente un défaut constaté pendant une inspection. Elle comprend un intitulé, un type, une description, une gravité, une localisation, un état et les appartements explicitement concernés. Des photos peuvent compléter la description.

### 8.1. Types et niveaux de gravité

Les catégories disponibles sont la fissure, l’humidité, la corrosion, le décollement, l’érosion et la catégorie « autre ». La gravité peut être faible, moyenne, élevée ou critique. Ces valeurs sont saisies par l’administrateur ; elles ne constituent pas le résultat d’un diagnostic automatisé.

### 8.2. États de traitement

Les états disponibles sont « à examiner », « confirmée », « en traitement » et « résolue ». Ils permettent de distinguer un constat encore à vérifier, un défaut retenu et une situation traitée par maintenance.

### 8.3. Association aux appartements

Une anomalie doit être reliée à au moins un appartement. Tous les appartements choisis doivent appartenir au bâtiment inspecté et figurer parmi les destinataires explicites de l’inspection.

Par exemple, une fissure de façade affectant seulement les appartements A-101 et A-202 doit être associée à ces deux logements. Les propriétaires des autres appartements ne sont pas ajoutés automatiquement.

L’administrateur peut créer une intervention depuis le détail de l’anomalie. Lorsque toutes les interventions liées à cette anomalie sont clôturées, le serveur peut la faire passer à l’état résolu.

## 9. Signalements des clients

### 9.1. Déclaration d’un problème

Le client peut ouvrir un signalement pour l’un de ses appartements courants. Le formulaire contient un titre, une catégorie, une description et, éventuellement, ses disponibilités pour une visite.

Après l’enregistrement, le client peut ajouter des photos ou documents et utiliser les commentaires pour fournir des précisions. L’administrateur est averti de la nouvelle demande par une notification interne.

### 9.2. Examen et suivi

L’administrateur consulte le dossier, lit la description et les pièces jointes, répond dans les commentaires et met à jour l’état. Il peut créer une intervention à partir du signalement pour organiser une visite ou une réparation.

| État | Utilisation |
| --- | --- |
| Nouveau | Demande créée et à examiner |
| Examiné | Signalement consulté et qualifié par la société |
| En cours | Prise en charge engagée, notamment par une intervention |
| Résolu | Traitement terminé et interventions associées clôturées |
| Rejeté | Demande non retenue par l’administrateur |

Le client voit uniquement ses propres signalements sur les biens qu’il possède encore. Un signalement résolu ou rejeté n’accepte plus de nouveaux commentaires ou téléversements dans le parcours client.

## 10. Organisation des interventions de maintenance

### 10.1. Origine d’une intervention

L’administrateur peut créer une intervention directement, depuis un signalement ou depuis une anomalie d’inspection. Une intervention possède au plus une origine parmi le signalement et l’anomalie ; les deux ne sont pas cumulés sur la même fiche.

Le bien et la zone doivent correspondre à l’origine sélectionnée. Pour une intervention dans une partie commune sans appartement précis, la localisation doit être renseignée. Une intervention commune issue d’une anomalie peut ainsi être reliée aux appartements que cette anomalie concerne explicitement.

### 10.2. Contenu du dossier

Le dossier conserve une référence, un intitulé, le bâtiment, un éventuel appartement, la localisation, l’origine, les travaux demandés, la priorité, le technicien affecté et la date prévue. Il conserve également les dates de début et de fin, le statut, le compte rendu, les commentaires et les pièces jointes.

La priorité utilise quatre niveaux : faible, moyenne, élevée et critique. L’administrateur peut modifier l’affectation et les informations autorisées tant que le dossier n’est pas terminé ou clôturé. Le bien et l’origine d’une intervention existante ne sont pas remplacés par une simple modification.

### 10.3. Affectation et planification

Un technicien affectable doit posséder un compte actif et activé. Lorsque le technicien et la date prévue sont renseignés à la création, l’intervention est planifiée. Sinon, elle reste à planifier.

Une intervention planifiée, en cours ou en attente doit conserver un technicien et une date. Une notification informe le technicien de son affectation. Les propriétaires autorisés peuvent également recevoir les informations de suivi, sous réserve de la publication de l’anomalie d’origine et de la confidentialité du signalement.

### 10.4. Cycle d’avancement

| État | Signification et règle principale |
| --- | --- |
| À planifier | Affectation ou date encore à compléter |
| Planifiée | Technicien et date définis |
| En cours | Travail commencé ; la date de début est conservée |
| En attente | Traitement momentanément suspendu |
| Terminée | Travaux soumis avec un compte rendu, en attente de validation |
| Clôturée | Fin de traitement validée par l’administrateur |

Les changements suivent un cycle contrôlé. Une intervention à planifier doit être planifiée avant d’être commencée. Une intervention planifiée peut démarrer, passer en attente ou revenir à planifier. Une intervention en cours peut être mise en attente ou soumise comme terminée. Depuis l’attente, elle peut reprendre ou être replanifiée.

Le technicien doit fournir un compte rendu d’au moins dix caractères pour soumettre la fin des travaux. Le serveur enregistre alors la date de fin et prévient l’administrateur. Le technicien ne peut pas valider lui-même la clôture.

### 10.5. Validation et reprise

L’administrateur peut accepter le compte rendu et clôturer le dossier, ou demander une reprise en le remettant en cours. Une intervention clôturée ne possède pas de transition de réouverture dans cette version.

La clôture de la dernière intervention encore ouverte liée à un signalement permet de résoudre ce signalement. La même logique s’applique à une anomalie liée à plusieurs interventions : elle n’est résolue automatiquement que lorsqu’il ne reste plus d’intervention ouverte associée.

Chaque changement d’état conserve l’acteur, l’ancien état, le nouvel état et la date. Le formulaire attend la réception de l’état enregistré avant de permettre une nouvelle saisie, afin d’éviter qu’un rechargement tardif efface le compte rendu.

## 11. Commentaires et échanges

Les dossiers de signalement et d’intervention disposent d’un fil de commentaires. Chaque message conserve son auteur, son rôle, sa date et son contenu.

Le client utilise les échanges pour préciser son problème, ses disponibilités ou le résultat observé. L’administrateur peut répondre et organiser la prise en charge. Le technicien peut décrire ses observations dans l’intervention qui lui est affectée.

Les commentaires sont soumis aux droits du dossier parent. Les clients ne peuvent pas atteindre le fil d’un autre client en changeant un identifiant. Les échanges d’une intervention restent possibles pendant la phase de validation, puis sont fermés à la clôture.

## 12. Photos et documents privés

### 12.1. Rattachement des fichiers

Les fichiers peuvent être liés à un appartement, une inspection, une anomalie, un signalement ou une intervention. Une pièce jointe possède exactement un dossier parent.

Les fichiers sont conservés sur un stockage local persistant. La base mémorise leur nom, leur type réel, leur taille, leur auteur, leur date, leur emplacement interne et leur éventuelle sélection pour un rapport.

### 12.2. Contrôle des fichiers envoyés

La taille maximale configurée est de 10 Mo par fichier. Les images acceptées sont JPEG, PNG et WebP, avec une limite de 24 mégapixels. Le serveur les ouvre, les redimensionne au besoin et les réencode en JPEG en retirant les métadonnées d’origine.

Des PDF simples de 50 pages maximum peuvent être joints. Les PDF chiffrés ou comportant certaines fonctions interactives, annotations, actions ou structures embarquées sont refusés par la validation prévue.

Les images disposent d’un aperçu dans l’interface. Les documents peuvent être téléchargés. Le téléchargement passe par une vérification de connexion et des droits sur le dossier ; le répertoire de stockage n’est pas publié directement par le serveur web.

### 12.3. Photos avant/après et sélection pour un rapport

Pour une intervention, les pièces jointes peuvent être classées en « avant », « après » ou « général ». Cette distinction aide à documenter l’évolution de la situation et le travail réalisé.

L’administrateur choisit les photos à inclure dans les rapports. Une photo rattachée directement à une inspection est partagée avec les destinataires explicites de cette inspection. Une photo propre à une anomalie suit les droits de cette anomalie ; ce rattachement est à privilégier lorsque l’image concerne un appartement particulier.

La suppression d’une pièce jointe exige les droits de modification du dossier. Pour un utilisateur autre que l’administrateur, elle est également limitée à ses propres fichiers. Les photos d’une inspection publiée ou de ses anomalies exigent un retrait préalable de publication avant modification.

## 13. Génération et publication des rapports PDF

Le rapport d’inspection permet de communiquer au propriétaire un document lisible regroupant les résultats publiés.

Son contenu comprend l’identification de l’inspection, la résidence, le bâtiment ou la zone, la date, le responsable, les observations, les anomalies et leur gravité, les interventions associées aux anomalies, les photographies sélectionnées et la conclusion.

Le PDF est produit côté serveur lors du téléchargement. Les anomalies, interventions et photos sont filtrées selon les droits de la personne qui le demande. Pour une inspection partagée, un client ne reçoit donc pas la liste des anomalies propres aux autres appartements.

Le retrait de publication coupe l’accès du client à l’inspection et à son PDF. Une nouvelle publication actualise la date de publication.

Les rapports représentent les informations actuellement publiées. Ils ne constituent pas des archives immuables, signées ou juridiquement certifiées. Cette distinction doit être conservée si une fonction d’archivage officiel est développée ultérieurement.

## 14. Tableaux de bord et indicateurs

### 14.1. Tableau de bord administrateur

L’administrateur dispose d’une vue globale présentant les nombres d’appartements suivis, de clients, de résidences, de techniciens, d’anomalies ouvertes et d’interventions actives. Les informations disponibles distinguent aussi les interventions en retard et celles terminées qui attendent une validation.

L’écran présente une répartition des anomalies par gravité et une répartition des interventions par état. Il affiche une sélection des interventions à suivre, les prochaines inspections et l’activité récente.

Ces indicateurs proviennent des données enregistrées. Une intervention est considérée en retard lorsque sa date prévue est passée et qu’elle reste dans un état actif. Une anomalie ouverte correspond à une anomalie qui n’est pas résolue.

### 14.2. Tableau de bord client

Le client retrouve le nombre de ses appartements, ses signalements ouverts, les anomalies publiées à suivre et les interventions actives autorisées. Il peut rejoindre ses biens, déclarer un problème et consulter les informations partagées dans son espace.

Les indicateurs sont calculés sur ses ressources accessibles, ce qui évite de lui montrer des totaux portant sur les dossiers d’autres propriétaires.

### 14.3. Tableau de bord technicien

Le technicien voit ses interventions actives, ses missions en retard, celles terminées ou clôturées et le nombre d’appartements concernés par ses affectations. Il retrouve les missions à suivre et son activité récente à travers les notifications.

## 15. Notifications et historique des actions

### 15.1. Notifications internes

Les notifications informent les utilisateurs d’événements utiles : association d’un appartement, publication d’un rapport, nouveau signalement, réponse à une demande, affectation d’une intervention, commentaire, changement d’état et compte rendu à valider.

Chaque utilisateur dispose d’une liste personnelle avec un indicateur de lecture. Il peut marquer une notification comme lue ou marquer l’ensemble de sa liste comme lu. Une notification peut proposer un lien vers le dossier concerné.

Le compteur de notifications non lues est calculé côté serveur. L’interface l’actualise lors des changements utiles et périodiquement, toutes les trente secondes. Cette version ne propose pas de notifications mobiles push ou d’envoi de SMS.

### 15.2. Journal d’audit

Le journal réservé à l’administrateur conserve les actions importantes : connexions, créations et modifications de comptes ou de biens, enregistrements d’achats, transferts, inspections, publications, interventions, commentaires et opérations sur les pièces jointes.

Une entrée comprend l’acteur, la date, l’action, la ressource concernée et un détail éventuel. Ce journal aide à comprendre les décisions prises et les modifications réalisées. Il complète l’historique spécifique des changements d’état d’une intervention.

## 16. Écrans et ergonomie

### 16.1. Pages disponibles

| Espace | Pages principales |
| --- | --- |
| Administrateur | Tableau de bord ; clients ; techniciens ; résidences ; bâtiments ; appartements ; achats et propriétaires ; inspections ; anomalies ; signalements ; interventions ; rapports ; notifications ; journal d’activité ; profil |
| Client | Tableau de bord personnel ; mes biens et leur détail ; inspections publiées ; rapports ; mes signalements ; suivi des interventions ; notifications ; profil |
| Technicien | Tableau de bord personnel ; mes interventions et leur détail ; compte rendu ; notifications ; profil |
| Accès au compte | Connexion ; activation ; mot de passe oublié ; réinitialisation |

### 16.2. Fonctionnalités communes de l’interface

La navigation latérale est adaptée au rôle. Le fil de navigation indique la rubrique actuelle. Une recherche dans l’en-tête dirige vers les biens accessibles ou les interventions du technicien.

Les listes comprennent une recherche textuelle, une pagination et, lorsque le module possède un état, un filtre par statut. Les résidences, appartements et techniciens proposent une présentation en cartes ou en tableau. Les boutons et liens conduisent aux fiches de détail et aux dossiers associés.

Les formulaires indiquent les champs obligatoires, contrôlent les formats et affichent les erreurs de validation. Des messages confirment l’enregistrement ou expliquent un refus. Des états de chargement et des écrans sans résultat accompagnent les recherches et les listes vides.

Les suppressions demandent une confirmation. Le serveur peut encore les refuser si une ressource est utilisée par d’autres données. Le parcours privilégie ainsi la conservation des liens et de l’historique.

L’interface est responsive : le menu latéral devient un menu ouvrable sur mobile et les blocs se réorganisent selon la largeur disponible. Les couleurs et badges rendent les statuts et priorités plus faciles à distinguer, tout en conservant un libellé textuel.

## 17. Architecture technique

### 17.1. Organisation générale

L’application suit une architecture en trois parties : une interface de présentation, une API métier et une base de données. Le stockage des fichiers est séparé de la base relationnelle.

```text
Navigateur : React + TypeScript
             |
             v
Serveur web : Nginx
             |
             v
API : FastAPI / Python
             |
             +----> PostgreSQL : données métier et droits
             |
             +----> Volume privé : photos et documents
             |
             +----> SMTP : invitations, si configuré
```

### 17.2. Technologies utilisées

| Composant | Technologie et rôle |
| --- | --- |
| Interface | React et TypeScript pour les pages, formulaires et interactions |
| Construction du frontend | Vite pour le développement et le build de production |
| Présentation | Tailwind CSS et styles personnalisés ; icônes Lucide |
| Navigation | React Router pour les pages des trois espaces |
| Serveur métier | Python avec FastAPI pour l’authentification et les opérations métier |
| Validation | Pydantic pour les données reçues par l’API |
| Base cible | PostgreSQL 17 dans l’environnement Docker |
| Accès aux données | SQLAlchemy pour les modèles et requêtes |
| Migrations | Alembic pour créer et faire évoluer le schéma |
| Fichiers et PDF | Pillow, pypdf et ReportLab pour la validation et la génération |
| Exécution | Docker Compose pour démarrer les services ensemble |
| Vérification | Pytest pour l’API et Playwright pour les parcours Chrome |

SQLite est aussi pris en charge pour les tests rapides et un développement local sans serveur PostgreSQL. Il ne remplace pas PostgreSQL comme base cible de l’installation Docker.

### 17.3. Organisation des sources

Le dossier `frontend/src/pages` contient les pages et les formulaires. Les appels réseau authentifiés sont regroupés dans `frontend/src/api.ts`.

Dans le backend, les modèles sont dans `models.py`, les autorisations dans `access.py`, l’authentification dans `auth.py` et les opérations métier dans `api.py`. Les fichiers privés sont traités dans `files.py`, les rapports dans `reports.py` et les transitions, notifications et envois SMTP dans `services.py`.

Les migrations sont rangées dans `backend/alembic/versions`. Les tests API sont dans `backend/tests` et les tests navigateur dans `frontend/e2e`.

## 18. Base de données et intégrité

### 18.1. Entités métier

| Entité | Données et responsabilité |
| --- | --- |
| Utilisateur | Identité, rôle, coordonnées, activation et état du compte |
| Résidence | Nom, adresse et description de l’ensemble immobilier |
| Bâtiment | Sous-ensemble rattaché à une résidence |
| Appartement | Caractéristiques du logement et rattachement au bâtiment |
| Achat / propriété | Client, appartement, date, référence et fin éventuelle de propriété |
| Inspection | Visite, zone, responsable, observations, conclusion et publication |
| Anomalie | Défaut observé, gravité, état et appartements concernés |
| Signalement | Demande privée du client sur un de ses biens |
| Intervention | Travail, affectation, priorité, dates et compte rendu |
| Changement de statut | Historique horodaté de l’avancement d’une intervention |
| Pièce jointe | Métadonnées du fichier privé et rattachement à son dossier |
| Commentaire | Message daté sur un signalement ou une intervention |
| Rapport | Publication liée à une inspection et auteur de la publication |
| Notification | Message personnel, destination et état de lecture |
| Journal d’audit | Action importante et utilisateur à l’origine de l’action |

Des tables techniques complètent ce modèle pour les sessions, les liens d’activation ou de réinitialisation et les tentatives de connexion. Des tables d’association relient les inspections et les anomalies à leurs appartements destinataires.

### 18.2. Contraintes principales

Les contraintes assurent notamment l’unicité des emails, références et propriétaires courants, la validité de plusieurs statuts et la cohérence des relations entre entités.

Une pièce jointe ne peut pas appartenir simultanément à plusieurs dossiers. Un commentaire appartient soit à un signalement, soit à une intervention. Les clés étrangères empêchent la suppression de données encore nécessaires à d’autres dossiers.

Les achats et la consommation des liens utilisent des transactions et un verrouillage adapté à PostgreSQL. L’objectif est d’enregistrer les changements liés ensemble et de protéger les règles d’unicité lors d’opérations concurrentes.

## 19. Sécurité et confidentialité

### 19.1. Protection des comptes

Les mots de passe sont hachés avec Argon2id. Les sessions utilisent des jetons aléatoires dont une empreinte HMAC est conservée en base. Dans le navigateur, le jeton de session est stocké dans l’onglet via `sessionStorage`.

La connexion, les demandes de réinitialisation et la consommation des liens sont limitées en fréquence. Les informations sensibles de configuration, dont la clé secrète et les paramètres de connexion, sont fournies par des variables d’environnement.

### 19.2. Autorisations côté serveur

Les restrictions sont appliquées sur l’API. Le serveur contrôle le rôle et la relation entre l’utilisateur et la ressource demandée, même si une URL ou un identifiant est modifié manuellement.

Un client ne peut pas consulter les biens d’un autre propriétaire, ses signalements, ses documents ou les anomalies qui ne lui sont pas destinées. Un technicien ne peut pas consulter une intervention attribuée à un autre technicien. Ces règles sont également appliquées aux téléchargements et aux rapports PDF.

### 19.3. Publication et transfert

La publication est une condition d’accès aux inspections et anomalies côté client. La propriété courante est recalculée depuis la base, ce qui coupe les droits de l’ancien propriétaire après un transfert sans attendre l’expiration de sa session.

### 19.4. Paramètres de production

La configuration de production refuse la clé de développement, l’activation du seed de démonstration, l’absence d’un serveur SMTP et une URL publique dépourvue de HTTPS. La terminaison TLS doit cependant être mise en place dans l’infrastructure d’hébergement ; le Compose livré sert l’application localement.

Ces mécanismes constituent les protections mises en œuvre dans cette version. Ils ne représentent pas une certification de sécurité ni un audit de pénétration indépendant.

## 20. Installation, exploitation et persistance

Docker Compose démarre trois services : PostgreSQL pour la base, FastAPI pour l’API et Nginx pour l’interface compilée et la transmission des appels API. Les services possèdent des contrôles de santé et un ordre de démarrage lié à leur disponibilité.

Au démarrage de l’API, Alembic applique la migration du schéma. Le programme de démonstration peut ensuite créer les données fictives si ce mode est activé. Il ne réinsère pas les mêmes données sur une base déjà initialisée.

Deux volumes sont utilisés : un pour PostgreSQL et un pour les fichiers privés. Le redémarrage et l’arrêt normal des conteneurs conservent ces volumes. Leur suppression explicite détruirait les données correspondantes.

Les adresses prévues dans la configuration locale sont les suivantes :

| Service | Adresse |
| --- | --- |
| Application | http://localhost:8080 |
| Documentation OpenAPI | http://localhost:8000/api/docs |
| Contrôle de santé API et base | http://localhost:8000/api/health |
| Frontend en développement sans Docker | http://localhost:5173 |

Les commandes détaillées sont fournies dans le README. Un utilitaire permet de créer le premier administrateur d’une base vide en saisissant son mot de passe de manière interactive.

## 21. Démonstration fournie

Le jeu initial contient deux résidences fictives : Les Jardins d’Anfa, située à Casablanca, et Le Clos des Oliviers, située à Marrakech. Elles comprennent quatre bâtiments et seize appartements.

Le jeu comprend aussi quatre clients, dont une cliente possédant plusieurs biens, deux techniciens, douze achats, six inspections, cinq anomalies, trois signalements et six interventions dans différents états.

Cette diversité permet de parcourir les situations principales : bien disponible, client multipropriétaire, inspection publiée ou non, anomalie ouverte, intervention en retard et compte rendu à valider. L’interface affiche une indication de démonstration lorsque ce mode est activé.

| Rôle de démonstration | Compte |
| --- | --- |
| Administrateur | admin@residia.demo |
| Cliente multipropriétaire | yasmine@residia.demo |
| Autre client | mehdi@residia.demo |
| Technicien plomberie et étanchéité | amine@residia.demo |
| Technicienne structure et revêtements | nora@residia.demo |

Les identifiants et le mot de passe de démonstration sont documentés dans le README. La désactivation du seed ne supprime pas les comptes fictifs déjà créés ; une installation de production doit utiliser une base appropriée distincte de la démonstration.

## 22. Vérifications et résultats consignés

### 22.1. Tests API

La suite comprend 17 scénarios automatisés, exécutés sur SQLite temporaire et sur une base PostgreSQL dédiée. Elle couvre les achats, l’activation, l’unicité des comptes, l’isolation entre clients, les inspections, la publication et le filtrage des PDF, les signalements, les interventions, la clôture, les commentaires, les notifications et les fichiers privés.

Elle contrôle aussi les invitations expirées, la révocation des sessions, la désactivation, les transferts de propriété, la validation des formulaires, la recherche, la pagination, la limitation des tentatives de connexion, l’absence des liens de développement en production et la conservation des espaces dans les mots de passe.

Un scénario vérifie qu’un signalement lié à plusieurs interventions reste ouvert jusqu’à la clôture de la dernière intervention associée.

### 22.2. Tests navigateur

Quatre parcours Chrome sont consignés comme réussis : la navigation et la gestion d’une résidence ; le parcours achat, activation, signalement avec photo, intervention et clôture ; l’espace client sur mobile avec téléchargement du PDF ; et la création d’une inspection et d’une anomalie suivie d’une publication au client concerné.

Ces tests utilisent une instance Docker isolée avec sa propre base et ses propres fichiers. Ils n’utilisent pas de réponses métier simulées pour remplacer l’API.

### 22.3. Construction et persistance

La compilation TypeScript et le build Vite ont réussi. Le contrôle Alembic sur PostgreSQL n’a détecté aucun écart nécessitant une nouvelle migration.

La persistance a été vérifiée en enregistrant un appartement et un fichier de test, puis en recréant et redémarrant les conteneurs. La référence SQL et l’empreinte SHA-256 du fichier téléchargé sont restées identiques. Les ressources de cette sonde ont ensuite été supprimées.

Ces résultats décrivent les vérifications déjà réalisées pour cette version. La rédaction du présent rapport repose sur une revue du code et de ces résultats ; elle ne correspond pas à une nouvelle campagne complète de tests.

## 23. Exemple de fonctionnement de bout en bout

Une cliente achète un appartement dans la résidence Les Jardins d’Anfa. L’administrateur enregistre son achat et utilise son email pour retrouver son compte ou en créer un. Si nécessaire, la cliente reçoit un lien d’activation et choisit son mot de passe.

Après connexion, elle consulte son appartement dans « Mes biens ». L’administrateur planifie ensuite une inspection manuelle de la façade. Il sélectionne les appartements concernés, documente les observations, ajoute une anomalie d’humidité et joint des photos.

Lorsque l’inspection est terminée et sa conclusion renseignée, il publie le rapport. La cliente reçoit une notification et peut télécharger le PDF filtré pour ses biens.

Si une réparation est nécessaire, l’administrateur crée une intervention depuis l’anomalie, choisit une priorité, affecte un technicien et précise une date. Le technicien retrouve la mission, commence le travail, ajoute ses photos avant/après et rédige son compte rendu.

L’intervention passe à l’état terminé. L’administrateur examine les éléments transmis puis clôture le dossier ou demande une reprise. La cliente suit l’avancement dans son espace. L’historique permet ensuite de retrouver le constat initial, le travail demandé, les échanges et la validation finale.

Un autre parcours commence directement par un signalement de la cliente, par exemple une fuite dans la cuisine. Le même suivi de maintenance s’applique après l’examen du signalement.

## 24. Limites connues et évolutions envisageables

La version actuelle fournit le fonctionnement central de suivi immobilier et de maintenance. Certaines limites doivent être conservées dans sa présentation :

- Les inspections et anomalies restent entièrement manuelles ; l’intégration drone ou IA est une évolution future.
- Les rapports PDF reflètent les données publiées courantes et ne sont pas des archives signées immuables.
- Les options de certains formulaires sont limitées à 1 000 éléments par catégorie ; un parc plus important nécessiterait une recherche distante dans ces sélecteurs.
- Le compteur de notifications est actualisé périodiquement ; il n’existe pas de système de SMS ou de notifications push mobiles dans cette version.
- L’envoi SMTP est prévu dans le code, mais sa livraison avec un fournisseur externe n’a pas été exercée lors des vérifications consignées. Il n’existe pas de file de reprise automatique des emails.
- Les vérifications navigateur portent sur Chrome ; aucune campagne complète Safari/Firefox ou de tests de charge n’est consignée.
- La livraison ne comprend pas d’authentification multifacteur, d’antivirus externe, de sauvegarde automatisée ou de supervision hébergée.

Les évolutions possibles comprennent l’archivage versionné des rapports, des sauvegardes automatisées, une recherche adaptée à un grand parc, des notifications supplémentaires et, dans une phase distincte, l’intégration d’une source externe d’inspection. Ces points décrivent des pistes de développement et ne doivent pas être présentés comme des fonctions déjà disponibles.

## 25. Livrables et documents de référence

Le projet contient les sources complètes de l’interface et de l’API, la migration initiale, les données fictives, les fichiers Docker, un exemple de configuration, les tests et les documents de lancement et de vérification.

Les principaux documents à consulter sont :

- `README.md` pour les commandes exactes, les comptes de démonstration et les paramètres d’environnement.
- `docs/architecture.md` pour les relations principales et le cycle des interventions.
- `docs/verification.md` pour le détail des tests et leurs résultats consignés.
- `docs/rapport_projet.md` pour la présente description complète du projet.

Résidia réunit ainsi les dossiers de propriété, les constats d’inspection et le traitement des demandes dans une même application. La séparation entre propriétaire, administrateur et technicien organise les responsabilités, tandis que les contrôles d’accès et les historiques encadrent la consultation et le suivi des données.
