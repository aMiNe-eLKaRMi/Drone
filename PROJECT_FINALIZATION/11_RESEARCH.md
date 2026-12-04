# 11 — Recherches (sources officielles)

Date : 30 nov. 2026. Seules des requêtes génériques ont été envoyées : aucun code, aucune donnée ni aucun secret du projet.

| Sujet | Source | Ce qu'elle établit | Usage dans le projet |
|---|---|---|---|
| Héritage de `add_header` dans nginx (ISS-27) | [nginx — ngx_http_headers_module](https://nginx.org/en/docs/http/ngx_http_headers_module.html) ; [ticket nginx #595](https://trac.nginx.org/nginx/ticket/595) | Les directives sont héritées « si et seulement si » le niveau courant n'en définit aucune. `add_header_inherit` n'existe qu'à partir de 1.29.3. | L'image est en nginx 1.28, d'où le fichier `security_headers.conf` inclus dans le `server` **et** dans `location /`. |
| Gazebo, OGRE2 et D3D12 sous WSL (ISS-02) | [gz-rendering #662](https://github.com/gazebosim/gz-rendering/issues/662) ; [Open Robotics — WSLg with GPU support (Garden/Harmonic)](https://discourse.openrobotics.org/t/wslg-with-gpu-support-available-on-latest-version-of-gazebo-garden-and-harmonic/48128) | Plantages et incompatibilités d'OGRE2 avec le pilote D3D12 de WSL. **Aucune** publication ne décrit une fuite par image. | Cause établie par nos propres mesures (03 §2). Aucune source n'est citée comme preuve de la fuite. |
| Pilote Mesa d3d12 | [MR Mesa !8150](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/8150) | Correctif d'une fuite de ressource (Coverity) dans d3d12 : il existe des fuites connues dans ce pilote. | Piste d'une mise à niveau de Mesa, non appliquée. |
| Vitest | [GHSA-5xrq-8626-4rwp](https://github.com/advisories/GHSA-5xrq-8626-4rwp), [GHSA-82fw-gwwq-j7x9](https://github.com/advisories/GHSA-82fw-gwwq-j7x9), [GHSA-qxg6-89mg-rqv8](https://github.com/advisories/GHSA-qxg6-89mg-rqv8), [GHSA-85c8-ppgw-ccpr](https://github.com/advisories/GHSA-85c8-ppgw-ccpr) (via `npm audit`) | Avis touchant Vitest < 4.1.12 et tinypool < 2.1.2 | Passage à vitest 4.1.12, publié le 15 oct. 2026 (`npm view vitest time`) |
| Dépendances Python | Base PyPA/OSV via `pip-audit` | Backend : 0 avis. `uas_sim` : 8 paquets avec avis. | ISS-25 |

## Points vérifiés localement plutôt que supposés

- **Repère caméra optique** : vérifié sur des poses réelles de vol (ISS-06), pas déduit de la documentation.
- **Modèle chargé en vol** : `yolo.log` des vols du 30 nov. montre `yolo_saada_ft1.pt`.
- **Rendu actif** : `ogre2.log` (`GL_RENDERER`) indique llvmpipe ou D3D12/RTX 4060 selon le mode.
