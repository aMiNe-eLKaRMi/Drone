# Flux des interventions — 8 déc. 2026

## Règles mises en œuvre (§12)

- **Origine.** Une intervention se crée uniquement depuis une inspection, à partir d'anomalies **confirmées** par un administrateur, d'un seul bâtiment.
  - L'ancien `POST /api/interventions` répond 410 et indique la nouvelle marche à suivre.
  - Les interventions existantes sont conservées. Leurs anciens statuts sont lus ainsi : `to_schedule`/`on_hold` → En attente de confirmation, `closed` → Terminée.
- **Assistant en 4 étapes** :
  1. anomalies ;
  2. techniciens (plusieurs) ;
  3. rendez-vous : début, puis durée ou heure de fin, priorité, instructions ;
  4. vérification.
- **Clients concernés.** Ils sont déduits des appartements des anomalies (propriétaires et clients associés). Chacun reçoit **une seule** proposition, sans doublon.
  - Une anomalie de façade sans appartement ne notifie aucun client.
  - Un client non concerné ne reçoit rien.
- **Réponse du client** : accepter, ou demander un report avec motif obligatoire et créneau souhaité facultatif. **Un report ne déplace jamais le rendez-vous.**
- **Reprogrammation (administrateur).** Elle crée un nouveau créneau actif. Les réponses au créneau précédent restent dans l'historique mais ne valent pas pour le nouveau.
  - Les clients et les techniciens sont notifiés.
  - Le statut redevient « En attente de confirmation ».
- **Statuts** :
  - En attente de confirmation, Report demandé, Planifiée (tous les clients ont accepté, ou aucun client concerné), En cours, Terminée, Annulée.
  - Chaque changement est inscrit dans `status_changes`, avec son auteur et son motif.
- **Retard.** Calculé : fin du créneau dépassée et intervention ni terminée ni annulée. Une intervention terminée ou annulée n'est jamais en retard.
- **Technicien** : démarrer (depuis « Planifiée »), terminer, annuler avec motif obligatoire (5 caractères minimum).
  - Il ne peut pas modifier le rendez-vous (403).
  - Un verrou optimiste `lock_version` refuse les modifications concurrentes (409).

## Scénario complet obligatoire (pile isolée, interface réelle)

Exécuté deux fois : sur l'inspection existante 367, puis sur l'inspection 373 avec la version finale. Résultat : **31 / 31 contrôles réussis à chaque passage.**

Script : `evidence/web_redesign_20261208/scripts/scenario.mjs`. Résultats : `scenario/results.json`, `scenario2/results.json`, avec les captures numérotées.

| Étape | Résultat observé (inspection 367, intervention 23) |
|---|---|
| Validation des 3 photos par l'administrateur | Association corrigée vers L-A13 (photo renommée `BL_A13_I001.jpg`) ; anomalie Fissure puis Fissure + Fuite ; anomalie → normal ; normal → anomalie |
| Génération du PDF | Aperçu « avant publication » (227 Ko) |
| Publication | V1 ; la cliente concernée est notifiée |
| Création de l'intervention | Statut « En attente de confirmation », 2 techniciens |
| Notification des clients concernés | 1 notification pour Yasmine, aucune pour Mehdi ; les 2 techniciens notifiés |
| Demande de report par la cliente | Statut « Report demandé » ; créneau du 11/12 à 09:00 **inchangé** ; l'administrateur est notifié |
| Modification du rendez-vous | Nouveau créneau le 12/12 à 14:00 ; l'ancien créneau et sa réponse restent dans l'historique ; nouvelles notifications à la cliente et aux techniciens |
| Acceptation du nouveau créneau | « Planifiée » |
| Démarrage puis finalisation (Nora) | « En cours » puis « Terminée » ; la cliente est notifiée |
| Tableaux de bord | Terminées 1 → 2 pour Nora |
| Contrôles négatifs | Démarrer une intervention terminée : 409 ; reprogrammer par un technicien : 403 |

Historique en base de l'intervention 23 :
1. création ;
2. `pending_confirmation → postpone_requested` (« Réponse client : report demandé ») ;
3. `→ pending_confirmation` (« Nouveau créneau proposé : Report demandé par la cliente ») ;
4. `→ planned` ;
5. `→ in_progress` ;
6. `→ completed`.

## Scénario d'annulation indépendant

Intervention 24, script `security.mjs`, **12 / 12** :
- refus sans motif (422) et avec un motif trop court (422) ;
- refus d'une version périmée (409) ;
- refus par un technicien non affecté (404) ;
- dans l'interface, bouton désactivé tant que le motif est vide ;
- annulation avec motif, enregistré dans l'historique ;
- jamais en retard ;
- administrateur et cliente notifiés ;
- plus aucune transition possible (409).

## Persistance

Les services `db`, `api` et `web` de la pile isolée ont été redémarrés. Statuts, versions de verrou, 10 événements de classification, décisions et version du rapport sont **identiques** avant et après (`persist_before.txt` / `persist_after.txt`).

La resynchronisation au démarrage n'écrase aucune décision humaine.
