# Mise en ligne de Résidia par Cloudflare Tunnel

Résidia est publié sur **https://elkarmi.com** depuis le PC portable du projet. Tout tourne sur ce PC : front, API, base PostgreSQL, exécuteur et simulation. Un tunnel Cloudflare relie le domaine au site local, servi par Nginx sur `127.0.0.1:8080`.
Aucun port n'est ouvert sur la box ni sur Windows : c'est `cloudflared` qui ouvre une connexion sortante vers Cloudflare.

```
Navigateur ─► https://elkarmi.com ─► Cloudflare (proxy DNS + TLS)
           ─► tunnel « residia-pc » ─► cloudflared (service utilisateur WSL)
           ─► http://localhost:8080 ─► residia-web (Nginx) ─► /api ─► residia-api
           ─► exécuteur local :8765 ─► simulation PX4 / Gazebo
```

## Configuration actuelle (vérifiée le 13 déc. 2026)

| Élément | État |
|---|---|
| Domaine public | `elkarmi.com` (domaine principal, sans sous-domaine) |
| Route du tunnel | `elkarmi.com` → `http://localhost:8080` |
| DNS | CNAME proxifié vers le tunnel `residia-pc` |
| Service PC | `cloudflared-residia.service` (systemd utilisateur, WSL), actif |
| Jeton du tunnel | hors dépôt, dans un fichier `cloudflared-pc.env` en `chmod 600` |
| Cloudflare Access | **non activé** : le site est accessible publiquement, la page de connexion Résidia s'affiche directement |
| Configuration de la pile | démonstration : `ENVIRONMENT=development`, `DEMO_SEED=true` |
| Pile de tests `residia-e2e` (`:8081`) | non exposée |

## Sécurité : état réel

- Le site est **public**. Seule l'authentification de l'application protège les données. Aucune couche Cloudflare Access n'est placée devant.
- La pile tourne en configuration de démonstration. Les comptes de démo sont créés au démarrage et la documentation de l'API (`/api/docs`) est accessible.
- Le site ne contient que des données fictives de démonstration. Ne pas y saisir de données réelles dans cette configuration.
- Les liens d'activation et de réinitialisation envoyés par l'application pointent vers `http://localhost:8080` (`FRONTEND_URL`), et aucun SMTP n'est configuré.

Pour une exposition durable, il est recommandé :
1. d'activer **Cloudflare Access** sur `elkarmi.com` (application *Self-hosted*, politique *Allow* limitée aux e-mails autorisés, connexion par One-time PIN) ;
2. ou de passer la pile en production : `ENVIRONMENT=production`, `DEMO_SEED=false`, `SECRET_KEY` forte, `FRONTEND_URL=https://elkarmi.com` et un SMTP.

Ces deux changements ne sont pas appliqués à ce jour.

## Installation sur le PC (WSL)

### 1. Cloudflare (tableau de bord Zero Trust)
1. **Networks › Tunnels › Create tunnel** (type Cloudflared), nom `residia-pc`. Copier le jeton affiché.
2. Dans ce tunnel, **Public hostname** : `elkarmi.com` → service `HTTP`, URL `localhost:8080`. Cloudflare crée le CNAME. Supprimer tout ancien enregistrement A/AAAA du domaine, sinon Cloudflare répond 522.
3. Sur le domaine, désactiver **Rocket Loader**, l'**obfuscation des e-mails** et l'injection de **Web Analytics** : la CSP stricte du site bloquerait ces scripts.

### 2. Service `cloudflared`
```bash
# cloudflared installé sans sudo dans ~/.local/bin (binaire officiel Cloudflare)
mkdir -p ~/.local/bin
curl -L -o ~/.local/bin/cloudflared \
  https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
chmod +x ~/.local/bin/cloudflared

# Jeton du tunnel, hors dépôt
cp DEPLOIEMENT_CLOUDFLARE/pc/cloudflared-pc.env.example /home/amine/Project/Drone_fichiers_locaux/secrets/cloudflared-pc.env
chmod 600 /home/amine/Project/Drone_fichiers_locaux/secrets/cloudflared-pc.env
#   -> coller le jeton après TUNNEL_TOKEN=

# Service au démarrage de WSL
cp DEPLOIEMENT_CLOUDFLARE/pc/cloudflared-residia.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now cloudflared-residia.service
journalctl --user -u cloudflared-residia -f     # attendre « Registered tunnel connection »
```

Adapter les chemins `EnvironmentFile` et `ExecStart` du fichier de service si le projet est installé ailleurs.

### 3. Vérifier
```bash
systemctl --user is-active cloudflared-residia        # active
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/   # 200
curl -s -o /dev/null -w '%{http_code}\n' https://elkarmi.com/      # 200
```
Dans l'application, l'onglet Simulation doit afficher l'exécuteur en ligne : il reste local et n'est pas exposé directement.

## Fichiers du dossier

| Fichier | Rôle |
|---|---|
| `pc/cloudflared-residia.service` | service systemd utilisateur qui lance le tunnel `residia-pc` |
| `pc/cloudflared-pc.env.example` | modèle **sans valeur** du fichier contenant `TUNNEL_TOKEN` |

Le jeton réel n'est jamais versionné (`*.env` est ignoré par Git).

## Limites
- Le site n'est joignable que si **le PC est allumé**, avec Windows réveillé, WSL lancé et Docker Desktop démarré.
- Au 13 déc. 2026, Docker Desktop ne démarre pas automatiquement et rien ne lance WSL à l'ouverture de session : après un redémarrage du PC, le site ne revient pas seul.
- Cloudflare coupe une requête après 100 s ; le délai le plus long de l'application est de 90 s (appel de l'exécuteur).
- Derrière Nginx, la limitation des connexions par IP de l'API voit l'IP du conteneur `web` : elle s'applique donc globalement et non par client.

Le journal de mise en ligne (`UPDATE.md`) et l'étude TrueNAS abandonnée (`option_abandonnee_truenas/`) ont été archivés hors du dépôt le 13 déc. 2026.
