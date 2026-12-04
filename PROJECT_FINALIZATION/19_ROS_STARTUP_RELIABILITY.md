# 19 — Fiabilité du démarrage ROS / PX4 (Phase 2 ; ISS-03, ISS-41, ISS-50, ISS-58)

Date : 1er déc. 2026. Statut : **série de 50 cycles en cours** (résultats en §4) ; **4 causes distinctes identifiées**, dont une corrigée et prête à appliquer.

## 1. Méthode

- **Cycle** : démarrage complet de la pile (Gazebo, PX4, MAVROS, ponts caméra, navigation, YOLO), prévol de communication, puis arrêt contrôlé. Le drone **n'est jamais armé** (`SAADA_GROUND_DIAGNOSTIC=1`). Ce n'est pas une mission complète.
- **Mode léger** (`SAADA_GROUND_DIAGNOSTIC_LIGHT=1`) : la carte en lecture seule est liée physiquement au lieu d'être copiée, et la capture GNSS est omise. Résultat : environ 22 Mo par cycle au lieu de 1,2 Go.
- **Outils** :
  - `scripts/analysis/startup_cycles.sh` : la série est reprenable, s'arrête si C: tombe sous 60 Go ou si l'exécuteur tourne, et vérifie que l'hôte est propre avant et après chaque cycle ;
  - `classify_startup_cycle.py` : le verdict vient des preuves du run (prévol réussi ou refusé, étape atteinte, nœuds muets, blocage), jamais d'une durée ;
  - une sonde enregistre l'état réel des topics Gazebo et ROS si le prévol reste bloqué plus de 30 s.
- Pendant la série, l'exécuteur est arrêté : aucune mission ne peut démarrer en parallèle.

## 2. Situation de départ (runs existants, du 20 nov. au 1er déc.)

37 démarrages : **35 prévols réussis** (médiane d'attente 5,7 s, maximum 6,6 s), **2 refus** (5,4 %). Les deux refus d'armement étaient corrects.

## 3. Causes distinctes observées

| # | Symptôme | Preuve | Cause | Traitement |
|---|---|---|---|---|
| 1 | Nœud `communication_preflight` lancé mais **muet** ; armement refusé après 120 s | `…002601` : aucune ligne du processus `python3-8` | Le nœud ne termine pas son initialisation (blocage avant son premier journal) | Refus sûr ; mesuré dans la série |
| 2 | Profondeur à 0 Hz alors que le pont Gazebo → ROS est créé | `…204455` : RGB reçu, aucune image de profondeur convertie | Inconnue : les journaux ne mesurent pas la profondeur côté Gazebo | La sonde de la série enregistre l'état Gazebo/ROS au moment du blocage |
| 3 | « No synchronized Gazebo/PX4 pose pairs within 100 ms » (alignement des repères) | Sortie 2 de `d266ebf6`, 1er déc. 10:37 | Poses Gazebo et PX4 non synchronisées au démarrage | Refus sûr (`startup_failed`) ; mesuré dans la série |
| 4 | **PX4 s'arrête au démarrage** : « gz_bridge timed out waiting for clock message », script de démarrage 256. Le lanceur attendait ensuite 600 s. | Cycle 2 de la série (`…113258`) : relevé manuel (`manual_probe_cycle02.txt`, `cycle02_px4_gz.log`). Fenêtre tmux de PX4 fermée, MAVROS « VER: request timeout ». | L'horloge Gazebo tourne (contrôle existant passé en 1 s), puis la simulation se fige pendant l'apparition du drone (capteur RGB-D, rendu logiciel), au-delà du délai d'attente de PX4. | **Correctif prêt** : relance de PX4 limitée à 2 nouvelles tentatives, uniquement sur cette erreur, dans les 120 premières secondes, si l'horloge Gazebo tourne et si aucun modèle n'a été créé. Plus un **échec rapide** du lanceur (« px4_exited_during_startup ») dès que PX4 est absent pendant 3 contrôles. |

Le refus d'armer quand les préconditions ne sont pas remplies est **conservé** dans tous les cas.

Les deux arrêts de WSL survenus aujourd'hui sont **externes** : un arrêt brutal vers 10:10, puis une fermeture propre de session à 11:42. Ils sont indiqués comme tels dans la série.

## 4. Résultats de la série

*À compléter à la fin de la série.*
