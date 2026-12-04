# 12 — Bilan de finalisation

> **Correction (1er déc. 2026).** Ce bilan du 30 nov. présentait la finalisation comme terminée. C'était **inexact** : le modèle 3D ne se chargeait plus sur l'application réellement utilisée (8080), à cause de ma propre CSP (ISS-27 → **ISS-34**), et les tests ne le détectaient pas. La reprise du 30 nov. au 1er déc. a corrigé ce problème et 12 autres (ISS-34 à ISS-50), et déployé la production locale. Elle laisse aussi des points **ouverts**. Le bilan à jour est dans **`17_FINAL_ACCEPTANCE_REPORT.md`** ; le texte ci-dessous est conservé tel quel, comme trace historique.

Date : 30 nov. 2026. Détail : `02_ISSUES_TRACKER.md` (ISS-01 à ISS-33) et documents 03 à 11. Tout ce qui est marqué « corrigé » a été exécuté et mesuré.

## 1. Ce qui fonctionne maintenant (preuves)

| Domaine | État | Preuve clé |
|---|---|---|
| Fuite mémoire Gazebo (ISS-02) | **Mitigée et validée** | Cause : pilote Mesa/D3D12 de WSL, environ 1,4 Mo par image, indépendant de la résolution. Rendu logiciel : **0 Mo/min sur 31 min**, 16 Mo/min en vol, contre 310–325 en GPU. |
| IA (ISS-05) | **Évaluée réellement** | Vérité terrain Blender. mAP50 : 0,0021 (ancien modèle) → **0,690** (`yolo_saada_ft1.pt`, chargé en vol). |
| Localisation 3D (ISS-06/31) | **Corrigée, confirmée en vol** | Rejeu de 120 cas : 100 % < 0,5 m, normale à 2,8° en médiane. 1re candidate réelle à **0,216 m** de la façade. |
| Parcours de bout en bout (ISS-22) | **Validé (pile isolée)** | Spec A : vol réel, 1 sortie, H à 0,016 m. Spec B : revue humaine → validation → publication → PDF client → intervention. |
| Exécuteur (ISS-09/10/11) | Corrigé | Loopback, instance unique, remise en service après redémarrage |
| Sécurité web (ISS-27/16/25) | Corrigé | En-têtes CSP et anti-clickjacking sur toutes les pages (production aussi). OpenAPI masqué en production. `npm audit` 0, `pip-audit` backend 0. |
| Couverture du rez-de-chaussée (ISS-19) | Améliorée | Médiane 0,568 → 0,867 ; limite physique sans nacelle |
| Pré-contrôle des ressources (ISS-28) | Nouveau | Refus avant démarrage ; seuil calibré sur un vol réel (10 500 Mo) |
| Tests | Tous verts | Simulateur 404, ROS 72, backend 69, Vitest 11, navigateur 5 + specs A et B |

## 2. Limites restantes (non masquées)

1. **Profil capteurs (EKF2)** : il vole et se pose réellement sur le H (vérité terrain à 0,020 m). Mais l'atterrissage n'est pas confirmable sur la hauteur estimée (erreur verticale jusqu'à 1,36 m), et il n'a pas encore volé sur des points d'inspection (ISS-29).
2. **IA sur images simulées uniquement**, avec un seul générateur de scène, et un rappel de 0,28 au-delà de 8 m (04).
3. **Revisites** : la 1re candidate réelle n'a pas pu être revisitée, à juste titre (dalle de balcon en saillie). Les défauts situés au-dessus d'un balcon restent non revisitables sans autre point de vue.
4. **Production locale** : elle tourne en `ENVIRONMENT=development` avec `DEMO_SEED=true`. Seul son service web a été mis à jour (ISS-27). Les correctifs du backend (ISS-16, ISS-26, ISS-33) sont validés **sur la pile isolée** et ne sont pas encore déployés en production.
5. **Conteneur `uas_sim`** : 8 paquets système avec avis de sécurité, sans service exposé.
6. **TLS et HSTS** à fournir par l'hébergement, en cas de mise en ligne.
7. **Scénarios d'échec navigateur en vol** (exécuteur coupé, perte de SITL) non rejoués.

## 3. Changements de configuration actifs (réversibles)

| Changement | Effet | Retour arrière |
|---|---|---|
| `~/.config/systemd/user/appdrone-executor.service.d/20-software-renderer.conf` | Missions de l'application en rendu logiciel (ISS-02) | Supprimer le fichier, puis `systemctl --user daemon-reload && systemctl --user restart appdrone-executor` |
| Image `residia-web` de production reconstruite | En-têtes de sécurité | Image `residia-web:before_iss27_20261130` |
| `docker-compose.test.yml` → images `:e2e` | La pile de test ne retague plus la production | `backups/…/docker-compose.test.yml.orig` |
| `inspection_params.yaml` → `yolo_saada_ft1.pt` | Nouveau modèle | `yolo_earthen_v11.pt` conservé |

Toutes les copies avant modification sont dans `PROJECT_FINALIZATION/backups/20261129_phase0/`.

## 4. Décisions qui vous reviennent

1. **Purge d'`audit_logs` en production** : 1 006 617 doublons. Procédure testée sur copie, archive vérifiée, réversible ; commandes dans 07.
2. **Commit et push** des deux dépôts (rien n'a été commité).
3. **Déploiement en production** des correctifs du backend, validés sur la pile isolée.
4. Suppression éventuelle des fichiers parasites (ISS-24).
5. Garder le rendu logiciel par défaut pour les missions de l'application (recommandé), ou revenir au GPU.

## 5. Règles respectées

- Rien n'a été supprimé : ni run, ni checkpoint (`c880868e…` intact), ni photos DataSum, ni volume, ni base.
- Aucune commande interdite n'a été utilisée.
- Aucun e-mail réel : Mailpit seulement.
- Aucune détection n'a été confirmée sans revue humaine. Les secteurs présumés ne rattachent jamais un défaut à un client.
- Aucune métrique inventée : les anciennes valeurs non mesurées sont refusées par le code (ISS-04).
