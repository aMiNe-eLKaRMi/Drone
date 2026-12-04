# Validation RTAB-Map / EKF2 (4 déc. 2026)

**Verdict : PARTIELLEMENT VALIDÉ (expérimental). Le profil stable reste le défaut.**

## Prouvé
- EKF2 reçoit la VO : ULog `vehicle_visual_odometry` 1 418 et 1 356 messages, drapeau `cs_ev_vel` levé (vol vo3). Avant ISS-70 : zéro.
- vo3 : 2 sorties, 3/3 points chacune, posées sur H (0,09 m ; 0,13 m), désarmement confirmé.
- Seule la **vitesse** est fusionnée (EKF2_EV_CTRL=4). Aucune pose, hauteur ni orientation visuelle.

## Mesures EKF2 contre vérité Gazebo (recalage lacet + translation, armé)
| Profil | n vols | Horizontal RMSE | Vertical RMSE | ATE | RPE 1 s | Lacet RMSE |
|---|---|---|---|---|---|---|
| Stable | 2 | 0,101–0,113 m | 0,475–0,531 m | 0,485–0,543 m | 0,065 m | 0,6–0,7° |
| Capteurs, VO non reçue (vo1) | 2 | 0,109–0,113 m | 0,423–0,996 m | 0,437–1,002 m | 0,061–0,063 m | 0,7–1,5° |
| Capteurs + vitesse VO (vo3) | 2 | 0,154–0,159 m | 0,265–0,327 m | 0,307–0,364 m | 0,090–0,096 m | 1,0–2,2° |

La VO s'accompagne d'une erreur verticale plus faible et d'une erreur horizontale, d'un RPE et d'un lacet **plus mauvais**. Avec 2 vols par profil, sans répétition contrôlée, aucun gain n'est démontré. En profil stable, le contrôle utilise la vérité Gazebo : ces chiffres décrivent EKF2, pas son erreur de vol.

## Limites
- Non démontrés : navigation sans GNSS, fraction du temps réellement fusionnée, dérive longue, contribution propre de la VO.
- Filtrage vo3 (dernière fenêtre, sortie 2, état intermédiaire) : 634 acceptés, 40 perdus, 37 sauts, 61 réchauffages. Latence médiane 0,24 s.
- Cadence : 3,4 Hz en temps réel (facteur simulation ≈ 0,57–0,58, soit environ 6 Hz en temps simulé). Le rendu logiciel est la limite.
- Le seul bruit VO utilisé est un plancher constant de 0,1 m/s, non calibré.
- Erreurs corrigées : le « PASSED » de vo1 était sans VO ; la sortie vo2 a été refusée à l'atterrissage par la protection (refus correct).
