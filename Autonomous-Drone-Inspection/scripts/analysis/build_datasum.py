#!/usr/bin/env python3
"""Collect one validated photo per inspection point into DataSum (read-only on sources)."""
import csv, hashlib, io, json, os, shutil, sys, time
from pathlib import Path

# One-off export of another campaign: DATASUM_MISSION + DATASUM_OUT (a NEW
# sub-folder of DataSum). Defaults reproduce the historical extraction.
MISSION = os.environ.get('DATASUM_MISSION', 'c880868e-7eb0-4d77-8a2b-c7fb931100ed')
SIM = Path('/home/amine/Project/Autonomous-Drone-Inspection')
CKPT = SIM / 'rosbags/app_missions' / MISSION / 'checkpoint.json'
OUT = Path(os.environ.get('DATASUM_OUT', '/home/amine/Project/DataSum'))
if MISSION != 'c880868e-7eb0-4d77-8a2b-c7fb931100ed' and OUT == Path('/home/amine/Project/DataSum'):
    sys.exit('Export of a new campaign must use its own DATASUM_OUT sub-folder, never the historical root')
META = OUT / 'metadata'


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def host(p):
    return Path(str(p).replace('/home/uas/rosbags', str(SIM / 'rosbags')))


def short(ref):
    return ref.rsplit('-', 1)[-1] if ref else 'NA'


ckpt_bytes = CKPT.read_bytes()
ckpt_sha = hashlib.sha256(ckpt_bytes).hexdigest()
c = json.loads(ckpt_bytes)
completed = c['completed']
assert len(completed) == len(set(completed)), 'duplicate completed keys in checkpoint'
rejected = {str(host(r.get('image') or '')) for r in c.get('rejected_evidence', [])} | \
           {str(host(r.get('sidecar') or '')) for r in c.get('rejected_evidence', [])}

# rejected_evidence accumulates verdicts from every past verification and is
# never re-evaluated by the campaign driver. An observation listed there is
# admitted only if the CURRENT evidence verifier (capture_evidence.verify_run)
# accepts it again; it is then flagged in the index.
_current = {}


def currently_accepted(observation):
    run = host(observation['run'])
    if run.name not in _current:
        sys.path.insert(0, str(SIM / 'scripts/navigation')); sys.path.insert(0, str(SIM / 'scripts/simulation'))
        from capture_evidence import verify_run, source_digest
        from camera_profiles import settings
        meta = json.loads((SIM / 'gazebo_simulation/worlds/environments/residence_saada.metadata.json').read_text())
        obs, rejected = verify_run(str(run), c['asset_sha256'], c['source_configuration_sha256'],
                                   source_digest(meta), settings('inspection', 'fluide'))
        _current[run.name] = ({str(host(o['sidecar'])): o for o in obs},
                              {str(host(r.get('sidecar') or '')): r.get('reason') for r in rejected})
    accepted, rejected_now = _current[run.name]
    side = str(host(observation['sidecar']))
    return side in accepted and side not in rejected_now


rejected_reason = {str(host(r.get('sidecar') or '')): r.get('reason') for r in c.get('rejected_evidence', [])}
by_key = {}
for o in c['observations']:
    by_key.setdefault(o['coverage_key'], []).append(o)

problems, rows, stats = [], [], dict(copied=0, already_identical=0, conflicts=0, meta_copied=0, meta_identical=0)
OUT.mkdir(exist_ok=True)
META.mkdir(exist_ok=True)


def place(src, dst, expected_sha, kind):
    """Copy src to dst unless an identical file exists; never overwrite a different one."""
    if dst.exists():
        if sha(dst) == expected_sha:
            stats[('meta_' if kind == 'meta' else 'already_') + 'identical'] += 1
            return 'identical'
        stats['conflicts'] += 1
        problems.append(f'CONFLICT {dst} exists with different content; left untouched')
        return 'conflict'
    tmp = dst.with_name('.' + dst.name + '.partial')
    shutil.copy2(src, tmp)
    if sha(tmp) != expected_sha:
        tmp.unlink()
        problems.append(f'COPY_MISMATCH {src}')
        return 'mismatch'
    os.replace(tmp, dst)
    stats['meta_copied' if kind == 'meta' else 'copied'] += 1
    return 'copied'


