#!/usr/bin/env python3
"""Read-only storage inventory of flight runs (Phase 11). Deletes nothing.

For every `full_inspection_*` directory under the given roots: exact path,
size, date, and every reference found to it:
  * PostgreSQL (production and isolated): inspections/anomalies/attachments
    whose metadata or external reference names the run;
  * executor database and mission folders (checkpoints, lifecycle, manifests);
  * DataSum index (source_run);
  * documentation and evidence (PROJECT_FINALIZATION/*.md, evidence/);
  * tests (tests/, frontend e2e).
Regenerable: a flight run is never regenerable (simulation is not
deterministic); only derived files inside it (e.g. analysis CSV) are.
Output: CSV + Markdown summary.
"""
import csv
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PROJECT = Path('/home/amine/Project')


def size_of(path):
    total = 0
    for item in path.rglob('*'):
        try:
            if item.is_file() and not item.is_symlink():
                total += item.stat().st_size
        except OSError:
            pass
    return total


def db_references(container):
    sql = ("select coalesce(source_metadata->>'run_id','') from inspections union all "
           "select coalesce(source_metadata->>'run_id','') from anomalies union all "
           "select coalesce(source_metadata->>'run_id','') from attachments union all "
           "select coalesce(external_reference,'') from inspections")
    try:
        out = subprocess.run(['docker', 'exec', container, 'sh', '-c',
                              f'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "{sql}"'],
                             capture_output=True, text=True, timeout=60, check=True).stdout
    except Exception as exc:
        return None, f'{type(exc).__name__}'
    counts = {}
    for line in out.splitlines():
        for token in line.replace(':', ' ').split():
            if token.startswith('full_inspection_'):
                counts[token] = counts.get(token, 0) + 1
    return counts, None


def text_references(folders, patterns=('*.md', '*.json', '*.jsonl', '*.csv', '*.ts', '*.py', '*.txt')):
    corpus = {}
    for folder in folders:
        for pattern in patterns:
            for item in Path(folder).rglob(pattern):
                if 'rosbags/full_inspection_' in str(item) or 'node_modules' in str(item):
                    continue
                try:
                    if item.stat().st_size > 20_000_000:
                        continue
                    corpus[str(item)] = item.read_text(errors='replace')
                except OSError:
                    pass
    return corpus


def main():
    roots = [Path(p) for p in sys.argv[1:-1]]
    out = Path(sys.argv[-1])
    out.mkdir(parents=True, exist_ok=True)
    prod, prod_err = db_references('residia-db-1')
    e2e, e2e_err = db_references('residia-e2e-db-1')
    mission_text = text_references([PROJECT / 'Autonomous-Drone-Inspection/rosbags/app_missions'],
                                   ('*.json', '*.jsonl', '*.log'))
    datasum = (PROJECT / 'DataSum/index.csv').read_text(errors='replace')
    docs = text_references([PROJECT / 'PROJECT_FINALIZATION'], ('*.md', '*.json', '*.jsonl', '*.txt'))
    tests = text_references([PROJECT / 'Autonomous-Drone-Inspection/tests', PROJECT / 'AppDrone/frontend/e2e',
                             PROJECT / 'AppDrone/backend/tests'], ('*.py', '*.ts'))
    rows = []
    for root in roots:
        for run in sorted(root.glob('full_inspection_*')):
            if not run.is_dir():
                continue
            name = run.name
            refs = []
            if prod and name in prod:
                refs.append(f'base production ({prod[name]})')
            if e2e and name in e2e:
                refs.append(f'base isolée ({e2e[name]})')
            missions = sorted({Path(p).parent.name for p, t in mission_text.items() if name in t})
            if missions:
                refs.append('missions/checkpoints : ' + ', '.join(m[:8] for m in missions[:6]) +
                            (f' (+{len(missions)-6})' if len(missions) > 6 else ''))
            if name in datasum:
                refs.append(f'DataSum ({datasum.count(name)} photos)')
            doc_hits = sorted({Path(p).name for p, t in docs.items() if name in t})
            if doc_hits:
                refs.append('docs : ' + ', '.join(doc_hits[:5]) + (f' (+{len(doc_hits)-5})' if len(doc_hits) > 5 else ''))
            test_hits = sorted({Path(p).name for p, t in tests.items() if name in t})
            if test_hits:
                refs.append('tests : ' + ', '.join(test_hits[:4]))
            stat = run.stat()
            app = run / 'app_mission.json'
            try:
                mission = json.loads(app.read_text()).get('mission_id') if app.exists() else None
            except (OSError, json.JSONDecodeError):
                mission = None
            rows.append(dict(path=str(run), size_gb=round(size_of(run) / 2**30, 3),
                             modified=datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M'),
                             app_mission=mission or '', references=' | '.join(refs) or 'aucune trouvée',
                             regenerable='non (vol simulé non déterministe)',
                             deletion_risk='élevé' if refs else 'moyen (preuve de vol non référencée)'))
    with (out / 'storage_inventory.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    total = sum(r['size_gb'] for r in rows)
    unref = [r for r in rows if r['references'] == 'aucune trouvée']
    lines = [f'# Inventaire des runs ({datetime.now():%Y-%m-%d %H:%M})', '',
             f'Runs : {len(rows)}, {total:.1f} Go. Sans aucune référence trouvée : {len(unref)} '
             f'({sum(r["size_gb"] for r in unref):.1f} Go). **Aucune suppression effectuée.**',
             f'Bases : production {"OK" if prod is not None else prod_err}, isolée {"OK" if e2e is not None else e2e_err}.', '',
             '| Chemin | Go | Modifié | Mission | Références | Risque |', '|---|---|---|---|---|---|']
    for r in sorted(rows, key=lambda x: -x['size_gb']):
        lines.append(f"| `{r['path'].replace(str(PROJECT) + '/', '')}` | {r['size_gb']} | {r['modified']} | "
                     f"{r['app_mission'][:8]} | {r['references']} | {r['deletion_risk']} |")
    (out / 'storage_inventory.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps(dict(runs=len(rows), total_gb=round(total, 1), unreferenced=len(unref),
                          unreferenced_gb=round(sum(r['size_gb'] for r in unref), 1))))


if __name__ == '__main__':
    main()
