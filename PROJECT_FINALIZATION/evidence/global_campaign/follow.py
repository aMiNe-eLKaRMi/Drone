#!/usr/bin/env python3
"""Start (once) and follow the single global campaign 3348e5b1 through the AppDrone API.
Writes one JSON line per minute; exits on a terminal or recovery state."""
import json, os, sys, time, urllib.request
BASE='http://127.0.0.1:8000'; M='3348e5b1-0034-4311-8737-cb3cae4f30c9'
OUT=sys.argv[1]; START=len(sys.argv)>2 and sys.argv[2]=='--start'
pw=[l.split('=',1)[1].strip() for l in open('/home/amine/Project/AppDrone/.env') if l.startswith('DEMO_PASSWORD=')][0]
def call(method,path,token=None,body=None):
    r=urllib.request.Request(BASE+'/api'+path,method=method,data=json.dumps(body).encode() if body is not None else None,
        headers={'Content-Type':'application/json',**({'Authorization':'Bearer '+token} if token else {})})
    with urllib.request.urlopen(r,timeout=120) as resp: return json.loads(resp.read() or b'{}')
def login(): return call('POST','/auth/login',body={'email':'admin@residia.demo','password':pw})['access_token']
token=login(); last_login=time.time()
if START:
    print(json.dumps(dict(t=time.strftime('%FT%T'),event='start',answer=call('POST',f'/saada/missions/{M}/start',token))),flush=True)
while True:
    time.sleep(60)
    try:
        if time.time()-last_login>1800: token=login(); last_login=time.time()
        m=call('GET',f'/saada/missions/{M}',token)
    except Exception as exc:
        print(json.dumps(dict(t=time.strftime('%FT%T'),event='poll_error',error=f'{type(exc).__name__}: {exc}'[:200])),flush=True); continue
    ex=m.get('executor') or {}; runs=ex.get('runs') or []; last=(runs[-1] if runs else {})
    rs=last.get('run_status') or {}; fl=ex.get('flight') or {}
    print(json.dumps(dict(t=time.strftime('%FT%T'),status=m.get('status'),sorties=len(runs),run=last.get('run_id'),
        run_mission=rs.get('mission'),landing=(rs.get('landing_result') or {}).get('status'),
        progress=ex.get('campaign_progress') or ex.get('progress'),armed=fl.get('armed'),phase=fl.get('phase'),
        pos=fl.get('position_world'),error=(m.get('error') or '')[:160])),flush=True)
    if m.get('status') in {'finished','failed','recovery_required','interrupted_sitl'}: break