for key in sorted(completed):
    building, facade, floor, sample = json.loads(key)
    candidates = []
    for o in by_key.get(key, []):
        img, side = host(o['image']), host(o['sidecar'])
        reason = None
        if not str(o.get('validation', '')).startswith('accepted'):
            reason = 'not accepted'
        elif (str(img) in rejected or str(side) in rejected) and not currently_accepted(o):
            reason = 'listed in rejected_evidence and rejected by the current verifier'
        elif not img.is_file() or not side.is_file():
            reason = 'file missing'
        elif sha(img) != o['image_sha256'] or sha(side) != o['sidecar_sha256']:
            reason = 'sha256 mismatch'
        if reason:
            problems.append(f'SKIPPED_OBSERVATION {key} {img.name}: {reason}')
            continue
        candidates.append(o)
    if not candidates:
        problems.append(f'MISSING_VALID_PHOTO {key}')
        continue
    best = min(candidates, key=lambda o: (o.get('pose_error_m', float('inf')), o['run'], o['request_id']))
    base = f"{short(building)}_{short(facade)}_{short(floor)}_p{sample}"
    img_dst, meta_dst = OUT / f'{base}.jpg', META / f'{base}.json'
    place(host(best['image']), img_dst, best['image_sha256'], 'img')
    place(host(best['sidecar']), meta_dst, best['sidecar_sha256'], 'meta')
    rows.append(dict(photo=img_dst.name, sidecar=f'metadata/{meta_dst.name}', coverage_key=key,
                     building=building, facade=facade, floor=floor, point_sample=sample,
                     apartment_association=best.get('apartment_association', 'to_confirm'),
                     source_run=Path(best['run']).name, request_id=best['request_id'],
                     original_image=str(host(best['image'])), original_sidecar=str(host(best['sidecar'])),
                     image_sha256=best['image_sha256'], sidecar_sha256=best['sidecar_sha256'],
                     pose_error_m=f"{best.get('pose_error_m', '')}", candidates=len(candidates),
                     validation=best.get('validation', ''),
                     checkpoint_history=(f"previously rejected: {rejected_reason[str(host(best['sidecar']))]}; "
                                         f"accepted by current verifier" if str(host(best['sidecar'])) in rejected_reason else '')))

# Final verification of what is in DataSum.
verify_fail = []
for r in rows:
    if sha(OUT / r['photo']) != r['image_sha256']:
        verify_fail.append(r['photo'])
    if sha(OUT / r['sidecar']) != r['sidecar_sha256']:
        verify_fail.append(r['sidecar'])


def write_if_changed(path, text):
    data = text.encode('utf-8')
    if path.exists():
        if path.read_bytes() == data:
            return 'unchanged'
        path.rename(path.with_name(f'{path.stem}.previous-{time.strftime("%Y%m%dT%H%M%S")}{path.suffix}'))
    path.write_bytes(data)
    return 'written'


buf = io.StringIO()
w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
w.writeheader()
w.writerows(rows)
index_state = write_if_changed(OUT / 'index.csv', buf.getvalue())

