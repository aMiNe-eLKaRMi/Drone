#!/usr/bin/env python3
"""Server-side access matrix: every role against every read route.

Usage: access_matrix.py BASE_URL   (password read from ../.env DEMO_PASSWORD)
Prints one line per (role, route): HTTP status, and FLAG when a non-admin
reads something it should not. Read-only (GET) except login/logout.
"""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = sys.argv[1].rstrip('/')
PW = next(l.split('=', 1)[1].strip().strip('"\'') for l in
          (Path(__file__).resolve().parents[2] / '.env').read_text().splitlines()
          if l.startswith('DEMO_PASSWORD='))
ACCOUNTS = {'admin': 'admin@residia.demo', 'client_yasmine': 'yasmine@residia.demo',
            'client_mehdi': 'mehdi@residia.demo', 'technician_amine': 'amine@residia.demo'}


def call(method, path, token=None, body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={'content-type': 'application/json',
                                          **({'Authorization': 'Bearer ' + token} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            try:
                return r.status, json.loads(raw)
            except ValueError:
                return r.status, raw[:40]
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:160]


tokens = {}
for role, email in ACCOUNTS.items():
    status, body = call('POST', '/api/auth/login', body={'email': email, 'password': PW})
    tokens[role] = body.get('access_token') if status == 200 and isinstance(body, dict) else None
    print(f'LOGIN {role} {status}')

KINDS = ['residences', 'buildings', 'apartments', 'zones', 'clients', 'technicians', 'users',
         'inspections', 'anomalies', 'reports', 'tickets', 'interventions', 'reopens',
         'notifications', 'audit_logs', 'email-deliveries']
admin = tokens['admin']
records = {}
for kind in KINDS:
    status, body = call('GET', f'/api/{kind}', admin)
    items = body if isinstance(body, list) else (body.get('items') if isinstance(body, dict) else None)
    records[kind] = items or []
    print(f'ADMIN_LIST {kind} {status} n={len(items) if items is not None else "-"}')

SENSITIVE_ADMIN_ONLY = ['/api/saada/missions', '/api/saada/executor', '/api/saada/tree',
                        '/api/users', '/api/clients', '/api/technicians', '/api/audit_logs',
                        '/api/development-links', '/api/email-deliveries', '/api/action-center']
flags = 0
for role in ('client_yasmine', 'client_mehdi', 'technician_amine'):
    tok = tokens.get(role)
    if not tok:
        print(f'SKIP {role} (no token)')
        continue
    for path in SENSITIVE_ADMIN_ONLY:
        status, _ = call('GET', path, tok)
        flag = 'FLAG' if status == 200 else ''
        flags += bool(flag)
        print(f'{role} GET {path} {status} {flag}')
    # Lists visible to this role, then direct access to records it cannot list.
    for kind in ('apartments', 'inspections', 'anomalies', 'reports', 'tickets', 'interventions'):
        status, body = call('GET', f'/api/{kind}', tok)
        own = body if isinstance(body, list) else (body.get('items') if isinstance(body, dict) else []) or []
        own_ids = {item.get('id') for item in own if isinstance(item, dict)}
        hidden = [r for r in records.get(kind, []) if isinstance(r, dict) and r.get('id') not in own_ids][:5]
        leaked = []
        for rec in hidden:
            s, _ = call('GET', f'/api/{kind}/{rec["id"]}', tok)
            if s == 200:
                leaked.append(rec['id'])
        if kind == 'reports':
            for rec in hidden:
                s, _ = call('GET', f'/api/reports/{rec["id"]}/pdf', tok)
                if s == 200:
                    leaked.append(f'pdf:{rec["id"]}')
        flags += bool(leaked)
        print(f'{role} {kind} list={status} own={len(own_ids)} probed_hidden={len(hidden)} '
              f'{"FLAG leaked=" + str(leaked) if leaked else "ok"}')
    # Saada photos must be admin-only.
    status, body = call('GET', '/api/saada/missions', admin)
    mission = (body or [{}])[0] if isinstance(body, list) and body else {}
    mid = mission.get('mission_id')
    if mid:
        s, detail = call('GET', f'/api/saada/missions/{mid}', admin)
        runs = (detail.get('executor') or {}).get('runs', []) if isinstance(detail, dict) else []
        frame = next(((run['run_id'], f.get('name') or f.get('image', '').rsplit('/', 1)[-1])
                      for run in runs for f in (run.get('frames') or [])[:1]), None)
        if frame:
            s, _ = call('GET', f'/api/saada/missions/{mid}/runs/{frame[0]}/frames/{frame[1]}', tok)
            flags += s == 200
            print(f'{role} saada_frame {s} {"FLAG" if s == 200 else "ok"}')
for role in ('anonymous',):
    for path in ('/api/inspections', '/api/saada/missions', '/api/me'):
        s, _ = call('GET', path)
        flags += s == 200
        print(f'anonymous GET {path} {s} {"FLAG" if s == 200 else "ok"}')
print('FLAGS', flags)
