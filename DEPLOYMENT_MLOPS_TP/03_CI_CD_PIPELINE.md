# 03 – Pipeline CI/CD

Fichiers : `.github/workflows/ci-cd.yml` et `deploy-azure.yml`.

```mermaid
flowchart LR
  Q[quality] --> S[simulator]
  Q & F[frontend] & T[tests] & B[tests-backend] & I[integration] & S --> N[sonarqube]
  N --> TR[training] --> P[performance] --> D[deploy + smoke tests]
```

Un job ne démarre que si tous ceux dont il dépend ont réussi.

| Job | Contenu | Machine |
|---|---|---|
| quality | Ruff, Black ; erreurs graves sur le code historique | GitHub |
| frontend | ESLint, TypeScript, Vitest, build | GitHub |
| tests | inférence, MLOps, supervision, performance | GitHub |
| tests-backend | API, avec couverture | GitHub |
| integration | migrations et scénarios sur PostgreSQL 17 | GitHub |
| simulator | navigation, simulation, Simulator Executor, sans vol | locale |
| sonarqube | 3 analyses, 3 Quality Gates | locale |
| training | entraînement si nécessaire, comparaison, export du champion | locale, GPU |
| performance | images Docker, smoke tests, Playwright, JMeter, paquet | locale |
| deploy | OIDC, App Service, smoke tests | GitHub |

| Déclencheur | Effet |
|---|---|
| push sur `feat/**` | tout, sauf le déploiement |
| push sur `main` | tout, puis déploiement automatique |
| pull request | jobs hébergés par GitHub seulement |
| manuel | mode d'entraînement au choix, déploiement demandé ou non |

Une seule exécution par branche à la fois. Le paquet validé est gardé 90 jours et sert au retour arrière.

## Problèmes rencontrés pendant les vraies exécutions

| Problème | Correction |
|---|---|
| 30 tests du simulateur en échec : modèles 3D absents d'un clone | liens vers les fichiers locaux, empreinte comparée à celle de Git |
| Quality Gate AppDrone à 38 % : chemins de couverture d'une autre machine | chemins relatifs |
| puis à 78,7 % : code récent peu testé | 19 tests sur les propositions de classification, migrations mesurées : 80,6 % |
| Gate du simulateur à 0 % : couverture jamais transmise | `pytest-cov` ajouté à côté de l'image, 7 tests sur la file des missions : 80,9 % |
| Téléchargement du modèle de 33 Mo estimé à 15 minutes | transmission locale entre deux jobs, avec SHA-256 |
| EXP-5 et EXP-6 bloquées pour une mauvaise raison : `nvidia-smi` introuvable par le runner | chemin ajouté ; les deux expériences ont été refaites |
| Échanges avec GitHub coupés (ETIMEDOUT) | jusqu'à 5 essais ; modèle et couverture du simulateur transmis sur la machine locale ; les envois sans rôle de validation ne bloquent plus |
| JMeter à 845 ms sur `main` : un rendu Blender d'un autre projet avait démarré sur le PC ([mesures](evidence/jmeter/charge_exterieure.txt)) | attente d'un processeur calme avant la mesure, 10 minutes au plus ; seuils inchangés |
| Runner local incapable de télécharger `actions/checkout` pendant une coupure (exécution 50569729488, tentative 1) | cache local des actions, fonction officielle du runner (`ACTIONS_RUNNER_ACTION_ARCHIVE_CACHE`) |
| Envoi du modèle à chaque exécution : plus de 15 min sur une connexion lente, elkarmi.com ralenti pendant ce temps | export unique par version ; modèle envoyé une seule fois, retrouvé par son empreinte, vérifié avant le déploiement |
| Changement d'hyperparamètres perdu quand une exécution est annulée | comparaison avec le dernier commit réellement entraîné |
| Contrôle lancé 1 s après le déploiement, Azure servait encore l'ancien modèle | attente de la version déployée, reconnue par l'empreinte du modèle et le commit ; échec si elle n'arrive pas en 5 min |
| Application Azure vide en redémarrage permanent, quota gratuit épuisé | commande de démarrage posée par le déploiement, pas à la création |

Aucune exclusion n'a été ajoutée aux projets AppDrone et simulateur. Pour le code du TP, quatre scripts qui exigent le GPU sont hors couverture, comme `train.py` dans le TP.

Sources : [déploiement App Service](https://learn.microsoft.com/en-us/azure/app-service/deploy-github-actions), [Quality Gate « Sonar way »](https://docs.sonarsource.com/sonarqube-server/quality-standards-administration/managing-quality-gates/introduction-to-quality-gates).
