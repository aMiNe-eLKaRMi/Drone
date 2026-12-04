# 32 — Campagne globale unique : résultats et export DataSum

Mission de production `3348e5b1-0034-4311-8737-cb3cae4f30c9` (résidence entière, profil **stable**, lancée depuis AppDrone, base 8080).

## Résultats (mesurés dans le checkpoint et les `run_status.json`)

| Mesure | Valeur |
|---|---|
| Bâtiments inspectés | **16 / 16** |
| Façades | **64 / 64** |
| Étages | **56 / 56** |
| Points planifiés (plan réel) | **1 628** |
| Points validés (checkpoint) | **1 628 / 1 628**, 0 manquant |
| Photos valides | **1 628** (une par point, toutes « acceptées et décodées ») ; 4 preuves rejetées en cours de route puis remplacées |
| Runs | 16, dont 15 vols et 1 démarrage refusé sans vol (sortie 5, profondeur à 0 Hz, ISS-63) |
| Retours et atterrissages au H | **14** (erreur de 0,007 à 0,074 m) ; 1 atterrissage de sécurité hors H (sortie 8, à 117 m, ISS-64) ; tous désarmés |
| Dernier atterrissage | sortie 16 : **sur le H à 0,016 m, désarmement confirmé** |
| Durée | 1er déc. 15:10 → 2 déc. 01:39 UTC, soit 10 h 29 au total, dont **≈ 7 h 50 de campagne active** (pause demandée de 21:27 à 00:06) |
| Détections YOLO brutes | 575 |
| Anomalies candidates importées dans AppDrone | **145**, toutes « à revoir » : la revue humaine reste obligatoire |
| Inspections créées | 41, avec 1 633 pièces jointes |
| Logements | rattachement « à confirmer » pour les 1 628 photos (aucune attribution inventée) |

## Incidents pendant la campagne, tous corrigés ou documentés, sans faux succès

| Sortie | Incident | Traitement |
|---|---|---|
| Avant le lancement | La mission `f005501d` était bloquée : pont des poses Gazebo muet (ISS-60) ; `3348e5b1` restait non démarrable (ISS-59) | Corrigés, testés, déployés |
| 5 | Profondeur à 0 Hz → refus d'armer (sûr) | ISS-63 : attente d'une vraie image de profondeur, relance bornée du pont. ISS-62 : relance autorisée. |
| 8 | Trou de pose de 0,288 s → atterrissage de sécurité sur place, hors H | ISS-64 : règle de sécurité **conservée** ; reprise par la procédure hors H |
| Pause | Demandée par l'utilisateur | ISS-65 et ISS-66 : reprise de la **même** campagne |

## Export ponctuel dans DataSum

| | |
|---|---|
| Chemin WSL | `/home/amine/Project/DataSum/campagne_globale_3348e5b1/` |
| Chemin Windows | `\\wsl.localhost\FedoraLinux-44\home\amine\Project\DataSum\campagne_globale_3348e5b1` |
| Chemin Docker (API, lecture seule) | `/simulator/datasum/campagne_globale_3348e5b1` |
| Contenu | 1 628 photos + 1 628 sidecars (`metadata/`) + `index.csv` + `README.md` |
| Taille | 177 Mo (photos 174,0 Mo, sidecars 3,8 Mo) |
| Outil | `build_datasum.py`, inchangé à part 2 variables d'environnement. Il refuse la racine historique et n'écrase jamais un fichier. |
| Copie | 1 628 copiées, 0 conflit, 0 échec de vérification |
| Intégrité | SHA-256 recalculé : 0 écart avec l'index. Empreintes vues depuis le conteneur `residia-api-1` **identiques** à celles de WSL (`evidence/datasum_export/`). |
| Provenance | 15 runs de cette campagne ; 0 sidecar d'une autre mission ; aucune ancienne photo réutilisée |

Le stockage habituel des simulations est inchangé : les captures restent dans `rosbags/full_inspection_*`. Aucune redirection ni synchronisation automatique n'a été ajoutée, aucun volume n'a été remplacé, et l'architecture n'a pas été modifiée.

## ⚠ Constat sur les photos historiques de DataSum

Au moment de l'export, la racine `/home/amine/Project/DataSum` était **vide**. Son contenu, 1 628 photos historiques avec index, métadonnées et README, a disparu le 1er déc. à **14:41:51**. Ma session était alors arrêtée, et les conteneurs ne montent DataSum qu'en lecture seule. Je n'ai rien restauré sans votre accord.

Copies retrouvées, en lecture seule :
- `C:\Users\elkarmi\Documents\DataSum` : copie plus ancienne du 28 nov. 12:21 (1 584 photos, index, metadata, `Resultat_YOLO`) ;
- `Autonomous-Drone-Inspection/rosbags/ai_eval_20261129/` : les 1 628 noms de photos historiques (jeu d'évaluation IA).

`build_datasum.py`, avec la mission par défaut `c880868e`, peut reconstruire le jeu historique **si** les images source des runs existent encore. Sinon, une restauration depuis ces copies, vérifiée par SHA-256, est possible **sur votre décision**.
