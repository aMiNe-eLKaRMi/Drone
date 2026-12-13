# Guide de démonstration — AppDrone + simulateur d'inspection (Résidence Saada)

Mis à jour le 8 déc. 2026 (soir, refonte web). Tout fonctionne **en local uniquement** (aucune exposition publique). Il s'agit d'un **système simulé** (PX4 SITL, Gazebo, ROS 2) : il n'est pas validé pour des inspections réelles.

## 1. Démarrer le projet

Après un redémarrage de Windows ou de WSL, tout redémarre seul (politique `restart` des conteneurs, service systemd utilisateur). À vérifier, ou à lancer à la main :

```bash
# Application de production (8080 web, 8000 API, PostgreSQL)
cd ~/Project/Drone/AppDrone && docker compose up -d
# Exécuteur des missions simulées (lance PX4 + Gazebo + ROS 2 + MAVROS dans uas_sim à chaque sortie)
systemctl --user start appdrone-executor.service
```

Pile de test isolée (8081 web / 8001 API, base séparée), utilisée pour les validations :

```bash
cd ~/Project/Drone/AppDrone && docker compose -p residia-e2e \
  --env-file ~/Project/Drone/PROJECT_FINALIZATION/backups/20261129_phase0/secrets/e2e.env \
  -f docker-compose.yml -f docker-compose.test.yml up -d
```

## 2. Vérifier les services

```bash
docker ps --format '{{.Names}}\t{{.Status}}' | grep residia   # 6 conteneurs « healthy »
curl -s http://127.0.0.1:8000/api/health                        # {"status":"ok"}
systemctl --user is-active appdrone-executor.service            # active
free -m                                                         # ≥ 10,5 Go disponibles avant un vol
```

Dans l'application : page **Inspections → Saada**, le bandeau d'état de l'exécuteur doit être vert (« en ligne »).

## 3. Accéder à l'application

- Application : <http://localhost:8080>
- API (documentation OpenAPI) : <http://localhost:8000/docs>
- Comptes de production : `~/.config/appdrone/prod_accounts.txt` (mode 600, jamais versionné). Rôles : `admin@residia.demo` (administrateur), `amine@residia.demo` et `nora@residia.demo` (techniciens), les autres comptes sont des clients.

## 4. Créer une mission et lancer une simulation

1. Se connecter en administrateur → **Inspections** → section **Saada**.
2. Choisir le périmètre :
   - **Appartements** : quelques points autour des fenêtres de l'appartement (vol court, 3 points ≈ 12 min) ;
   - **Bâtiments** : les 4 façades, tous les étages (B12 : 112 points, une sortie ≈ 35 min) ;
   - **Résidence** : les 16 bâtiments (1 628 points, ≈ 9 h en 17 sorties). **Ne pas lancer pendant une soutenance.**
3. **Calculer le plan** (nombre de points, sorties estimées), puis **Lancer**.
4. Une seule simulation à la fois. Le démarrage (PX4, Gazebo, capteurs, préflight) prend 2 à 3 minutes.

## 5. Suivre le drone

Sur la même page : phase (décollage, navigation, inspection, retour au H, atterrissage), photos capturées / prévues, batterie simulée, vue 3D en direct de la résidence avec la trajectoire. Les libellés de fin de sortie distinguent :
- « Retour batterie terminé · posé au H (sortie suivante prévue) » : fin normale d'une sortie, la suivante démarre seule ;
- « Inspection terminée » : tous les points couverts, posé au H ;
- « Atterrissage de sécurité hors du H » / « Interruption de sécurité » : un vrai incident, jamais présenté comme un succès ;
- les incidents des sorties précédentes restent visibles dans « Incidents de sécurité antérieurs (historique) ».

## 6. Photos, vidéos, cartographie, modèle 3D

