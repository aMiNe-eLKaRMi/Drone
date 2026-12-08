# Guide de démonstration — AppDrone + simulateur d'inspection (Résidence Saada)

Mis à jour le 8 déc. 2026 (15 h). Tout fonctionne **en local uniquement** (aucune exposition publique). Il s'agit d'un **système simulé** (PX4 SITL, Gazebo, ROS 2) : il n'est pas validé pour des inspections réelles.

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

## 8. Valider une anomalie, rapport PDF, intervention

1. **Analyse intelligente** (administrateur) → choisir une photo → panneau « Correspondance de référence (simulation) » : statut, point permanent, écarts, photo de référence.
2. **Confirmer** un constat : il devient une anomalie (source « constat de référence validé »), une seule fois. **Rejeter** : aucune trace métier.
3. **Anomalies** → ouvrir l'anomalie → **Générer le rapport PDF**, puis **Publier** pour le client.
4. **Créer une intervention** depuis l'anomalie, l'assigner à un technicien.

## 9. Rôles client et technicien

- **Client** (ex. `yasmine@residia.demo`) : voit seulement ses appartements, les rapports publiés et ses notifications ; aucun accès aux photos internes, vidéos ni outils du drone (403).
- **Technicien** (`amine@residia.demo`) : voit ses interventions, change leur statut, ajoute un compte rendu ; le client et l'administrateur sont notifiés.

## 10. Scénario de démonstration court (≈ 25 min, sans nouvelle campagne)

| Étape | Durée | Ce qu'on montre |
|---|---|---|
| 1. Services verts, connexion administrateur | 2 min | §2, §3 |
| 2. Mission **appartement** `SAADA-PREVIEW-42-B12-E03-A01` (3 points) : plan, lancement, suivi 3D, retour, atterrissage sur le H, désarmement | 12 min | vol réel en simulation |
| 3. Pendant le vol : la mission **bâtiment B12** `cf438240`, déjà volée sur la **pile de validation** <http://localhost:8081> (mot de passe des comptes : `DEMO_PASSWORD` dans `e2e.env`) : photos, vidéo, carte | 4 min | données réelles d'une sortie de validation |
| 4. (8081) Analyse intelligente de B12 : photos `B12_FAC2_E03_P0.083333` (gonflement + amorce de fissure) et `B12_FAC3_E03_P0.937500` (gonflement + fuite), un point sans défaut | 3 min | correspondance automatique, multi-défauts |
| 5. Confirmer un constat → anomalie → PDF → publication → intervention (sur 8081, la fuite et le gonflement de `B12_FAC3_E03_P0.937500` ont déjà été confirmés pendant la validation et la fissure de `…0.083333` rejetée : choisir un autre constat « en attente ») | 3 min | chaîne métier |
| 6. Client (rapport publié, notification), technicien (intervention) | 2 min | rôles |
| 7. Retour à la mission appartement : 3 photos « à examiner » (`reference_not_found`) | 1 min | limite honnête : un point hors de la grille de référence n'est jamais déclaré sain |

## 11. Limites à présenter honnêtement

- En production (8080), les photos de la campagne globale **sont** la référence : elles ne sont jamais comparées à elles-mêmes (`reference_source_run`). La démonstration de la correspondance se fait donc sur un **nouveau vol** : celui de B12 sur 8081, ou un vol lancé pendant la démonstration.

- Simulation uniquement ; aucune donnée de drone réel.
- La base de référence ne couvre que les points de la grille de la campagne (pas des missions appartement), et une seule version de l'environnement ; tout changement de décor rend les points « à examiner ».
- Aucune corrosion n'a été observée dans la campagne : la classe est prise en charge techniquement (tests avec fixtures), sans cas positif réel.
- Rendu Gazebo logiciel (llvmpipe) : le chemin GPU de WSL fuit environ 1,4 Mo par image (voir FINAL_PROJECT_STATUS.md).

## 12. Arrêter proprement

Attendre que le drone soit **posé et désarmé** (ou utiliser **Arrêter la mission**, qui ramène le drone au H), puis :

```bash
systemctl --user stop appdrone-executor.service   # seulement si aucun vol n'est en cours
cd ~/Project/Drone/AppDrone && docker compose stop    # garde les données (jamais « down -v »)
```
