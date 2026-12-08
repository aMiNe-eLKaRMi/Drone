# Validation finale des vidéos — 8 déc. 2026

**Statut : VALIDÉ** sur 3 vidéos de nouveaux vols (pile de test 8081) et 2 vidéos de la campagne (production 8080).

## 1. Fichiers (enregistrement → finalisation)

| Sortie | Mission | Durée | Codec | Taille | Index `moov` avant `mdat` (faststart) | Décodage complet `ffmpeg -f null` | Droits |
|---|---|---|---|---|---|---|---|
| `full_inspection_20261208_130607_26383` | 7ececca4 (appartement) | 306,3 s | H.264 Baseline, 640×360, yuv420p | 14,3 Mo | oui | 0 erreur | 644 |
| `full_inspection_20261208_131904_51333` | cf438240 (B12, sortie 1) | 897,8 s | idem | 46,5 Mo | oui | 0 erreur | 644 |
| `full_inspection_20261208_135253_103888` | cf438240 (B12, sortie 2) | 277,0 s | idem | 16,1 Mo | oui | 0 erreur | 644 |
| `full_inspection_20261208_042858_488451` | cf0c7449 (campagne) | 386,5 s | idem | 22,2 Mo | oui | 0 erreur | 644 |
| `full_inspection_20261208_040029_441375` | cf0c7449 (campagne) | 852,5 s | idem | 45,9 Mo | oui | 0 erreur | 644 |

L'état de chaque vidéo est contrôlé dans `video_check.log` (ex. `{"state": "available", "frames": 1546, "duration_s": 386.5}`).

## 2. Service HTTP (montage Docker, API)

Contrôles faits en production (8000) et sur la pile de test (8001), avec un jeton administrateur :

| Requête | Réponse |
|---|---|
| `GET …/video` | 200, `Content-Type: video/mp4`, `Content-Length` = taille exacte, `Accept-Ranges: bytes` |
| `Range: bytes=0-1023` | **206**, `Content-Range: bytes 0-1023/22234483`, 1 024 octets |
| `Range: bytes=1000000-` | **206**, jusqu'au dernier octet |
| `Range: bytes=100-1099` (Playwright) | **206**, `Content-Range: bytes 100-1099/<taille>`, 1 000 octets |
| `?download=true` | 200, `Content-Disposition: attachment`, `Content-Length` égal au corps reçu |
| Client `yasmine@` / technicien `amine@` | **403** |

## 3. Lecture dans Chromium (Playwright, `e2e/saada-video-playback.spec.ts`)

Résultat : 3 tests sur 3 réussis en 39 s. Ce test a été ajouté ce jour ; aucun test existant n'a été modifié. Pour chaque mission :
- la vidéo affichée dans la page « Inspections » décode réellement : `readyState ≥ 2`, au moins 3 images décodées (`getVideoPlaybackQuality`), écart de luminance de l'image > 20 (pas d'image noire) ;
- **lecture** : `currentTime` avance de plus d'une seconde ;
- **pause** : le temps reste figé pendant 1,5 s ;
- **reprise** : le temps avance de nouveau ;
- **déplacement** à 60 % de la durée : position atteinte à moins d'une seconde près (183 s et 538 s), image décodée à cet endroit ;
- **plein écran** : `requestFullscreen` sur l'élément vidéo puis sortie ;
- **téléchargement** et **206** comme au §2 ;
- **aucune erreur** JavaScript ni console pendant tout le test.

```
VIDEO {"missionId":"7ececca4-…","runId":"full_inspection_20261208_130607_26383","duration":306.25,"width":640,"height":360,"controls":true,"frames":12,"seeked":183,"fullscreen":true,"size":14260519}
VIDEO {"missionId":"cf438240-…","runId":"full_inspection_20261208_131904_51333","duration":897.75,"width":640,"height":360,"controls":true,"frames":14,"seeked":538,"fullscreen":true,"size":46514899}
```

Captures : `AppDrone/frontend/test-results/evidence/final_video_20261208/`.

Relance :
```bash
cd AppDrone/frontend && E2E_BASE_URL=http://localhost:8081 VIDEO_MISSION_IDS=<id1>,<id2> \
  VIDEO_DENIED_ACCOUNTS=yasmine@residia.demo,amine@residia.demo npx playwright test e2e/saada-video-playback.spec.ts
```

## Limites

- Le test de l'interface ouvre la **première** sortie de chaque mission. La vidéo de la sortie 2 de B12 n'est vérifiée que par ffprobe et un décodage complet, pas dans le navigateur.
- Les vidéos font 640×360 à 4 images/s : c'est un enregistrement de contrôle, pas une vidéo d'inspection en haute définition.
- Edge et Firefox n'ont pas été testés ce jour. Chromium utilise le même décodeur H.264 qu'Edge.
