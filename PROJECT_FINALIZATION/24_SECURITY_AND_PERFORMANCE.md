# 24 — Sécurité et performances (Phases 9 et 10)

Date : 1er déc. 2026. Statut : contrôles d'exposition, d'en-têtes, de rôles et de secrets **faits**. Mise à jour des dépendances de `uas_sim` : **non faite** (§3). Mesures de performance : §4.

## 1. Exposition réseau (mesurée avec `ss -ltnp` et `docker ps`)

| Service | Écoute | Verdict |
|---|---|---|
| AppDrone production (web, API) | `127.0.0.1:8080`, `127.0.0.1:8000` | Local seulement |
| Pile isolée (web, API) | `127.0.0.1:8081`, `127.0.0.1:8001` | Local seulement |
| Exécuteur Saada | `127.0.0.1:8765`, requêtes signées HMAC avec horodatage et nonce | Local seulement |
| Bases PostgreSQL | port interne au réseau Docker (5432), non publié | Non exposées |
| `uas_sim`, `uas_sim_repair` | réseau hôte, aucun service web | — |
| **Hors projet** : conteneurs Hadoop `namenode`, `datanode`, `resourcemanager` | **`0.0.0.0:9000`, `9870`, `9864`, `8088`** | **Exposés sur toutes les interfaces.** Ils n'appartiennent pas à AppDrone ; je n'y ai pas touché. Recommandation : les lier à `127.0.0.1` dans leur propre fichier Compose. |

Aucune exposition publique d'AppDrone n'a été configurée.

## 2. Application

| Contrôle | Résultat |
|---|---|
| En-têtes (8080) | CSP stricte : `default-src 'self'`, avec seulement `'wasm-unsafe-eval'` et `blob:` pour le modèle 3D (ISS-34). `X-Frame-Options DENY`, `nosniff`, `Referrer-Policy no-referrer`, `Permissions-Policy`. |
| Rôles des nouvelles routes | Galerie archivée, carte reconstruite, sessions conservées : **administrateur seulement**. Client et technicien reçoivent 403 (tests backend). |
| Actions administratives | Arrêt de session conservée (réussi ou refusé), perte SITL, clôture : journalisés dans `audit_logs` et dans `lifecycle.jsonl`. |
| Fichiers servis | Chemins validés par expression régulière et confinés à leur racine ; DataSum monté en lecture seule ; SHA-256 vérifié avant envoi. |
| Secrets | `.env` ignoré par Git dans les deux dépôts ; aucun fichier de secret suivi. Le secret de l'exécuteur est monté en lecture seule. |
| Dépendances | Frontend : `npm audit` 0 vulnérabilité (30 nov.). Backend : aucune vulnérabilité connue (pip-audit, 30 nov.) ; aucune dépendance ajoutée (la carte est lue sans numpy). |
| Production | Toujours en `ENVIRONMENT=development` + `DEMO_SEED=true`. Passer en production exige HTTPS et un SMTP réel, que je n'invente pas. Le modèle de configuration est décrit en §5. |

## 3. Conteneur `uas_sim` (ROS 2 Humble, PX4 1.15.2, Gazebo Harmonic)

État du 30 nov. : 8 paquets vulnérables sur 125 :
- paquets système Ubuntu 22.04 utilisés par ROS : cryptography 3.4.8, lxml 4.8.0, protobuf 3.12.4, pygments 2.11.2, pytest 6.2.5, zipp 1.0.0 ;
- paquets installés par pip : pillow 12.3.0, filelock 3.32.3.

**Non mis à jour** dans ce cycle. Construire une image de test séparée exige plusieurs Go de RAM et de disque. Cela entrerait en conflit avec les vols et les 50 cycles de démarrage, qui réclament 10,5 Go libres. L'image de test sera construite **à part** (`uas/sim_stack:security-test`) et validée par la suite de tests et un vol, sans remplacer l'image en service.

Risque réel : faible pour l'instant. Le conteneur n'expose aucun service réseau ; ces bibliothèques ne traitent que des données locales.

## 4. Performances mesurées

| Mesure | Valeur |
|---|---|
| Planification du retour (24 cas, charge 80 %) | médiane 2,3 s, p95 4,1 s, maximum 6,0 s (avant : 7,9 / 69,8 / 73,0 s) |
| En vol | 0,78 s (stable) ; 1,24 s (capteurs) |
| Galerie archivée | image 72 Ko en 5 ms ; miniature 4,7 Ko en 28 ms |
| Inférence YOLO (RTX 4060) | 8,7 ms médiane (lot de 1) ; 132 images/s (lots de 64) ; 2,8 Go de mémoire GPU |
| Démarrage au sol (diagnostic léger) | ≈ 130 s par cycle ; prévol en 5,3 à 6,7 s ; 22 Mo par cycle |
| Mémoire en vol | Gazebo 3,4 Go ; YOLO +0,8 Go à la première inférence ; garde à 3 500 Mo |

## 5. Configuration de production sécurisée (à appliquer par l'utilisateur)

Rien n'est inventé ni appliqué :

```
ENVIRONMENT=production         # masque OpenAPI, exige SECRET_KEY >= 32 caractères aléatoires
DEMO_SEED=false
FRONTEND_URL=https://<votre domaine>
SMTP_HOST=<votre serveur> SMTP_PORT=587 SMTP_STARTTLS=true SMTP_USERNAME=... SMTP_PASSWORD=...
```

Ajouter aussi un proxy HTTPS devant `127.0.0.1:8080`, avec un certificat du domaine.

## 6. Reste à faire

- Image de test de `uas_sim` avec dépendances à jour, puis tests et un vol.
- Mesure de la mémoire du navigateur pendant un usage prolongé de la vue 3D (Phase 10), hors période de vol.
