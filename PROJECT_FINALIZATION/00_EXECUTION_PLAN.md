# 00 — Plan d'exécution

Ordre fixé par les dépendances et le risque. Chaque étape va jusqu'à sa preuve avant de passer à la suivante.

| Ordre | Étape | Problèmes | Pourquoi cet ordre |
|---|---|---|---|
| 0 | Sauvegarde et protection | ISS-01, ISS-21 | préalable à tout |
| 1 | Corrections rapides et sûres : tests cassés, collecte pytest, exécuteur sur une interface restreinte, unicité, montages au redémarrage | ISS-12, ISS-14, ISS-09, ISS-11, ISS-10 | aucun vol nécessaire ; réduit le risque |
| 2 | Tests du paquet ROS | ISS-13 | fiabilise la suite avant les gros chantiers |
| 3 | Intégrité IA : étiquetage de la Table 4, jeu d'évaluation à partir de la vérité terrain Blender, évaluation réelle de YOLO | ISS-04, ISS-05 | sans vol |
| 4 | Localisation 3D des détections | ISS-06 | nécessite le jeu d'évaluation (3) |
| 5 | Fuite mémoire Gazebo : recherche, essais isolés au sol, vol d'endurance | ISS-02, ISS-03 | long ; GPU exclusif |
| 6 | Base de données : analyse et procédure d'archivage d'`audit_logs` (base isolée), index | ISS-08 | purge principale soumise à accord |
| 7 | Web : tests unitaires frontend, parcours de bout en bout vol → rapport → client, scénarios d'échec | ISS-17, ISS-22, ISS-23 | après stabilisation du vol |
| 8 | Navigation par capteurs (profil expérimental) | ISS-07 | le plus risqué ; ne casse pas le mode stable |
| 9 | Rez-de-chaussée, duplication de code | ISS-19, ISS-20 | — |
| 10 | Sécurité et préproduction | ISS-16, ISS-25 | — |
| 11 | Documentation et validation finale | ISS-15, ISS-18 | — |

**Contraintes d'exécution.**
- Une seule tâche lourde à la fois sur la machine (16 Go RAM, une RTX 4060) : jamais d'entraînement ou de tests navigateur pendant un vol.
- `CURRENT_PROGRESS.md` est mis à jour après chaque étape.
