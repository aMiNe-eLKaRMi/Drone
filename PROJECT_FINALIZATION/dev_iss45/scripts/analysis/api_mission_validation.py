#!/usr/bin/env python3
"""Plan, launch and follow an AppDrone Saada mission through the application API
(the endpoints the web interface calls), without keeping a browser open during
the flight (1 Dec 2026: an open browser pushed available memory just below the
resource pre-check threshold). Strict verdict: mission finished and EVERY sortie
landed on the H (< 0.5 m) and disarmed. Exit code 0 only on that verdict.

Usage: api_mission_validation.py BASE_URL EMAIL SCOPE REF[,REF...] OUT.json
The password is read from the DEMO_PASSWORD environment variable.
"""
import json, os, sys, time, urllib.request

base, email, scope, refs, out = sys.argv[1:6]


def call(method, path, token=None, body=None):
    request = urllib.request.Request(base + '/api' + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Content-Type': 'application/json', **({'Authorization': f'Bearer {token}'} if token else {})})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read() or b'{}')


token = call('POST', '/auth/login', body={'email': email, 'password': os.environ['DEMO_PASSWORD']})['access_token']
mission_id = call('POST', '/saada/missions/plan', token, {'scope': scope, 'target_references': refs.split(',')})['mission_id']
print('MISSION_ID', mission_id, flush=True)
plan = {}
for _ in range(600):
    plan = call('GET', f'/saada/missions/{mission_id}/plan', token)
    if plan.get('status') in {'planned', 'plan_failed'}:
        break
    time.sleep(3)
print('PLAN', plan.get('status'), (plan.get('plan') or {}).get('inspection_points'), flush=True)
if plan.get('status') != 'planned':
    sys.exit(2)
call('POST', f'/saada/missions/{mission_id}/start', token)
deadline = time.time() + 4 * 3600
mission = {}
while time.time() < deadline:
    time.sleep(30)
    try:
        token = call('POST', '/auth/login', body={'email': email, 'password': os.environ['DEMO_PASSWORD']})['access_token'] \
            if int(time.time()) % 1800 < 30 else token
        mission = call('GET', f'/saada/missions/{mission_id}', token)
    except Exception as exc:          # transient API error: keep following
        print('POLL_ERROR', type(exc).__name__, flush=True); continue
    runs = mission.get('executor', {}).get('runs', [])
    print('STATE', mission.get('status'), 'sorties', len(runs), flush=True)
    if mission.get('status') in {'finished', 'failed', 'recovery_required', 'interrupted_sitl'}:
        break
runs = mission.get('executor', {}).get('runs', [])
rows = []
for run in runs:
    rs = run.get('run_status') or {}
    landing = rs.get('landing_result') or {}
    rows.append(dict(run_id=run.get('run_id'), mission=rs.get('mission'), stop_reason=rs.get('stop_reason'),
                     landing=landing.get('status'), horizontal_error_m=landing.get('horizontal_error_m'),
                     disarm_confirmed=rs.get('disarm_confirmed'), points=rs.get('inspection_result')))
ok = (mission.get('status') == 'finished' and rows and all(
    r['landing'] == 'landed_on_H' and isinstance(r['horizontal_error_m'], (int, float)) and r['horizontal_error_m'] < .5
    and r['disarm_confirmed'] is True for r in rows))
result = dict(mission_id=mission_id, status=mission.get('status'), sorties=rows, verdict='PASSED' if ok else 'FAILED')
open(out, 'w').write(json.dumps(result, indent=1, ensure_ascii=False))
print('VERDICT', result['verdict'], json.dumps(result, ensure_ascii=False)[:1500], flush=True)
sys.exit(0 if ok else 1)
