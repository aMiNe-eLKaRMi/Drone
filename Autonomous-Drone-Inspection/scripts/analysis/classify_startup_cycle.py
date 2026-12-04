#!/usr/bin/env python3
"""Classify one ground start/stop cycle (Phase 2). Prints one JSON line.

Outcome is read from the run's own evidence, never inferred from timing:
* passed: "COMMUNICATION PREFLIGHT PASSED" in navigation.log;
* refused: path_follower logged that the preflight did not pass (arming
  refused, the safe behaviour);
* other: the stack did not reach the preflight (stage recorded).
For a failure, the cause is taken from the last preflight "blocked" line,
the launch nodes that never printed anything, and the last recorded stage.
"""
import argparse
import json
import re
from pathlib import Path


def nodes_silent(text):
    started = re.findall(r'\[(\S+-\d+)\]: process started', text)
    spoke = {m.group(1) for m in re.finditer(r'^\[(\S+-\d+)\] ', text, re.M)}
    return [name for name in started if name not in spoke]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cycle', type=int, required=True)
    parser.add_argument('--exit-code', type=int, required=True)
    parser.add_argument('--duration', type=int, required=True)
    parser.add_argument('--run', required=True)
    parser.add_argument('--host-clean', type=int, required=True)
    parser.add_argument('--free-c-gb', default='')
    args = parser.parse_args()
    row = dict(cycle=args.cycle, exit_code=args.exit_code, duration_s=args.duration,
               host_clean_after=bool(args.host_clean), free_c_gb=args.free_c_gb, run=Path(args.run).name)
    run = Path(args.run)
    if not run.is_dir():
        row.update(outcome='no_run_directory', cause='le lanceur n’a créé aucun run')
        print(json.dumps(row, ensure_ascii=False)); return
    nav = (run / 'navigation.log').read_text(errors='replace') if (run / 'navigation.log').exists() else ''
    stages = []
    if (run / 'stages.jsonl').exists():
        for line in (run / 'stages.jsonl').read_text().splitlines():
            try:
                stages.append(json.loads(line).get('stage'))
            except json.JSONDecodeError:
                pass
    row['last_stage'] = stages[-1] if stages else None
    # New disk usage only: hard links (the read-only map in light mode) add no bytes.
    row['size_mb'] = round(sum(p.stat().st_size for p in run.rglob('*')
                               if p.is_file() and not p.is_symlink() and p.stat().st_nlink == 1) / 2**20, 1)
    passed = 'COMMUNICATION PREFLIGHT PASSED' in nav
    refused = 'Communication preflight did not pass' in nav
    row['outcome'] = 'passed' if passed else 'refused' if refused else 'not_reached'
    blocked = re.findall(r'Preflight blocked: (.*)', nav)
    row['first_blocked'] = blocked[0][:300] if blocked else None
    row['last_blocked'] = blocked[-1][:600] if blocked else None
    passed_at = re.search(r'\[(\d+\.\d+)\] \[communication_preflight\]: COMMUNICATION PREFLIGHT PASSED', nav)
    started_at = re.search(r'\[(\d+\.\d+)\] \[communication_preflight\]: Communication preflight started', nav)
    if passed_at and started_at:
        row['preflight_wait_s'] = round(float(passed_at.group(1)) - float(started_at.group(1)), 2)
    row['silent_nodes'] = nodes_silent(nav) if nav else None
    row['shm_transport_errors'] = nav.count('RTPS_TRANSPORT_SHM')
    row['armed'] = bool(re.search(r'Drone ARMED|"armed": true', nav))
    if not passed:
        if row['silent_nodes']:
            row['cause'] = 'nœud(s) lancé(s) sans aucune sortie : ' + ', '.join(row['silent_nodes'])
        elif row['last_blocked']:
            row['cause'] = 'prévol bloqué : ' + row['last_blocked']
        else:
            row['cause'] = f'pile non prête (dernière étape : {row["last_stage"]})'
    print(json.dumps(row, ensure_ascii=False))


if __name__ == '__main__':
    main()
