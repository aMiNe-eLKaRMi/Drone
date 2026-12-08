#!/usr/bin/env python3
"""Build the visual defect reference of the Saada simulation (image_defects.json).

The tool never classifies anything. It only:
  * inventories the accepted captures of a campaign mission (one per permanent
    inspection point), verifies their SHA-256 and copies them once into the
    reference directory;
  * prints contact sheets (2x2) of the next photos to examine, labelled with
    their permanent point identifier only (no file name, no metadata);
  * records the observations written by the analyst (Claude, visual reading of
    each photo) in an append-only journal, with a resumable progress file;
  * assembles and checks image_defects.json.

Usage (from Autonomous-Drone-Inspection/):
  python3 scripts/reference/reference_tool.py inventory --mission <uuid>
  python3 scripts/reference/reference_tool.py sheets --count 8 --out <dir>
  python3 scripts/reference/reference_tool.py record <batch.json>
  python3 scripts/reference/reference_tool.py assemble
  python3 scripts/reference/reference_tool.py check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REF_DIR = Path(os.environ.get('REFERENCE_DIR', ROOT / 'data/reference_defects'))
RUNS = Path(os.environ.get('REFERENCE_RUNS_DIR', ROOT / 'rosbags'))
INVENTORY = REF_DIR / 'inventory.json'
JOURNAL = REF_DIR / 'annotations.jsonl'
PROGRESS = REF_DIR / 'image_analysis_progress.json'
OUTPUT = REF_DIR / 'image_defects.json'
CLASSES = ('crack', 'leakage', 'abscission', 'corrosion', 'bulge')
STATUSES = ('defect_detected', 'no_defect', 'needs_review', 'insufficient_quality')
CERTAINTIES = ('low', 'medium', 'high')


def atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + '.')
    with os.fdopen(fd, 'w', encoding='utf-8') as handle:
        handle.write(text)
    # mkstemp creates 0600 files; the API container reads them as another user.
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def _short(ref: str, prefix: str) -> str:
    tail = str(ref).rsplit('-', 1)[-1]
    if not tail.startswith(prefix):
        raise ValueError(f'unexpected reference {ref!r}')
    return tail


def point_id_for(coverage_key) -> str:
    """Same rule as AppDrone backend app/ai/reference.py (kept identical, tested)."""
    if isinstance(coverage_key, str):
        coverage_key = json.loads(coverage_key)
    building, facade, floor, sample = coverage_key
    return f"{_short(building, 'B')}_{_short(facade, 'FAC')}_{_short(floor, 'E')}_P{float(sample):.6f}"


def view_signature(path: Path) -> str:
    from PIL import Image
    with Image.open(path) as image:
        return image.convert('L').resize((32, 18), Image.Resampling.BOX).tobytes().hex()


def world_pose(meta: dict):
    pose = meta.get('camera_pose') or {}
    shift = ((meta.get('inspection_context') or {}).get('coordinate_transform') or {}).get('world_to_odom')
    if pose.get('frame_id') != 'odom' or not (isinstance(shift, list) and len(shift) == 3):
        return None, None
    position = [float(p) - float(s) for p, s in zip(pose['position'], shift)]
    return position, [float(v) for v in pose['orientation_xyzw']]


def campaign_runs(mission: str) -> list[Path]:
    runs = []
    for run in sorted(RUNS.glob('full_inspection_*')):
        try:
            if json.loads((run / 'app_mission.json').read_text()).get('mission_id') == mission:
                runs.append(run)
        except (OSError, ValueError):
            continue
    return runs


def cmd_inventory(args):
    mission = args.mission
    runs = campaign_runs(mission)
    if not runs:
        raise SystemExit(f'no run for mission {mission}')
    plan_path = RUNS / 'app_missions' / mission / 'plan.json'
    planned_keys = None
    try:
        plan = json.loads(plan_path.read_text())
        planned_keys = plan.get('inspection_points') if isinstance(plan.get('inspection_points'), int) else None
    except (OSError, ValueError):
        plan = {}
    points, rejected, duplicates, environments = {}, [], [], set()
    for run in runs:
        for sidecar in sorted((run / 'inspection_frames').glob('*.json')):
            image = sidecar.with_suffix('.jpg')
            try:
                meta = json.loads(sidecar.read_text())
            except (OSError, ValueError):
                rejected.append({'run': run.name, 'name': sidecar.name, 'reason': 'sidecar_unreadable'})
                continue
            if not meta.get('accepted'):
                rejected.append({'run': run.name, 'name': image.name, 'reason': meta.get('reason') or 'not_accepted'})
                continue
            if not image.is_file():
                rejected.append({'run': run.name, 'name': image.name, 'reason': 'image_missing'})
                continue
            digest = sha256(image)
            if digest != meta.get('image_sha256'):
                rejected.append({'run': run.name, 'name': image.name, 'reason': 'sha256_mismatch'})
                continue
            ctx = meta.get('inspection_context') or {}
            try:
                pid = point_id_for(ctx.get('coverage_key'))
            except (TypeError, ValueError):
                rejected.append({'run': run.name, 'name': image.name, 'reason': 'no_coverage_key'})
                continue
            position, orientation = world_pose(meta)
            if position is None:
                rejected.append({'run': run.name, 'name': image.name, 'reason': 'no_camera_pose'})
                continue
            environments.add(ctx.get('asset_sha256'))
            refs = ctx.get('mission_target_references') or {}
            apartment = None
            if refs.get('apartment_association') == 'certain' and len(refs.get('apartment_candidates') or []) == 1:
                apartment = refs['apartment_candidates'][0]
            entry = {'point_id': pid, 'coverage_key': json.loads(ctx['coverage_key']) if isinstance(ctx['coverage_key'], str)
                     else ctx['coverage_key'], 'building': _short(refs.get('building_ref') or json.loads(ctx['coverage_key'])[0], 'B'),
                     'facade': pid.split('_')[1], 'floor': pid.split('_')[2], 'apartment': apartment,
                     'apartment_candidates': list(refs.get('apartment_candidates') or []),
                     'source_mission_id': mission, 'source_run_id': run.name, 'source_image_name': image.name,
                     'source_relative_path': str(image.relative_to(ROOT)), 'phase': meta.get('phase'),
                     'sha256': digest, 'camera_world_position': position, 'camera_world_orientation_xyzw': orientation,
                     'camera_frame': meta.get('camera_frame'), 'stamp_ns': meta.get('stamp'),
                     'environment_version': ctx.get('asset_sha256'), 'reference_image': f'images/{pid}.jpg'}
            if pid in points:
                # A later accepted capture of the same point (recapture after a
                # rejected evidence, or a resumed sortie): keep the first one,
                # record the duplicate; it is never counted twice.
                duplicates.append({'point_id': pid, 'kept': points[pid]['source_relative_path'],
                                   'duplicate': entry['source_relative_path']})
                continue
            points[pid] = entry
    if len(environments) != 1:
        raise SystemExit(f'campaign mixes environments: {sorted(map(str, environments))}')
    (REF_DIR / 'images').mkdir(parents=True, exist_ok=True)
    for pid, entry in points.items():
        target = REF_DIR / entry['reference_image']
        source = ROOT / entry['source_relative_path']
        if target.exists():
            if sha256(target) != entry['sha256']:
                raise SystemExit(f'existing reference image differs, refusing to overwrite: {target}')
        else:
            shutil.copy2(source, target)
            if sha256(target) != entry['sha256']:
                raise SystemExit(f'copy verification failed: {target}')
        entry['view_signature'] = view_signature(target)
    inventory = {'mission_id': mission, 'environment_version': environments.pop(), 'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                 'runs': [r.name for r in runs], 'planned_points': planned_keys, 'points': dict(sorted(points.items())),
                 'rejected_captures': rejected, 'duplicate_captures': duplicates}
    atomic_write(INVENTORY, json.dumps(inventory, ensure_ascii=False, indent=1))
    update_progress()
    print(json.dumps({'runs': len(runs), 'points': len(points), 'planned_points': planned_keys,
                      'rejected_captures': len(rejected), 'duplicate_captures': len(duplicates)}))


def load_inventory() -> dict:
    return json.loads(INVENTORY.read_text())


def annotations() -> dict:
    """Latest annotation per point (the journal is append-only; a correction is a new line)."""
    out = {}
    if JOURNAL.exists():
        for line in JOURNAL.read_text(encoding='utf-8').splitlines():
            if line.strip():
                item = json.loads(line)
                out[item['point_id']] = item
    return out


def update_progress():
    inv = load_inventory()
    done = annotations()
    order = list(inv['points'])
    remaining = [p for p in order if p not in done]
    classes = {c: 0 for c in CLASSES}
    status = {s: 0 for s in STATUSES}
    for item in done.values():
        status[item['status']] += 1
        for d in item['defects']:
            classes[d['type']] += 1
    last = None
    if JOURNAL.exists():
        lines = [l for l in JOURNAL.read_text(encoding='utf-8').splitlines() if l.strip()]
        last = json.loads(lines[-1])['point_id'] if lines else None
    progress = {'mission_id': inv['mission_id'], 'updated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                'total_photos': len(order), 'analyzed': len(done), 'remaining': len(remaining),
                'last_analyzed_point': last, 'next_point': remaining[0] if remaining else None,
                'status_counts': status, 'defect_counts': classes,
                'needs_review_points': sorted(p for p, a in done.items() if a['status'] == 'needs_review'),
                'human_reviewed_points': sorted(p for p, a in done.items()
                                                if a.get('analysis_source') == 'human_review'),
                'method': 'Claude (Claude Code) visual reading of each photo via 2x2 contact sheets at 640x360 '
                          'per photo, full resolution re-opened when ambiguous; scripts only inventory, hash and record. '
                          'Points listed in human_reviewed_points were classified by the owner after a human check '
                          'of the photos (reference annotation, physical nature not scientifically confirmed).'}
    atomic_write(PROGRESS, json.dumps(progress, ensure_ascii=False, indent=1))
    return progress


def cmd_sheets(args):
    from PIL import Image, ImageDraw
    inv = load_inventory()
    done = annotations()
    todo = [p for p in inv['points'] if p not in done][:args.count]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    sheets = []
    for start in range(0, len(todo), 4):
        group = todo[start:start + 4]
        sheet = Image.new('RGB', (1280, 720 + 2 * 22), (255, 255, 255))
        draw = ImageDraw.Draw(sheet)
        for i, pid in enumerate(group):
            with Image.open(REF_DIR / inv['points'][pid]['reference_image']) as im:
                tile = im.convert('RGB').resize((640, 360), Image.Resampling.LANCZOS)
            x, y = (i % 2) * 640, (i // 2) * (360 + 22)
            draw.rectangle([x, y, x + 639, y + 21], fill=(255, 255, 255))
            draw.text((x + 6, y + 4), f'[{i + 1}] {pid}', fill=(0, 0, 0))
            sheet.paste(tile, (x, y + 22))
        name = out / f'sheet_{group[0]}.jpg'
        sheet.save(name, quality=90)
        sheets.append({'sheet': str(name), 'points': group})
    print(json.dumps(sheets, indent=1))


def validate_annotation(item: dict, inv: dict, source: str = 'claude_vision') -> dict:
    pid = item.get('point_id')
    if pid not in inv['points']:
        raise ValueError(f'unknown point {pid}')
    status = item.get('status')
    if status not in STATUSES:
        raise ValueError(f'{pid}: status {status!r}')
    defects = item.get('defects') or []
    for d in defects:
        if d.get('type') not in CLASSES or d.get('certainty') not in CERTAINTIES:
            raise ValueError(f'{pid}: bad defect {d}')
        if not d.get('location') or not d.get('description'):
            raise ValueError(f'{pid}: defect without location/description')
        d['class_id'] = CLASSES.index(d['type'])
    if (status == 'defect_detected') != bool(defects):
        raise ValueError(f'{pid}: status {status} inconsistent with {len(defects)} defect(s)')
    if not (item.get('justification') or '').strip():
        raise ValueError(f'{pid}: justification required')
    row = {'point_id': pid, 'status': status, 'defects': defects, 'justification': item['justification'].strip(),
           'viewed_at_full_resolution': bool(item.get('viewed_at_full_resolution')),
           'sha256_viewed': inv['points'][pid]['sha256'], 'analysis_source': source,
           'analyzed_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    if source == 'human_review':
        row['human_review_status'] = 'confirmed'
    return row


def cmd_record(args):
    inv = load_inventory()
    batch = json.loads(Path(args.batch).read_text(encoding='utf-8'))
    rows = [validate_annotation(item, inv) for item in batch]   # all valid or nothing written
    with JOURNAL.open('a', encoding='utf-8') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')
        handle.flush()
        os.fsync(handle.fileno())
    progress = update_progress()
    print(json.dumps({k: progress[k] for k in ('analyzed', 'remaining', 'next_point', 'status_counts', 'defect_counts')}))


def cmd_human_review(args):
    """Record classifications decided by the owner after looking at the photos.

    Only points already analysed can be reviewed; the previous annotation stays in the journal (append-only) and
    the new line wins. All rows are validated before anything is written."""
    inv = load_inventory()
    done = annotations()
    batch = json.loads(Path(args.batch).read_text(encoding='utf-8'))
    ids = [item.get('point_id') for item in batch]
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate point in review batch')
    missing = [pid for pid in ids if pid not in done]
    if missing:
        raise ValueError(f'not analysed yet: {missing}')
    rows = []
    for item in batch:
        row = validate_annotation(item, inv, source='human_review')
        row['previous_status'] = done[row['point_id']]['status']
        rows.append(row)
    with JOURNAL.open('a', encoding='utf-8') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')
        handle.flush()
        os.fsync(handle.fileno())
    progress = update_progress()
    print(json.dumps({k: progress[k] for k in ('analyzed', 'status_counts', 'defect_counts', 'human_reviewed_points')}))


def cmd_assemble(args):
    inv = load_inventory()
    done = annotations()
    points = {}
    for pid, entry in inv['points'].items():
        a = done.get(pid)
        if a is None:
            continue
        names = sorted({d['type'] for d in a['defects']})
        points[pid] = {'point_id': pid, 'coverage_key': entry['coverage_key'], 'building': entry['building'],
                       'facade': entry['facade'], 'floor': entry['floor'], 'apartment': entry['apartment'],
                       'reference_image': entry['reference_image'], 'reference_sha256': entry['sha256'],
                       'reference_view_signature': entry['view_signature'],
                       'camera_world_position': entry['camera_world_position'],
                       'camera_world_orientation_xyzw': entry['camera_world_orientation_xyzw'],
                       'source_mission_id': entry['source_mission_id'], 'source_run_id': entry['source_run_id'],
                       'source_image_name': entry['source_image_name'], 'status': a['status'],
                       'defect_types': names if a['status'] == 'defect_detected' else [a['status']],
                       'class_ids': sorted({d['class_id'] for d in a['defects']}),
                       'defects': [{k: d[k] for k in ('type', 'class_id', 'location', 'description', 'certainty')}
                                   for d in a['defects']],
                       'justification': a['justification'],
                       'human_review_status': a.get('human_review_status', 'pending'),
                       'analysis_source': a.get('analysis_source', 'claude_vision'), 'analyzed_at': a['analyzed_at']}
    doc = {'schema_version': '1.0', 'source': 'claude_vision_reference', 'environment': 'residence_saada',
           'environment_version': inv['environment_version'],
           'camera': {'width': 1280, 'height': 720, 'frame': 'x500_depth_0/rgbd_camera_link/rgbd_camera'},
           'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
           'notes': ('Référence préannotée de la simulation Saada : chaque photo a été examinée visuellement par Claude '
                     '(Claude Code). Suggestions à valider par un humain ; ce n’est ni une vérité terrain ni un modèle '
                     'de détection. Les points marqués analysis_source=human_review ont été classés par le propriétaire '
                     'après vérification humaine des photos ; la classe retenue est une annotation de référence, la '
                     'nature physique du défaut n’est pas confirmée scientifiquement.'),
           'points': points}
    atomic_write(OUTPUT, json.dumps(doc, ensure_ascii=False, indent=1))
    print(json.dumps({'points': len(points), 'inventory_points': len(inv['points'])}))


def cmd_check(args):
    inv = load_inventory()
    doc = json.loads(OUTPUT.read_text(encoding='utf-8'))
    errors = []
    seen_sha = {}
    for pid, p in doc['points'].items():
        image = REF_DIR / p['reference_image']
        if not image.is_file():
            errors.append(f'{pid}: missing {image}')
        elif sha256(image) != p['reference_sha256']:
            errors.append(f'{pid}: sha256 mismatch')
        if p['reference_sha256'] in seen_sha:
            errors.append(f'{pid}: duplicate image of {seen_sha[p["reference_sha256"]]}')
        seen_sha[p['reference_sha256']] = pid
        if point_id_for(p['coverage_key']) != pid:
            errors.append(f'{pid}: point id differs from coverage key')
        for d in p['defects']:
            if CLASSES.index(d['type']) != d['class_id']:
                errors.append(f'{pid}: class id mismatch')
    progress = update_progress()
    summary = {'json_valid': True, 'points_in_json': len(doc['points']), 'inventory_points': len(inv['points']),
               'planned_points': inv.get('planned_points'), 'analyzed': progress['analyzed'],
               'remaining': progress['remaining'], 'status_counts': progress['status_counts'],
               'defect_counts': progress['defect_counts'], 'errors': errors[:20], 'error_count': len(errors)}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if errors:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('inventory'); p.add_argument('--mission', required=True); p.set_defaults(func=cmd_inventory)
    p = sub.add_parser('sheets'); p.add_argument('--count', type=int, default=8); p.add_argument('--out', required=True)
    p.set_defaults(func=cmd_sheets)
    p = sub.add_parser('record'); p.add_argument('batch'); p.set_defaults(func=cmd_record)
    p = sub.add_parser('human-review'); p.add_argument('batch'); p.set_defaults(func=cmd_human_review)
    sub.add_parser('assemble').set_defaults(func=cmd_assemble)
    sub.add_parser('check').set_defaults(func=cmd_check)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
