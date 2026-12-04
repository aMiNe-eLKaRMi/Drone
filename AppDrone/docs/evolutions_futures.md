# Évolutions prévues après Résidia V2

Ces fonctions ne sont pas développées dans cette livraison.

## Carte et localisation

Les adresses structurées, les couples latitude/longitude facultatifs des résidences et bâtiments et les références stables des bâtiments et zones préparent une carte. Les valeurs géographiques suivent latitude/longitude en degrés ; une intégration future devra expliciter WGS84 dans son contrat d’échange et traiter les biens sans coordonnées. Elle pourra réutiliser les autorisations et les identifiants existants, puis afficher des marqueurs uniquement pour les lieux renseignés.

La saisie manuelle actuelle n’effectue aucun géocodage, aucune requête cartographique et aucune conversion vers un système local. Aucun composant de carte, bouton factice ou bibliothèque cartographique n’a été ajouté. Les coordonnées d’un appartement ou d’une zone ne sont pas inventées à partir de celles du bâtiment.

Pour un prototype 3D ultérieur, prévoir des champs séparés pour la position locale, les unités, le référentiel (`coordinate_frame`) et la transformation vers le référentiel géographique. Ne pas utiliser les champs latitude/longitude pour stocker des mètres ou des coordonnées de caméra.

## Incidents regroupés

Un incident commun pourra réunir plusieurs signalements et anomalies, avec un suivi technique partagé. Les échanges et pièces privés de chaque client devront conserver leurs droits actuels ; l’appartenance à l’incident ne rendra pas tous les dossiers visibles aux autres propriétaires. Les demandes de reprise existantes ne constituent pas ce regroupement.

## Équipements et maintenance préventive

Une phase suivante pourra ajouter un registre des équipements, leur localisation dans une zone, les garanties, les périodicités et la génération d’interventions préventives. Cette phase devra définir le traitement des reports et les règles de création pour éviter les doublons d’occurrences. Aucun planificateur préventif n’est fourni actuellement.

## Drone et analyse IA

Les données de provenance réservées dans les inspections permettront de rattacher ultérieurement un relevé externe. Le futur connecteur devra identifier la mission, les fichiers, le référentiel et la provenance du résultat. Les anomalies proposées par un système externe devront passer par la validation humaine existante avant publication. Il n’existe dans cette version aucun pilotage, ROS2, PX4, Gazebo, import de mission ni analyse IA.