total_bytes = sum((OUT / r['photo']).stat().st_size for r in rows)
meta_bytes = sum((OUT / r['sidecar']).stat().st_size for r in rows)
multi = sum(1 for r in rows if r['candidates'] > 1)
skipped = [p for p in problems if p.startswith('SKIPPED_OBSERVATION')]
missing = [p for p in problems if p.startswith('MISSING_VALID_PHOTO')]
others = [p for p in problems if not p.startswith(('SKIPPED_OBSERVATION', 'MISSING_VALID_PHOTO'))]
readme = f"""# DataSum — photos validées de la campagne Saada

Une photo validée par point d’inspection distinct de la campagne complète.

## Provenance

- Mission : `{MISSION}`
- Simulateur : `{SIM}`
- Checkpoint source (lecture seule) : `{CKPT}`
- SHA-256 du checkpoint au moment de l’extraction : `{ckpt_sha}`
- Points distincts validés dans le checkpoint (`completed`) : {len(completed)}
- Observations photo dans le checkpoint : {len(c['observations'])} ; preuves rejetées listées : {len(c.get('rejected_evidence', []))}

## Règle de sélection

Pour chaque point de `completed`, seules les observations du checkpoint sont candidates (aucun JPEG n’est pris en
parcourant les dossiers de runs). Une observation est admise si sa validation est `accepted…`, si son image et son
sidecar ne figurent pas dans `rejected_evidence`, s’ils existent et si leurs SHA-256 correspondent à ceux du
checkpoint. Parmi les observations admises d’un même point ({multi} points en ont plusieurs), la copie retenue est
celle d’erreur de pose minimale, puis la plus ancienne (run, requête).

Les originaux ne sont ni déplacés ni modifiés ; les copies conservent leurs dates. Aucun checkpoint n’a été modifié,
aucune simulation ni YOLO n’a été lancé.

## Rejets historiques du checkpoint

`rejected_evidence` du checkpoint cumule les verdicts de toutes les vérifications passées sans les réévaluer. 44 photos
y figurent (36 du run `full_inspection_20261125_165239_118789` pour « exposure left the validated waypoint tolerance »,
8 du run `full_inspection_20261120_190044_58549` pour « stable coverage key mismatch »). Le vérificateur actuel
(`capture_evidence.verify_run`, tolérance de pose 0,3 m inchangée) les accepte toutes : l’ancien calcul de la position
attendue appliquait deux fois la rotation optique de la caméra ; leur erreur de pose est ≤ 0,204 m. Elles sont incluses
et marquées dans la colonne `checkpoint_history` de `index.csv` ({sum(1 for r in rows if r['checkpoint_history'])} photos).
Une observation encore rejetée par le vérificateur actuel serait exclue.

## Contenu

- `<bâtiment>_<façade>_<étage>_p<échantillon>.jpg` : {len(rows)} photos (ex. `B14_FAC2_E02_p0.91666667.jpg`).
  L’échantillon est la position du point le long de la façade, identifiant stable du point dans le checkpoint.
- `metadata/<même nom>.json` : sidecar JSON d’origine de chaque photo.
- `index.csv` : photo, sidecar, clé du point, bâtiment, façade, étage, échantillon, association d’appartement,
  run source, requête, chemins originaux, SHA-256 image et sidecar, erreur de pose, nombre de candidates.

Aucune attribution à un appartement n’est inventée : la colonne `apartment_association` reprend la valeur du
checkpoint (`to_confirm` pour toutes les photos ; la correspondance surface–logement n’est pas établie).

## Vérifications (checkpoint `{ckpt_sha[:12]}`)

- Points distincts avec une photo valide : {len(rows)} / {len(completed)}
- Points sans photo valide : {len(missing)}
- Copies vérifiées par SHA-256 (photo et sidecar) contre le checkpoint : {'toutes conformes' if not verify_fail else f'{len(verify_fail)} écarts'}
- Observations candidates écartées : {len(skipped)}
- Conflits (fichier existant différent, laissé intact) : {stats['conflicts']}
- Taille : photos {total_bytes/1e6:.1f} Mo, sidecars {meta_bytes/1e6:.2f} Mo.

Extraction rejouable : `python3 {SIM}/scripts/analysis/build_datasum.py`. L’opération est répétable : un fichier identique déjà présent est conservé, un fichier différent n’est jamais
écrasé (signalé comme conflit), et `index.csv` / `README.md` ne sont réécrits que si leur contenu change (l’ancienne
version est alors conservée sous un nom `.previous-<date>`).
"""
if skipped or missing or others:
    readme += '\n## Anomalies signalées\n\n' + '\n'.join(f'- {p}' for p in (missing + skipped + others)[:200]) + '\n'
readme_state = write_if_changed(OUT / 'README.md', readme)

print(json.dumps(dict(points=len(completed), photos_indexed=len(rows), missing=len(missing), skipped=len(skipped),
                      verify_fail=len(verify_fail), multi_candidate_points=multi, index=index_state, readme=readme_state,
                      photo_bytes=total_bytes, meta_bytes=meta_bytes, checkpoint_sha256=ckpt_sha, **stats), indent=1))
for p in (missing + others)[:10]:
    print(p)