- **Photos** : galerie de la mission (filtre bâtiment / façade / étage), agrandissement au clic.
- **Vidéo** : bloc « Vidéo du vol » de chaque sortie → **Lire la vidéo** (lecture, pause, déplacement, plein écran) ou **Télécharger**. Fichier MP4 H.264, lu directement par Chromium et Edge.
- **Cartographie** : carte d'occupation OctoMap et trajectoires de chaque sortie (bouton de la sortie).
- **Modèle 3D** : visionneuse de la résidence (rotation, zoom, sélection d'un bâtiment).

## 7. La base de référence JSON (analyse des photos)

- Fichier : `Autonomous-Drone-Inspection/data/reference_defects/image_defects.json` — 1 628 points permanents, chacun examiné visuellement photo par photo par Claude pendant la campagne globale ; 11 points classés par le propriétaire après vérification humaine.
- À chaque nouvelle sortie importée, chaque photo est rapprochée **automatiquement** de son point permanent (bâtiment, façade, étage, position), puis contrôlée : même version de l'environnement, position ≤ 1 m, orientation ≤ 15°, similarité de cadrage ≥ 0,70. Si tout concorde, les constats de référence sont proposés ; sinon la photo est marquée « à examiner », **jamais « sans défaut »**.
- Ce n'est **ni YOLO, ni une IA en temps réel, ni une vérité terrain** : c'est une consultation locale d'observations préannotées sur des images de simulation (aucun appel externe, 0 jeton). Le taux de correspondance mesure si la photo a été reconnue, pas une précision de détection.
- YOLO (modèles conservés) et Groq (fournisseur facultatif) sont désactivés.

## 8. Valider les photos, rapport PDF, intervention (refonte du 8 déc. soir)

1. **Inspections terrain** (administrateur) : une carte par mission (« Inspection par drone — Bâtiment L », « — Résidence Saada »…). Filtres interdépendants (bâtiment, appartement, façade, étage, inspection, statut, type de défaut) et bouton « Réinitialiser ».
2. Ouvrir une inspection. Elle présente les informations, le périmètre et la couverture, les résultats avec une barre de validation, puis trois galeries : **avec anomalie présumée**, **À examiner**, **sans anomalie présumée**. Chaque photo porte son nom métier, par exemple `BL_F02_E03_I001.jpg`.
3. Cliquer une photo pour ouvrir la visionneuse. Elle montre la proposition du référentiel puis la décision finale. Actions possibles :
   - **Confirmer l'anomalie** ou **Déclarer une anomalie**, avec un ou plusieurs types ;
   - **Rejeter l'anomalie**, **Confirmer : aucune anomalie** ou **Laisser à examiner** ;
   - corriger l'**Appartement associé**, ce qui renomme la photo, par exemple en `BL_A13_I001.jpg` ;
   - consulter l'**Historique**.
   Les flèches ← et → passent d'une photo à l'autre.
4. **Générer le rapport PDF** : un aperçu s'affiche dans la page. Il reste « provisoire » tant que des photos ne sont pas validées, et la publication est bloquée. Une fois tout validé, **Publier le rapport** crée la V1 et notifie les clients concernés.
5. **Créer une intervention** depuis l'inspection, en 4 étapes :
   1. anomalies confirmées ;
   2. un ou plusieurs techniciens ;
   3. rendez-vous ;
   4. vérification.
   Les clients concernés reçoivent une seule proposition chacun.

Astuce : pour qu'un client voie une photo, elle doit être validée **et** rattachée avec certitude à son logement. Sur une photo de façade, corriger d'abord l'association.

## 9. Rôles client et technicien

- **Client** (ex. `yasmine@residia.demo`) : menu Mes biens, Inspections, Interventions, Notifications, Mon profil.
  - Il voit ses biens, ses inspections publiées, la copie PDF limitée à ses logements, et seulement les photos validées de ses logements.
  - Sur une intervention, il peut **accepter le rendez-vous** ou **demander un report**, avec un motif et un créneau souhaité. Le report ne déplace pas le rendez-vous.
- **Technicien** (`amine@residia.demo`, `nora@residia.demo`) : menu Tableau de bord, Mes interventions, Notifications, Mon profil.
  - Le tableau de bord présente des indicateurs et un diagramme circulaire : terminées, en cours, planifiées ou en attente, en retard, annulées.
  - Sur une intervention, il peut **démarrer** (une fois le créneau accepté), **marquer comme terminée** ou **annuler** (motif obligatoire). Il ne peut pas changer le rendez-vous.
- **Administrateur** : il reçoit les demandes de report et propose un nouveau créneau (**Modifier le rendez-vous**). L'ancien créneau et les réponses restent dans l'historique.

## 10. Scénario de démonstration court (≈ 25 min, sans nouvelle campagne)

| Étape | Durée | Ce qu'on montre |
|---|---|---|
| 1. Services verts, connexion administrateur | 2 min | §2, §3 |
| 2. Mission **appartement** `SAADA-PREVIEW-42-B12-E03-A01` (3 points) : plan, lancement, suivi 3D, retour, atterrissage sur le H, désarmement | 12 min | vol réel en simulation |
| 3. Pendant le vol : la mission **bâtiment B12** `cf438240`, déjà volée sur la **pile de validation** <http://localhost:8081> (mot de passe des comptes : `DEMO_PASSWORD` dans `e2e.env`) : photos, vidéo, carte | 4 min | données réelles d'une sortie de validation |
| 4. (8081) Inspection « Inspection par drone — Bâtiment L » (`cf438240`, 112 photos, 2 sorties) : galeries, visionneuse, proposition du référentiel, vidéos par sortie | 3 min | correspondance automatique, multi-défauts |
| 5. (8081) Inspections « Bâtiment L, appartement A13 » (367 et 373) : déjà validées, publiées, avec une intervention terminée (scénario de recette). Pour refaire la chaîne : prendre l'inspection 364 (3 photos non validées), corriger l'association vers A13, valider, PDF, publier, créer l'intervention | 3 min | chaîne métier |
| 6. Client Yasmine (Mes biens, rapport, accepter ou reporter), technicienne Nora (tableau de bord, démarrer, terminer) | 2 min | rôles |
| 7. Retour à la mission appartement : 3 photos « à examiner » (`reference_not_found`) | 1 min | limite honnête : un point hors de la grille de référence n'est jamais déclaré sain |

## 11. Limites à présenter honnêtement

- En production (8080), les photos de la campagne globale **sont** la référence : elles ne sont jamais comparées à elles-mêmes (`reference_source_run`). La démonstration de la correspondance se fait donc sur un **nouveau vol** : celui de B12 sur 8081, ou un vol lancé pendant la démonstration.

- Simulation uniquement ; aucune donnée de drone réel.
- La base de référence ne couvre que les points de la grille de la campagne (pas des missions appartement), et une seule version de l'environnement ; tout changement de décor rend les points « à examiner ».
- Aucune corrosion n'a été observée dans la campagne : la classe est prise en charge techniquement (tests avec fixtures), sans cas positif réel.
- Rendu Gazebo logiciel (llvmpipe) : le chemin GPU de WSL fuit environ 1,4 Mo par image (voir [FINAL_PROJECT_STATUS.md](https://github.com/aMiNe-eLKaRMi/Drone/blob/863ad36/PROJECT_FINALIZATION/FINAL_PROJECT_STATUS.md), archivé hors du dépôt le 13 déc. 2026).

## 12. Arrêter proprement

Attendre que le drone soit **posé et désarmé** (ou utiliser **Arrêter la mission**, qui ramène le drone au H), puis :

```bash
systemctl --user stop appdrone-executor.service   # seulement si aucun vol n'est en cours
cd ~/Project/Drone/AppDrone && docker compose stop    # garde les données (jamais « down -v »)
```

## 09/12/2026 — Corrections finales
Voir [`FINAL_FIXES_20261209.md`](https://github.com/aMiNe-eLKaRMi/Drone/blob/863ad36/PROJECT_FINALIZATION/FINAL_FIXES_20261209.md) (archivé hors du dépôt le 13 déc. 2026) : validation groupée, validation d'inspection avec rapport PDF automatique versionné, page Rapports, Saada/Inspections corrigés, migration hh0109 déployée en production.
