# 08 – Sécurité

## Vérifié

| Contrôle | Résultat |
|---|---|
| `/predict` et `/metrics` sans identifiants | 401 |
| Service d'inférence hors développement sans secrets de 32 caractères | refuse de démarrer (test) |
| `/metrics` de l'API sans jeton configuré | 404 |
| Photo envoyée sans HTTPS hors de la machine | refusée (test) |
| Runner local : autre utilisateur, autre dépôt ou pull request | refusés par un contrôle installé hors du dépôt |
| File du Simulator Executor | jamais deux simulations à la fois (test) |
| MLflow, Prometheus, Grafana, SonarQube, exporteur | utilisés en local, non publiés sur Internet |
| Azure | OIDC, aucune clé stockée, rôle limité à une application, HTTPS obligatoire, FTP fermé (vérifié en ligne) |

Les secrets sont dans `~/.config/residia-mlops/` (droits privés), jamais dans Git. JMeter les lit dans un fichier temporaire.

## Risques restants

| Risque | Conseil |
|---|---|
| Pas de protection de branche (offre gratuite, HTTP 403) : le pipeline bloque le déploiement, mais pas un push direct sur `main` | offre GitHub Education, ou règle d'équipe |
| Trois autres personnes ont accès au dépôt | le runner n'accepte que le propriétaire ; ne pas l'élargir |
| `elkarmi.com` tourne en mode développement : documentation de l'API et comptes de démonstration publics | désactiver avant un usage réel |
| La limite de connexion derrière Nginx est partagée entre visiteurs | transmettre la vraie adresse du client |
| Mots de passe de production dans un fichier local | les déplacer dans un gestionnaire de mots de passe |

Source : [GitHub, utilisation sûre des runners](https://docs.github.com/en/actions/reference/security/secure-use).
