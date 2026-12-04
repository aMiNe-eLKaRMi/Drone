# FINAL_DEPENDENCY_SECURITY_REPORT — audit des dépendances (4 déc. 2026)

Outils : `pip-audit` 2.10.1 (bases PyPI/OSV) et `npm audit`. Les listes de paquets ont été extraites des conteneurs réellement en service, et pas seulement des fichiers de dépendances.

## 1. AppDrone

| Périmètre | Résultat | Action |
|---|---|---|
| `backend/requirements.txt` (résolu) | aucune vulnérabilité connue | — |
| Image API en service (`pip list` du conteneur, Python 3.12.16) | seul **pip 25.0.1** est concerné (PYSEC-2026-196, -1795, -1796, -2875, -2876, -3721 ; corrigé en 26.2) | `backend/Dockerfile` : `pip install --upgrade "pip>=26.2"` avant les dépendances. pip est un outil de construction ; l'application ne l'appelle jamais. |
| Frontend npm (production et développement) | **0 vulnérabilité**, y compris après l'ajout de `jsdom` et `@testing-library/react` (tests seulement) | — |
| Images de base | `python:3.12-slim`, `node:22-alpine` (construction), `nginx:1.28-alpine` | à jour lors de la reconstruction |

## 2. Simulateur (`uas/sim_stack`)

Image actuelle (`latest`, 6 semaines) : 128 paquets Python, **123 alertes réparties sur 12 paquets**.

| Paquet | Version | Origine | Correctif |
|---|---|---|---|
| torch | 2.7.1 | pip (YOLO) | **retiré** de la nouvelle image (inutile depuis le retrait de YOLO) |
| filelock | 3.32.3 | dépendance de torch | retiré avec torch |
| pillow | 12.3.0 | pip | correctif 13.0.0 indisponible pour Python 3.10 (ROS Humble) : 12.3.0 est la dernière version possible ; risque faible (images locales de confiance uniquement) |
| setuptools | 79.0.1 | pip | volontairement bloqué sous la version 80 (compatibilité colcon/ROS Humble) : risque accepté, outil de construction seulement |
| cryptography 3.4.8, lxml 4.8.0, pip 22.0.2, pygments 2.11.2, pytest 6.2.5, wheel 0.37.1, zipp 1.0.0, protobuf 3.12.4 | — | paquets **Ubuntu 22.04 (apt)** utilisés par ROS Humble | pas de mise à niveau pip par-dessus les paquets système (risque de casser ROS) ; mises à jour de sécurité apt intégrées à la reconstruction |

Exposition : le conteneur simulateur n'écoute que sur le réseau local Docker et n'est pas publié sur Internet ; ces bibliothèques ne traitent pas d'entrée externe non fiable.

**Reproductibilité** : la reconstruction a révélé un `git clone` non épinglé de `ros_gz` (branche `humble`, qui exige maintenant `marine_acoustic_msgs`). Il est désormais épinglé sur la version validée **0.244.27**.

Nouvelle image : `uas/sim_stack:capture_only_20261204` (construction en cours). `latest` reste en service jusqu'à la validation : 12 démarrages et 1 vol.

## 3. Secrets

- Aucune clé dans les fichiers versionnés ; `.env.example` sans valeur.
- `sonar_scan.sh` : le jeton SonarQube passait en argument de `curl -u` et apparaissait donc dans `ps`. Il est maintenant transmis par l'entrée standard (`curl -K -`).
- Les identifiants d'organisation Groq sont masqués dans les messages d'erreur et dans le journal du banc d'essai déjà écrit.

## 4. Statut

| Élément | Statut |
|---|---|
| Audit AppDrone | VALIDÉ |
| Correctif pip de l'image API | PARTIELLEMENT VALIDÉ (Dockerfile corrigé ; image à reconstruire au déploiement) |
| Image simulateur corrigée | NON VALIDÉ (construction puis 12 démarrages et 1 vol à faire) |
