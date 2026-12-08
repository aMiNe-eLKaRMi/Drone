#!/usr/bin/env python3
"""Authenticated, persistent AppDrone bridge for the local Saada simulator."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import shlex
import sqlite3
import subprocess
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
GLB = ROOT / 'gazebo_simulation/worlds/environments/residence_saada.glb'
METADATA = ROOT / 'gazebo_simulation/worlds/environments/residence_saada.metadata.json'
DB_PATH = ROOT / 'rosbags/app_missions/executor.sqlite3'
ACTIVE = {'queued', 'running', 'stop_requested', 'recovery_required', 'interrupted_sitl'}
STOPPABLE = {'queued', 'running', 'stop_requested'}
LOCK = threading.RLock()
PLAN_LOCK = threading.RLock()
PLAN_ACTIVE: set[str] = set()
TEST_POINT_LIMIT = 0

SITL_PROCESS_NEEDLES = (
    'scripts/run_full_inspection.sh', 'scripts/navigation/saada_sorties.py',
    'gz sim', 'px4_sitl_default/bin/px4', 'ros2 launch uas_earthen_inspection',
    'path_follower.py',
)


def active_sitl_process_lines(process_listing: str) -> list[str]:
    """Return actual SITL process entries, excluding inventory command wrappers.

    `ps args` also includes the command used to inspect `ps`. If that command
    embeds the grep patterns (or is a `docker exec ... sh -lc` probe), a plain
    substring search reports the probe itself as a live controller. The
    listing includes PID and comm so wrappers can be excluded without hiding
    real `gz`, PX4, ROS launch, or path_follower processes.
    """
    active=[]
    for raw in process_listing.splitlines():
        line=raw.strip()
        if not line:
            continue
        fields=line.split(None, 2)
        if len(fields) >= 3 and fields[0].isdigit():
            comm=fields[1].lower()
            args=fields[2]
        else:
            comm=''
            args=line
        lowered=args.lower()
        if comm in {'ps', 'grep', 'docker', 'docker.exe'}:
            continue
        if comm in {'sh', 'bash', 'dash'} and re.search(r'(^|\s)-(?:c|lc|cl)(?:\s|$)', args):
            continue
        if any(needle in lowered for needle in SITL_PROCESS_NEEDLES):
            active.append(line)
    return active


def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('''CREATE TABLE IF NOT EXISTS missions (
        id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE NOT NULL, scope TEXT NOT NULL,
        targets TEXT NOT NULL, state TEXT NOT NULL, config_path TEXT NOT NULL,
        checkpoint_path TEXT NOT NULL, pid INTEGER, created REAL NOT NULL,
        updated REAL NOT NULL, error TEXT NOT NULL DEFAULT '', snapshot TEXT NOT NULL DEFAULT '{}')''')
    conn.execute('''CREATE TABLE IF NOT EXISTS nonces (
        nonce TEXT PRIMARY KEY, created REAL NOT NULL)''')
    conn.commit()
    return conn


def metadata():
    data = json.loads(METADATA.read_text())['residia']
    if data.get('status') != 'mapped_and_landmarks_verified':
        raise ValueError('Saada metadata is not verified')
    return data


def startup_failure_diagnostic(mission_dir: Path):
    """Return the actionable launcher failure when no preflight report exists."""
    try:
        lines=(mission_dir/'executor.log').read_text(errors='replace').splitlines()
    except OSError:
        lines=[]
    exact=next((line.strip() for line in reversed(lines)
                if 'run_full_inspection.sh: line ' in line and
                any(token in line.lower() for token in ('unbound variable','error','failed'))),None)
    if exact:
        return {'failure_stage':'Démarrage de l’enregistrement et préparation du prévol',
                'first_error':exact}
    return {'failure_stage':'Préparation du prévol',
            'first_error':'Le prévol n’a pas produit de plan valide; voir les journaux du run.'}


def run_failure_diagnostic(run_status: dict, mission_dir: Path):
    mission_state=run_status.get('mission')
    if mission_state=='startup_failed':
        run_dir=Path(run_status.get('run',''))
        transport=run_dir/'navigation_launch_transport.log'
        try: lines=[line.strip() for line in transport.read_text(errors='replace').splitlines() if line.strip()]
        except OSError: lines=[]
        if lines:
            detail=next((line for line in reversed(lines)
                         if any(token in line.lower() for token in ('error','failed','not found','denied'))),lines[-1])
            return {'failure_stage':'Lancement du contrôleur de navigation',
                    'first_error':detail[:1000]}
        failure=str(run_status.get('navigation_failure_reason') or '')
        if failure.startswith('coverage_preflight_failed:'):
            # Name the rejected part (photo tour or return) from the report.
            try:
                report=json.loads((run_dir/'coverage_preflight.json').read_text())
            except (OSError,json.JSONDecodeError):
                report={}
            search=report.get('return_search') or {}
            if report and not report.get('return_route'):
                detail=('Aucune route de retour au H validée avant armement; recherche: '
                        f"{search.get('outcome','non journalisée')}, tentatives="
                        f"{[(a.get('status'),a.get('expanded')) for a in search.get('attempts',[])]}")
            else:
                detail=failure.split(':',1)[1].strip()
            return {'failure_stage':'Prévol de couverture (aucun armement)','first_error':detail[:1000]}
        if failure.startswith('px4_first_start_failed:'):
            return {'failure_stage':'Démarrage PX4/Gazebo (aucun armement)',
                    'first_error':('Premier démarrage PX4 en échec ('+failure.split(':',1)[1].strip()+
                                   '); session arrêtée avant navigation, nouvelle session requise.')[:1000]}
        if failure=='navigation_launch_not_started':
            return {'failure_stage':'Lancement du contrôleur de navigation',
                    'first_error':'Le processus ROS de navigation n’est pas resté actif; aucun journal navigation.log ni point photo n’a été produit.'}
        return startup_failure_diagnostic(mission_dir)
    if mission_state in {'navigation_failed','runtime_failed'}:
        run_dir=Path(run_status.get('run',''))
        if mission_state=='runtime_failed':
            # A controller can terminate during preflight and the launcher may
            # then record only its generic shutdown reason in run_status.json.
            # Prefer the first concrete communication/preflight diagnostic.
            try:
                lines=(run_dir/'navigation.log').read_text(errors='replace').splitlines()
            except OSError:
                lines=[]
            diagnostic=next((line.strip() for line in lines if
                ('incompatible qos' in line.lower() or
                 ('preflight blocked:' in line.lower() and
                  any(token in line.lower() for token in ('/points:', 'depth', 'octomap'))))),None)
            if diagnostic:
                result=run_status.get('inspection_result') or {}
                stage='Prévol des capteurs' if result.get('completed_points',0)==0 else 'Navigation en vol'
                return {'failure_stage':stage,'first_error':diagnostic[:1000]}
        result=run_status.get('inspection_result') or {}
        stage='Décollage / navigation' if result.get('completed_points',0)==0 else 'Navigation en vol'
        reason=(run_status.get('navigation_failure_reason') or run_status.get('stop_reason') or
                'Le contrôleur a interrompu la navigation; consultez navigation.log.')
        return {'failure_stage':stage,'first_error':reason}
    return {}


def make_plan(mission_id: str, scope: str, refs: list[str]):
    if not uuid.UUID(mission_id):
        raise ValueError('mission_id must be a UUID')
    if scope not in {'residence', 'buildings', 'apartments'}:
        raise ValueError('invalid mission scope')
    inventory = metadata()
    buildings = {b['reference']: b['source_building_id'] for b in inventory['buildings']}
    apartments = {a['reference']: a for a in inventory['apartments']}
    if scope == 'residence':
        if refs:
            raise ValueError('residence scope does not accept targets')
        selected_buildings = list(buildings.values())
        selected_apartments = []
    elif scope == 'buildings':
        if not refs or not set(refs) <= set(buildings):
            raise ValueError('unknown or empty building target references')
        selected_buildings = [buildings[r] for r in sorted(set(refs))]
        selected_apartments = []
    else:
        if not refs or not set(refs) <= set(apartments):
            raise ValueError('unknown or empty apartment target references')
        selected_apartments = sorted(set(refs))
        selected_buildings = sorted({buildings[apartments[r]['building_reference']] for r in selected_apartments})

    import sys
    sys.path.insert(0, str(ROOT / 'scripts/navigation'))
    from safety.config import config_for_glb, load_config
    from city_coverage import building_inspection_plan
    from preflight_city_coverage import check
    from mission_plan import seal_plan
    config = load_config(config_for_glb(str(GLB)))
    profile = navigation_profile()
    if profile in {'sensors_experimental','sensors_vo_experimental'}:
        from make_sensor_profile import build as build_sensor_profile, build_visual_odometry
        config = (build_visual_odometry(config) if profile=='sensors_vo_experimental'
                  else build_sensor_profile(config))
    path=ROOT/'rosbags/app_missions'/mission_id
    path.mkdir(parents=True,exist_ok=True)
    cfg_path=path/'navigation_config.json'
    config['mission'].update(id=f'appdrone_{mission_id}', coverage_mode='buildings',
        building_geometry='residia', coverage_scope='all_exterior',
        building_ids=selected_buildings, apartment_refs=selected_apartments,
        app_mission_id=mission_id,
        app_live_status_file=f'/home/uas/rosbags/app_missions/{mission_id}/live.json',
        app_stop_request_file=f'/home/uas/rosbags/app_missions/{mission_id}/stop.request',
        app_target_references=refs,app_scope=scope)
    config['_path']=str(cfg_path)
    if TEST_POINT_LIMIT:
        config['mission']['app_point_limit'] = TEST_POINT_LIMIT
    plan = building_inspection_plan(config)
    unavailable = list(plan.get('unavailable_views', []))
    report = check(config, plan)
    failed_ids = {item['waypoint_id']: item for item in report.get('failed', [])}
    retained=[]
    for item in plan['waypoints']:
        if item['waypoint_id'] in failed_ids:
            unavailable.append(dict(item, reason=failed_ids[item['waypoint_id']]['reason']))
        else:
            retained.append(item)
    plan['waypoints'] = retained
    if not retained or not report.get('return_route'):
        diagnostics = dict(
            validated_routes=report.get('validated_routes', 0),
            requested_points=len(plan.get('waypoints', [])),
            failed=(report.get('failed') or [])[:5],
            search_retries=(report.get('search_retries') or [])[:5],
            return_route_points=len(report.get('return_route') or []),
        )
        raise ValueError('no safe inspection route and return-to-H route for this selection; '
                         + json.dumps(diagnostics, ensure_ascii=False, separators=(',', ':')))
    plan['navigation_profile'] = profile
    plan['buildings_planned'] = len({w['building_id'] for w in retained})
    plan['facades_planned'] = len({(w['building_id'],w['facade_id']) for w in retained})
    plan['unavailable_views'] = unavailable
    plan['return_route'] = report['return_route']
    plan = seal_plan(plan, config)
    transit_count = sum(max(0, len(r['points']) - 1) for r in report.get('routes', []))
    selected_set=set(selected_apartments)
    # A unit is covered only by views planned on its own cells, never by a
    # neighbour's view that happens to show part of it.
    candidate_refs={w.get('target_apartment_ref') for w in retained if w.get('target_apartment_ref')}
    unmapped=sorted(selected_set-candidate_refs)
    target_reasons=[{'reference':ref,'reason':'aucun point d’inspection sûr ne correspond aux métadonnées de cet appartement'} for ref in unmapped]
    cfg_path.write_text(json.dumps(config,indent=2)+'\n')
    (path/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    (path/'target_manifest.json').write_text(json.dumps({'mission_id':mission_id,'scope':scope,'target_references':refs,
        'building_references':sorted({w['building_id'] for w in retained}),
        'selected_apartment_references':selected_apartments,'unavailable_targets':target_reasons,
        'apartment_targets':apartment_scope(plan)},indent=2)+'\n')
    return {'mission_id':mission_id,'scope':scope,'target_references':refs,
        'inspection_points':len(retained),'transit_segments':transit_count,
        'building_count':len({w['building_id'] for w in retained}),
        'unavailable_views':unavailable,'unavailable_targets':target_reasons,
        'shared_surfaces':sum(len(w.get('apartment_candidates',[]))>1 for w in retained),
        'validation_limit':plan.get('app_validation_limit'),
        'apartment_targets':apartment_scope(plan),
        'plan_sha256':plan['plan_sha256'],'waypoints':plan['waypoints']}


def apartment_scope(plan):
    """Per selected unit: the surfaces and points actually retained after preflight."""
    kept={w['waypoint_id'] for w in plan.get('waypoints',[])}
    zones={z['id']:z for z in (plan.get('apartment_surfaces') or {}).get('zones',[])}
    result=[]
    for target in plan.get('apartment_targets',[]):
        surfaces=[]
        for row in target['surfaces']:
            points=[w for w in row['waypoints'] if w in kept]
            surfaces.append({**row,'waypoints':points,'label':zones.get(row['surface_id'],{}).get('label')})
        result.append({'reference':target['reference'],'facades':sorted({r['facade_ref'] for r in surfaces if r['waypoints']}),
            'points':sum(len(r['waypoints']) for r in surfaces),'surfaces':surfaces})
    return result


def plan_snapshot(row):
    try: plan=json.loads(row['snapshot'] or '{}')
    except (TypeError,json.JSONDecodeError): plan={}
    return {'mission_id':row['id'],'state':row['state'],'error':row['error'],'plan':plan}


def plan_worker(mission_id):
    try:
        with db() as conn:
            row=conn.execute('SELECT * FROM missions WHERE id=?',(mission_id,)).fetchone()
            if not row or row['state']!='planning': return
            scope=row['scope']; refs=json.loads(row['targets'])
        result=make_plan(mission_id,scope,refs)
        with db() as conn:
            active=conn.execute("SELECT id FROM missions WHERE state IN ('queued','running','stop_requested','recovery_required','interrupted_sitl') LIMIT 1").fetchone()
            if active:
                result['executor_busy']=True;result['busy_mission_id']=active['id']
            conn.execute("UPDATE missions SET state='planned',updated=?,snapshot=?,error='' WHERE id=? AND state='planning'",
                         (time.time(),json.dumps(result),mission_id));conn.commit()
    except Exception as exc:
        error=f'{type(exc).__name__}: {exc}'[:2000]
        with db() as conn:
            conn.execute("UPDATE missions SET state='plan_failed',updated=?,error=? WHERE id=? AND state='planning'",
                         (time.time(),error,mission_id));conn.commit()
    finally:
        with PLAN_LOCK: PLAN_ACTIVE.discard(mission_id)


def schedule_plans():
    with PLAN_LOCK:
        conn=db()  # every second: close explicitly (see schedule_queue)
        try:
            rows=conn.execute("SELECT id FROM missions WHERE state='planning' ORDER BY created").fetchall()
        finally:
            conn.close()
        for row in rows:
            mid=row['id']
            if mid in PLAN_ACTIVE: continue
            PLAN_ACTIVE.add(mid)
            threading.Thread(target=plan_worker,args=(mid,),name=f'plan-{mid[:8]}',daemon=True).start()


_JSON_CACHE={}
_JSON_CACHE_MAX=20000


def read_json_cached(path):
    """Parse an evidence JSON once per version (mtime, size, inode).

    The scheduler rebuilds every finished mission's view every 2 s; re-parsing
    thousands of unchanged sidecars used ~14 % of one core while idle. Callers
    must not mutate the returned value.
    """
    info=path.stat();version=(info.st_mtime_ns,info.st_size,info.st_ino);key=str(path)
    cached=_JSON_CACHE.get(key)
    if cached is not None and cached[0]==version: return cached[1]
    value=json.loads(path.read_text())
    if len(_JSON_CACHE)>=_JSON_CACHE_MAX: _JSON_CACHE.clear()
    _JSON_CACHE[key]=(version,value)
    return value


def run_snapshot(row):
    result = dict(id=row['id'],state=row['state'],pid=row['pid'],error=row['error'])
    if row['state'] in {'planned','plan_failed'}:
        try: result['plan']=json.loads(row['snapshot'] or '{}')
        except (TypeError,json.JSONDecodeError): result['plan']={}
    mission_dir=ROOT/'rosbags/app_missions'/row['id']
    live=mission_dir/'live.json'
    if live.exists():
        try: result['flight']=json.loads(live.read_text())
        except (OSError,json.JSONDecodeError): pass
    runs=[]
    for manifest in (ROOT/'rosbags').glob('full_inspection_*/app_mission.json'):
        try: data=read_json_cached(manifest)
        except (OSError,json.JSONDecodeError): continue
        if data.get('mission_id')==row['id']:
            run=manifest.parent
            entry={'run_id':data.get('run_id'),'path':str(run),
                   'started_at':data.get('created_at')}
            for name in ('mission_summary.json','run_status.json','coverage_preflight.json'):
                file=run/name
                if name=='mission_summary.json' and not file.is_file():
                    file=run/'anomalies'/name
                if file.exists():
                    try: entry[name[:-5]]=json.loads(file.read_text())
                    except (OSError,json.JSONDecodeError): pass
            # `run_status.sortie.total_keys` repeats the full campaign inventory
            # in every sortie. It is authoritative in the checkpoint and files
            # on disk; keep only its counts in the frequently polled API view.
            status=entry.get('run_status')
            if isinstance(status,dict) and isinstance(status.get('sortie'),dict):
                status['sortie']=dict(status['sortie'])
                sortie=status['sortie']
                sortie['selected_count']=len(sortie.get('selected_keys') or [])
                sortie['campaign_total_count']=len(sortie.get('total_keys') or [])
                sortie['failed_count']=len(sortie.get('failed_keys') or [])
                sortie.pop('selected_keys',None)
                sortie.pop('total_keys',None)
                sortie.pop('failed_keys',None)
            preflight=entry.get('coverage_preflight') or {}
            failed=preflight.get('failed') or preflight.get('unavailable_views') or []
            if failed:
                entry['failure_stage']='Prévol des routes'
                entry['first_error']=failed[0].get('reason','preflight rejected the first route')
            if preflight:
                # Route lists and the full campaign plan remain in the run
                # folder. The browser needs only a concise diagnostic summary.
                entry['coverage_preflight']={
                    'mode':preflight.get('mode'),
                    'inspection_waypoints_generated':preflight.get('inspection_waypoints_generated'),
                    'validated_routes':preflight.get('validated_routes'),
                    'failed_count':len(preflight.get('failed') or []),
                    'unavailable_views_count':len(preflight.get('unavailable_views') or []),
                    'failed':(preflight.get('failed') or [])[:5],
                    'unavailable_views':(preflight.get('unavailable_views') or [])[:5],
                }
            if not failed and entry.get('run_status',{}).get('mission') in {'startup_failed','navigation_failed','runtime_failed'}:
                # The launcher log is the authoritative source for failures
                # before a complete run summary exists.
                entry.update(run_failure_diagnostic(entry['run_status'],mission_dir))
            report=run/'anomalies/inspection_report.json'
            if report.exists():
                try: entry['inspection_report']=json.loads(report.read_text())
                except (OSError,json.JSONDecodeError): pass
            frames=[]
            for sidecar in sorted((run/'inspection_frames').glob('*.json')):
                try:
                    meta=read_json_cached(sidecar)
                    image=sidecar.with_suffix('.jpg')
                    if meta.get('accepted') and image.is_file():
                        frames.append({'name':image.name,'request_id':meta.get('request_id'),
                            'waypoint':meta.get('waypoint'),'context':meta.get('inspection_context',{}),
                            'image_sha256':meta.get('image_sha256'),'size':image.stat().st_size})
                except (OSError,json.JSONDecodeError): pass
            entry['frames']=frames
            # Truthful video state (recording / finalizing / available / failed).
            # Runs without the recorder never announce a video.
            try: entry['video']=json.loads((run/'analysis/video_status.json').read_text())
            except (OSError,json.JSONDecodeError):
                entry['video']={'state':'not_recorded','reason':'run antérieur à l’enregistrement vidéo ou vidéo désactivée'}
            runs.append(entry)
    # Filesystem glob order reflects creation/inode order and can leave the
    # UI showing an older failure after a newer recovery sortie. Keep every
    # consumer's latest-run view deterministic.
    runs.sort(key=lambda entry: entry.get('run_id') or '')
    # Chronological order (run_id embeds the start time); glob order is
    # filesystem order and changed after the rosbags cleanup (27 Nov).
    result['runs']=sorted(runs,key=lambda item:str(item.get('run_id') or ''))
    return result


def persist_stop_request(mission_dir: Path, mission_id: str):
    """Create the cooperative stop marker once; retries never rewrite its evidence."""
    marker=mission_dir/'stop.request'
    payload={'mission_id':mission_id,'requested_at':time.time(),'requested_by':'AppDrone'}
    try:
        descriptor=os.open(marker,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:
        try:
            existing=json.loads(marker.read_text())
        except (OSError,json.JSONDecodeError) as exc:
            raise RuntimeError('existing stop.request is unreadable') from exc
        if existing.get('mission_id') != mission_id:
            raise RuntimeError('existing stop.request belongs to another mission')
        return existing,False
    with os.fdopen(descriptor,'w') as stream:
        json.dump(payload,stream);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    return payload,True


def archive_stop_request_for_resume(mission_dir: Path, mission_id: str):
    """Consume an old stop only during an explicitly verified safe resume.

    Keep the original request as evidence. A marker for a different mission or
    an unreadable marker blocks the resume rather than being discarded.
    """
    mission_dir=Path(mission_dir)
    marker=mission_dir/'stop.request'
    if not marker.exists():
        return None
    try:
        payload=json.loads(marker.read_text())
    except (OSError,json.JSONDecodeError) as exc:
        raise RuntimeError('existing stop.request is unreadable') from exc
    if payload.get('mission_id')!=mission_id:
        raise RuntimeError('existing stop.request belongs to another mission')
    archive_dir=mission_dir/'stop_requests'/'consumed'
    archive_dir.mkdir(parents=True,exist_ok=True)
    archive=archive_dir/f"stop-request-{int(time.time()*1_000_000)}-{uuid.uuid4().hex[:8]}.json"
    os.replace(marker,archive)
    for directory in (mission_dir,archive_dir):
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)
    return {'archived_path':str(archive),'requested_at':payload.get('requested_at'),
            'requested_by':payload.get('requested_by')}


def process_alive(row, attempts=4, delay_s=0.1):
    """True while the mission's launcher/driver process exists.

    Dead means: no /proc entry, a zombie, or a readable identity that is not
    this mission's launcher/driver. Reads of /proc/<pid>/environ|cmdline came
    back empty or failed intermittently for a live driver (27 Nov 20:13 during
    exec, then every ~2 s from 20:18:19 to 20:18:37 while it was cleaning up),
    and each false negative relabelled a live campaign as exited. An empty or
    unreadable identity is therefore never taken as death.
    """
    pid=row['pid']
    if not pid: return False
    marker=f'APP_MISSION_ID={row["id"]}'.encode()
    for attempt in range(max(1,attempts)):
        try:
            stat=Path(f'/proc/{pid}/stat').read_text()
        except FileNotFoundError:
            return False
        except OSError:
            stat=''
        if stat:
            try:
                if stat.rsplit(')',1)[1].split()[0] in ('Z','X'):
                    return False
            except IndexError:
                pass
        try:
            env=Path(f'/proc/{pid}/environ').read_bytes().split(b'\0')
            cmd=Path(f'/proc/{pid}/cmdline').read_bytes()
        except FileNotFoundError:
            return False
        except OSError:
            env,cmd=[],b''
        if env and any(env) and cmd:
            return (marker in env and
                    (b'run_full_inspection.sh' in cmd or b'saada_sorties.py' in cmd))
        if attempt+1<attempts:
            time.sleep(delay_s)
    # Exists, not a zombie, identity unreadable right now: still running.
    return bool(stat)


@contextmanager
def campaign_exclusion(mission_id):
    """Acquire the same lock used by saada_sorties before recording recovery."""
    path=ROOT/'rosbags/app_missions'/mission_id/'campaign.lock'
    path.parent.mkdir(parents=True,exist_ok=True)
    stream=path.open('a+')
    acquired=False
    try:
        try:
            fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            acquired=True
        except BlockingIOError:
            pass
        yield acquired
    finally:
        if acquired: fcntl.flock(stream.fileno(),fcntl.LOCK_UN)
        stream.close()


def _host_rosbag_path(value):
    """Translate container-visible proof paths to their host bind mount."""
    value=str(value)
    container_prefix='/home/uas/rosbags/'
    if value.startswith(container_prefix):
        return ROOT/'rosbags'/value[len(container_prefix):]
    return Path(value)


# Checks a start that never took off cannot satisfy: no plan/world markers
# and no checkpoint evidence exist before the first takeoff.
NEVER_FLOWN_EXEMPT_CHECKS={'target_sitl_run_identified','checkpoint_evidence_verified',
    # The SITL-interruption status check archives a run before a RESUME; it
    # does not apply to closing a start that never armed (1 Dec 2026, export csv_only).
    'old_run_status_is_interruption_eligible'}
# A flown run whose EXIT trap verified ground contact and disarm, but whose
# H verdict stayed unconfirmed (e.g. sensor profile), is not a SITL loss: the
# SITL-interruption status check and the (unadvanced) checkpoint do not apply.
GROUNDED_EXEMPT_CHECKS=set(NEVER_FLOWN_EXEMPT_CHECKS)


def exit_trap_verified_grounded(run_dir):
    """EXIT trap evidence of physical ground contact AND disarm (any place)."""
    try:
        events={json.loads(line).get('event') for line in (Path(run_dir)/'lifecycle.jsonl').read_text().splitlines() if line.strip()}
        log=(Path(run_dir)/'landing.log').read_text(errors='replace')
    except (OSError,json.JSONDecodeError):
        return False
    return ({'landing_confirmed','exit_trap_finished'}<=events and 'landing_unconfirmed' not in events
            and 'Physical contact and disarm verified' in log)


def live_proves_terminal_flight(live, runs):
    """ISS-44: live.json proves the CURRENT flight ended (disarmed and landed)
    only if it was written after the latest run started; between sorties it
    still describes the previous one, and a stop must then be accepted."""
    landed=(live.get('return_result') or {}).get('status')
    if live.get('armed') is not False or landed not in {'landed_on_H','outside_H'}:
        return False
    latest=max(runs,key=lambda item:item.get('run_id',''),default={})
    return float(live.get('updated_at') or 0.)>=float(latest.get('started_at') or 0.)


def never_flown_close_allowed(row, checked):
    """ISS-38: close a locked mission without a new flight when its last run
    never took off, or when the EXIT trap verified ground contact and disarm
    but the H verdict stayed unconfirmed. Every host/process/lock check must
    pass. The mission ends failed; no landing on H is ever asserted."""
    runs=sorted(run_snapshot(row).get('runs',[]),key=lambda item:item.get('run_id',''))
    status=(runs[-1].get('run_status') or {}) if runs else {}
    never_flown=(status.get('mission')=='startup_failed' and status.get('flight_attempted') is False and
                 status.get('landing_confirmed') is not True and
                 (status.get('landing_result') or {}).get('status') in {None,'pending','unconfirmed'})
    failed={c['name'] for c in checked.get('checks',[]) if not c.get('passed')}
    if never_flown:
        return failed<=NEVER_FLOWN_EXEMPT_CHECKS
    if not runs:
        # ISS-55 (1 Dec 2026): the host (WSL) went down right after a start,
        # before run_full_inspection.sh created its run directory. The run
        # directory is created before any Gazebo/PX4/MAVROS start, so no run
        # means no simulator and no flight. Every host/process/lock check must
        # still pass and no armed state may have been reported.
        try:
            live=json.loads((ROOT/'rosbags/app_missions'/row['id']/'live.json').read_text())
        except (OSError,json.JSONDecodeError):
            live={}
        return live.get('armed') is not True and failed<=NEVER_FLOWN_EXEMPT_CHECKS
    # A lost SITL session with zero recorded progress: every SITL check passes
    # (process/host/lock, interruption-eligible status, landing unconfirmed)
    # except the checkpoint evidence a RESUME would need. Closing is allowed.
    passed={c['name'] for c in checked.get('checks',[]) if c.get('passed')}
    # Only when the explicit SITL confirmation is IMPOSSIBLE (exactly the
    # checkpoint check fails); otherwise the operator must confirm the loss.
    if ({'old_run_status_is_interruption_eligible','old_landing_unconfirmed'}<=passed and
            failed=={'checkpoint_evidence_verified'}):
        return True
    grounded=(bool(runs) and status.get('landing_confirmed') is not True and
              (status.get('landing_result') or {}).get('status') not in {'landed_on_H','outside_H'} and
              exit_trap_verified_grounded(runs[-1].get('path','')))
    return grounded and failed<=GROUNDED_EXEMPT_CHECKS


KEPT_SESSION_FRESH_S=2.0
# A launcher or an active landing attempt always blocks the stop. The
# navigation stack kept running "for recovery" by the failed run does not:
# stopping the session stops it too, and it is tolerated only when the
# vehicle is confirmed disarmed on the ground (or PX4 is gone).
KEPT_SESSION_CONTROLLER_NEEDLES=('scripts/run_full_inspection.sh','scripts/navigation/saada_sorties.py',
                                 'land_and_wait.py')
KEPT_SESSION_NAVIGATION_NEEDLES=('path_follower.py','navigation_launch.py')


def kept_session_decision(launcher_alive, controllers, px4_alive, vehicle, kept_navigation=()):
    """ISS-48: may the operator stop a simulation session kept after an
    unconfirmed landing? Pure decision, fail closed.

    Allowed only when nothing still commands the vehicle AND either PX4 is gone
    (nothing left to protect) or PX4 reports, with FRESH messages, that it is
    connected, disarmed and ON_GROUND right now. An armed, airborne, unknown or
    silent vehicle keeps the simulator locked. Stopping never confirms a
    landing on H: the landing stays unconfirmed in every case.
    """
    checks=[]
    def add(name,passed,detail):
        checks.append({'name':name,'passed':bool(passed),'detail':detail})
    add('mission_launcher_absent',not launcher_alive,
        'Le lanceur de mission est encore actif.' if launcher_alive else 'Aucun lanceur de mission actif.')
    add('no_landing_or_launcher_running',not controllers,
        ('Un lanceur ou un script d’atterrissage tourne encore : '+'; '.join(controllers[:3])) if controllers
        else 'Aucun lanceur ni script d’atterrissage actif.')
    if kept_navigation:
        checks.append({'name':'kept_navigation_reported','passed':True,
            'detail':'Navigation gardée pour la récupération (arrêtée avec la session) : '+'; '.join(list(kept_navigation)[:2])})
    vehicle=vehicle or {}
    if px4_alive is None:
        add('px4_state_known',False,'Impossible de savoir si PX4 tourne encore (inventaire du conteneur indisponible).')
        reason=None
    elif not px4_alive:
        add('px4_absent_or_grounded',True,'PX4 ne tourne plus : aucun véhicule à protéger.')
        reason='px4_absent'
    else:
        def age_ok(name):
            age=vehicle.get(name)   # 0.0 is a valid (fresh) age, not "missing"
            return isinstance(age,(int,float)) and 0<=age<=KEPT_SESSION_FRESH_S
        fresh=bool(vehicle.get('state_received') and vehicle.get('extended_received') and
                   age_ok('state_age_s') and age_ok('extended_age_s'))
        add('fresh_vehicle_telemetry',fresh,
            'Messages PX4 frais reçus (état et détecteur d’atterrissage).' if fresh else
            'Aucun message PX4 frais : l’état du drone est inconnu.')
        add('px4_connected',vehicle.get('connected') is True,
            'MAVROS est connecté à PX4.' if vehicle.get('connected') else 'MAVROS ne voit pas PX4.')
        add('vehicle_disarmed',vehicle.get('armed') is False,
            'PX4 indique : désarmé.' if vehicle.get('armed') is False else
            ('PX4 indique : ARMÉ.' if vehicle.get('armed') else 'Armement inconnu.'))
        add('vehicle_on_ground',vehicle.get('landed_state')=='ON_GROUND',
            f"Détecteur d’atterrissage PX4 : {vehicle.get('landed_state') or 'inconnu'}.")
        reason='disarmed_on_ground_now'
    allowed=all(check['passed'] for check in checks) and reason is not None
    return {'allowed':allowed,'reason':reason if allowed else None,'checks':checks,'vehicle':vehicle,
            'landing_confirmed':False}


def kept_session_probe(row):
    """Collect the facts for kept_session_decision (read-only)."""
    launcher=process_alive(row)
    controllers=[];navigation=[];px4=None;vehicle={}
    try:
        listing=subprocess.run(['docker','exec','uas_sim','sh','-lc','ps -eo pid=,comm=,args='],
                               capture_output=True,text=True,timeout=8,check=False)
        if listing.returncode==0:
            for raw in listing.stdout.splitlines():
                fields=raw.strip().split(None,2)
                if len(fields)<3 or fields[1] in {'ps','sh','grep'}:
                    continue
                if any(needle in fields[2] for needle in KEPT_SESSION_CONTROLLER_NEEDLES):
                    controllers.append(raw.strip()[:200])
                elif any(needle in fields[2] for needle in KEPT_SESSION_NAVIGATION_NEEDLES):
                    navigation.append(raw.strip()[:160])
            px4=any(len(f)>=2 and f[1]=='px4' for f in (line.strip().split(None,2) for line in listing.stdout.splitlines()))
        elif 'is not running' in listing.stderr or 'No such container' in listing.stderr:
            px4=False
    except Exception:
        px4=None
    if px4:
        try:
            probe=subprocess.run(['docker','exec','uas_sim','bash','-lc',
                'source /opt/ros/humble/setup.bash && python3 /home/uas/scripts/navigation/probe_vehicle_state.py --window 6'],
                capture_output=True,text=True,timeout=30,check=False)
            vehicle=json.loads(probe.stdout.strip().splitlines()[-1]) if probe.stdout.strip() else {}
        except Exception as exc:
            vehicle={'probe_error':type(exc).__name__}
    result=kept_session_decision(launcher,controllers,px4,vehicle,navigation)
    runs=sorted(run_snapshot(row).get('runs',[]),key=lambda item:item.get('run_id',''))
    status=(runs[-1].get('run_status') or {}) if runs else {}
    result.update(run_id=runs[-1].get('run_id') if runs else None,
                  last_landing_result=status.get('landing_result'),
                  last_disarm_confirmed=status.get('disarm_confirmed'),
                  probed_at=time.time())
    return result


def sitl_loss_checks(conn, row, campaign_lock_held=False):
    """Fail closed before an administrator records a lost Gazebo/PX4 SITL session."""
    mission_dir=ROOT/'rosbags/app_missions'/row['id']
    snapshot=run_snapshot(row)
    runs=sorted(snapshot.get('runs',[]),key=lambda item:item.get('run_id',''))
    latest=runs[-1] if runs else {}
    manifest_path=Path(latest.get('path',''))/'app_mission.json'
    run_status_path=Path(latest.get('path',''))/'run_status.json'
    try:
        manifest=json.loads(manifest_path.read_text())
    except (OSError,json.JSONDecodeError): manifest={}
    decision_path=mission_dir/'recovery_decision.json'
    already_confirmed=decision_path.is_file()

    checks=[]
    def add(name,passed,detail):
        checks.append({'name':name,'passed':bool(passed),'detail':str(detail)[:500]})

    alive=process_alive(row)
    add('mission_launcher_absent',not alive,'Le PID enregistré est actif.' if alive else 'Le PID du lanceur de mission est absent.')
    try:
        listing=subprocess.run(['ps','-eo','pid=,comm=,args='],capture_output=True,text=True,timeout=4,check=True).stdout
        active=active_sitl_process_lines(listing)
        add('host_flight_processes_absent',not active,'; '.join(active[:4]) if active else 'Aucun processus Gazebo/PX4/navigation détecté sur l’hôte.')
    except Exception as exc:
        add('host_process_inventory',False,f'{type(exc).__name__}: inventaire des processus hôte indisponible')

    try:
        docker=subprocess.run(['docker','info'],capture_output=True,text=True,timeout=6,check=False)
        if docker.returncode:
            raise RuntimeError('docker info a échoué')
        containers=subprocess.run(['docker','ps','--format','{{.Names}}\t{{.Image}}\t{{.Command}}'],
            capture_output=True,text=True,timeout=6,check=True).stdout.splitlines()
        candidates=[]
        for line in containers:
            fields=line.split('\t',2)
            if len(fields)<3: continue
            name,image,command=fields
            if name=='uas_sim' or name.startswith('uas_sim_') or any(token in (image+' '+command).lower() for token in ('gazebo','px4-autopilot','px4_sitl')):
                candidates.append(name)
        running=[]
        for name in candidates:
            probe=subprocess.run(['docker','exec',name,'sh','-lc','ps -eo pid=,comm=,args='],
                capture_output=True,text=True,timeout=6,check=False)
            matches=active_sitl_process_lines(probe.stdout)
            if probe.returncode or matches: running.append(f'{name}: {"; ".join(matches[:3]) or probe.stderr.strip()[:200]}')
        add('docker_sitl_processes_absent',not running,
            '; '.join(running[:4]) if running else ('Conteneurs SITL examinés: '+(', '.join(candidates) if candidates else 'aucun conteneur SITL actif')))
    except Exception as exc:
        add('docker_inventory_available',False,f'{type(exc).__name__}: inventaire Docker incomplet')

    try:
        tmux=subprocess.run(['tmux','has-session','-t','uas_obstacle'],capture_output=True,text=True,timeout=3,check=False)
        absent=tmux.returncode != 0
        add('launcher_tmux_session_absent',absent,'Session tmux uas_obstacle encore présente.' if not absent else 'Aucune session tmux uas_obstacle.')
    except Exception as exc:
        add('launcher_tmux_inventory',False,f'{type(exc).__name__}: état tmux inconnu')

    other=conn.execute("SELECT id,state FROM missions WHERE id<>? AND state IN ('queued','running','stop_requested','recovery_required','interrupted_sitl') LIMIT 1",(row['id'],)).fetchone()
    add('no_other_mission_competing',other is None,
        f"Mission concurrente {other['id']} ({other['state']})." if other else 'Aucune autre mission bloquante ou en attente.')

    lock_available=campaign_lock_held
    lock_detail='Verrou de campagne détenu par la récupération.' if campaign_lock_held else 'Verrou de campagne indisponible.'
    if not campaign_lock_held:
        try:
            with campaign_exclusion(row['id']) as acquired:
                lock_available=acquired
                lock_detail='Aucun processus ne détient le verrou de campagne.' if acquired else 'Une campagne détient encore son verrou.'
        except OSError as exc:
            lock_detail=f'{type(exc).__name__}: impossible de vérifier le verrou de campagne.'
    add('campaign_lock_available',lock_available,lock_detail)

    run_path=Path(latest.get('path','')).resolve()
    try: run_path.relative_to((ROOT/'rosbags').resolve());inside_archive=True
    except ValueError: inside_archive=False
    sitl_markers=inside_archive and (run_path/'coverage_plan.json').is_file() and (run_path/'world.sdf').is_file() and (run_path/'px4_gz.log').is_file()
    run_ok=(manifest.get('mission_id')==row['id'] and manifest.get('run_id')==latest.get('run_id')
            and str(latest.get('run_id','')).startswith('full_inspection_') and sitl_markers)
    add('target_sitl_run_identified',run_ok,
        'Le dernier run ne prouve pas un lancement Gazebo/PX4 SITL lié à cette mission.' if not run_ok else f"Run Gazebo/PX4 SITL identifié: {latest.get('run_id')}")
    try: old_status=json.loads(run_status_path.read_text())
    except (OSError,json.JSONDecodeError): old_status={}
    if not already_confirmed:
        # A run can have a failure summary even though it never wrote a
        # terminal landing result. Permit this only when the status explicitly
        # records an unfinalized runtime failure; retain it before replacing it
        # with the administrative interrupted-session marker below.
        return_status=(old_status.get('return_result') or {}).get('status')
        landing_status=(old_status.get('landing_result') or {}).get('status')
        eligible_failure=(old_status.get('mission')=='runtime_failed' and
            old_status.get('export') in {'recorder_close_failed','interrupted_unfinalized'} and
            return_status in {'pending','unconfirmed'} and
            landing_status in {None,'pending','unconfirmed'} and
            old_status.get('landing_confirmed') is not True)
        # ISS-47: the EXIT trap itself could not confirm any landing
        # (landing_unconfirmed in the run lifecycle): the SITL session is lost
        # whatever stopped the run (watchdog, operator interrupt, failure).
        try:
            trap_events={json.loads(line).get('event') for line in
                         (Path(latest.get('path',''))/'lifecycle.jsonl').read_text().splitlines() if line.strip()}
        except (OSError,json.JSONDecodeError):
            trap_events=set()
        eligible_failure=eligible_failure or (old_status.get('mission') in {'runtime_failed','operator_stop','navigation_failed'} and
            'landing_unconfirmed' in trap_events and 'landing_confirmed' not in trap_events and
            landing_status in {None,'pending','unconfirmed'} and
            old_status.get('landing_confirmed') is not True)
        # ISS-47: the launcher's PX4 watchdog proved the SITL disappeared in
        # flight. Whatever the export result, the landing stays unconfirmed.
        eligible_failure=eligible_failure or (old_status.get('mission')=='runtime_failed' and
            old_status.get('navigation_failure_reason')=='px4_sitl_lost' and
            landing_status in {None,'pending','unconfirmed'} and
            old_status.get('landing_confirmed') is not True)
        # ISS-38 (30 Nov 2026): WSL powered off during a start. A start that
        # never attempted a flight is eligible too; nothing about a landing is
        # asserted, and the process/container/tmux checks still apply.
        eligible_failure=eligible_failure or (old_status.get('mission')=='startup_failed' and
            old_status.get('flight_attempted') is False and
            old_status.get('export') in {'recorder_close_failed','interrupted_unfinalized','no_finalized_bag'} and
            return_status in {None,'not_attempted','pending','unconfirmed'} and
            landing_status in {None,'pending','unconfirmed'} and
            old_status.get('landing_confirmed') is not True)
        interrupted_marker=(old_status.get('mission')=='interrupted_session_lost' and
            old_status.get('landing_confirmed') is False and
            (old_status.get('landing_result') or {}).get('status')=='unconfirmed')
        status_eligible=not run_status_path.exists() or eligible_failure or interrupted_marker
        detail=('Le run a un échec non finalisé, sans preuve d’atterrissage; son statut original sera archivé.'
            if eligible_failure else 'Le marqueur de perte conserve l’atterrissage non confirmé.'
            if interrupted_marker else 'Aucun statut terminal ne bloque la récupération.'
            if status_eligible else 'Le statut existant ne correspond pas à un échec SITL non finalisé.')
        add('old_run_status_is_interruption_eligible',status_eligible,detail)
        summary=latest.get('mission_summary') or {}
        candidates=(summary.get('landing_result'),summary.get('return_result'),
                    old_status.get('landing_result'),old_status.get('return_result'))
        terminal_statuses={'landed_on_H','outside_H','returned'}
        has_terminal=old_status.get('landing_confirmed') is True or any(
            isinstance(item,dict) and (item.get('confirmed') is True or item.get('status') in terminal_statuses)
            for item in candidates)
        unconfirmed=not has_terminal
        add('old_landing_unconfirmed',unconfirmed,'Une preuve terminale de retour ou d’atterrissage existe; la voie de perte SITL est refusée.' if not unconfirmed else 'Aucune preuve terminale d’atterrissage confirmé.')
    else:
        try: record=json.loads(decision_path.read_text())
        except (OSError,json.JSONDecodeError): record={}
        try: interruption=json.loads(run_status_path.read_text())
        except (OSError,json.JSONDecodeError): interruption={}
        same_run=(record.get('run_id')==latest.get('run_id') and record.get('mission_id')==row['id'])
        add('recovery_decision_matches_run',same_run,'La décision enregistrée ne correspond pas au run courant.' if not same_run else 'Décision SITL enregistrée pour le run interrompu.')
        marker_ok=(interruption.get('mission')=='interrupted_session_lost' and
                   interruption.get('mission_id')==row['id'] and interruption.get('run_id')==latest.get('run_id')
                   and interruption.get('landing_confirmed') is False and
                   (interruption.get('landing_result') or {}).get('status')=='unconfirmed' and
                   interruption.get('export')=='interrupted_unfinalized')
        add('interruption_marker_preserves_unknown_landing',marker_ok,
            'Le statut de perte ne conserve pas les marqueurs SITL non confirmés.' if not marker_ok else 'Marqueur ancien run: interrompu, export incomplet, atterrissage non confirmé.')

    checkpoint=Path(row['checkpoint_path'])
    checkpoint_ok=False;checkpoint_detail='Checkpoint absent ou illisible.';verified_count=0;total_count=0
    try:
        state=json.loads(checkpoint.read_text())
        total=state.get('total_keys',[]);total_count=len(total);completed=set(state.get('completed',[]))
        observations=state.get('observations',[])
        proofs={}
        for proof in observations:
            image=_host_rosbag_path(proof['image']);sidecar=_host_rosbag_path(proof['sidecar'])
            if not image.is_file() or not sidecar.is_file(): continue
            image_hash=hashlib.sha256(image.read_bytes()).hexdigest()
            sidecar_hash=hashlib.sha256(sidecar.read_bytes()).hexdigest()
            evidence=json.loads(sidecar.read_text())
            context=evidence.get('inspection_context') or {}
            if (proof.get('validation') in {'accepted_camera_sidecar_and_sha256','accepted_exposure_and_decoded_image'} and
                evidence.get('accepted') is True and proof.get('image_sha256')==image_hash==evidence.get('image_sha256') and
                proof.get('sidecar_sha256')==sidecar_hash and context.get('coverage_key')==proof.get('coverage_key') and
                context.get('mission_id') in {row['id'],f"appdrone_{row['id']}"}):
                proofs[proof['coverage_key']]=proof
        digest=hashlib.sha256()
        with GLB.open('rb') as stream:
            for block in iter(lambda:stream.read(1024*1024),b''):
                digest.update(block)
        asset_hash=digest.hexdigest()
        verified_count=len(proofs)
        checkpoint_ok=(bool(total) and completed.issubset(set(total)) and completed==set(proofs) and
                       state.get('asset_sha256')==asset_hash)
        checkpoint_detail=f"{len(proofs)}/{len(total)} preuves vérifiées; {len(completed)} clés déclarées; asset={'conforme' if state.get('asset_sha256')==asset_hash else 'différent'}"
    except Exception as exc:
        checkpoint_detail=f'{type(exc).__name__}: checkpoint non vérifiable'
    add('checkpoint_evidence_verified',checkpoint_ok,checkpoint_detail)

    return {'mission_id':row['id'],'state':row['state'],'run_id':latest.get('run_id'),
        'checkpoint_path':str(checkpoint),'checkpoint_summary':checkpoint_detail,
        'verified_points':verified_count,'total_points':total_count,
        'recoverable':all(item['passed'] for item in checks),'already_confirmed':already_confirmed,
        'checks':checks}


def _safe_return_without_progress(status, sortie, run_dir, events, landing_log, frames):
    """Recognize a terminal, verified H return after a zero-capture failed run."""
    inspection=status.get('inspection_result') or {}
    landing=sortie.get('landing_result') or status.get('landing_result') or {}
    return_result=sortie.get('return_result') or status.get('return_result') or {}
    landed=terminal_h_landing_evidence(status,events,landing_log)
    return (status.get('mission') in {'navigation_failed','runtime_failed'} and
        status.get('run')==str(run_dir) and sortie.get('run')==str(run_dir) and
        inspection.get('completed_points')==0 and
        isinstance(inspection.get('planned_points'),int) and inspection['planned_points']>0 and
        not (status.get('coverage_keys_photographed') or []) and
        not (sortie.get('coverage_keys_photographed') or []) and not frames and
        return_result.get('status')=='returned' and landing.get('status')=='landed_on_H' and
        isinstance(landing.get('horizontal_error_m'),(int,float)) and landing['horizontal_error_m']<=.5 and
        landed and status.get('export') in {'succeeded','csv_only'} and
        'recorder_cleanup_finished' in events and 'exit_trap_finished' in events)


def _landing_result_from_shutdown_log(landing_log):
    """Read the measured terminal landing object written by land_and_wait.py."""
    match=re.search(r'Physical contact and disarm verified; landing_result=(\{[^\n]+\})',landing_log)
    if not match:
        return None
    try:
        value=json.loads(match.group(1))
    except (TypeError,ValueError,json.JSONDecodeError):
        return None
    return value if isinstance(value,dict) else None


def _safe_ground_abort_without_progress(status, run_dir, events, lifecycle,
                                        landing_log, frames, imported_frames, live):
    """Permit an explicit retry after a failed run with verified terminal ground evidence."""
    inspection=status.get('inspection_result') or {}
    landing=_landing_result_from_shutdown_log(landing_log)
    # navigation_failed qualifies only when the vehicle provably never armed.
    evidence=((status.get('mission')=='runtime_failed' or
               (status.get('mission')=='navigation_failed' and status.get('flight_attempted') is False))
        and status.get('run')==str(run_dir) and
        status.get('export') in {'succeeded','csv_only'} and
        inspection.get('completed_points')==0 and
        isinstance(inspection.get('planned_points'),int) and inspection['planned_points']>0 and
        not status.get('coverage_keys_photographed') and not frames and not imported_frames and
        landing and landing.get('status')=='landed_on_H' and
        isinstance(landing.get('horizontal_error_m'),(int,float)) and landing['horizontal_error_m']<=.5 and
        isinstance(landing.get('vertical_error_m'),(int,float)) and landing['vertical_error_m']<=.15 and
        terminal_h_landing_evidence({**status,'landing_result':landing},events,landing_log) and
        'recorder_cleanup_finished' in events and 'exit_trap_finished' in events)
    if not evidence:
        return False
    terminal_wall=max((float(item.get('wall_time',0.)) for item in lifecycle
                       if item.get('event')=='landing_confirmed'),default=0.)
    try:
        live_at=float(live.get('updated_at',0.))
    except (TypeError,ValueError):
        return False
    # An armed live snapshot is stale only when terminal physical evidence is
    # newer. A later armed snapshot contradicts the shutdown and must block retry.
    return live.get('armed') is False or (terminal_wall>0 and live_at<=terminal_wall)


def _safe_startup_failure_after_confirmed_landing(status, run_dir, events, lifecycle,
                                                  landing_log, frames, imported_frames, live):
    """Retry a pre-navigation startup error only after the EXIT trap proves H contact.

    A launcher can start Gazebo/PX4 and recording, then fail during preflight
    before navigation is launched. In that case the EXIT trap requests a safe
    landing and records real contact/disarm, while run_status remains
    startup_failed and has no planned points. Treat that as terminal ground
    evidence; never infer a landing from the startup status itself.
    """
    inspection=status.get('inspection_result') or {}
    landing=_landing_result_from_shutdown_log(landing_log)
    failure=str(status.get('navigation_failure_reason') or '')
    evidence=(status.get('mission')=='startup_failed' and
        # A rejected coverage preflight ("no arming") is the same ground-only
        # startup failure; run_full_inspection.sh now records its verdict.
        (failure=='navigation_launch_not_started' or
         failure.startswith(('coverage_preflight_failed:','px4_first_start_failed:'))) and
        # `no_finalized_bag` is valid only here: the EXIT trap recorded a
        # confirmed landing/disarm after a startup guard stopped the run before
        # any recorder or inspection data could be produced.
        status.get('export') in {'succeeded','csv_only','no_finalized_bag'} and
        inspection.get('completed_points')==0 and inspection.get('planned_points')==0 and
        not status.get('coverage_keys_photographed') and not frames and not imported_frames and
        landing and landing.get('status')=='landed_on_H' and
        isinstance(landing.get('horizontal_error_m'),(int,float)) and landing['horizontal_error_m']<=.5 and
        isinstance(landing.get('vertical_error_m'),(int,float)) and landing['vertical_error_m']<=.15 and
        terminal_h_landing_evidence({**status,'landing_result':landing},events,landing_log) and
        'recorder_cleanup_finished' in events and 'exit_trap_finished' in events)
    if not evidence:
        return False
    terminal_wall=max((float(item.get('wall_time',0.)) for item in lifecycle
                       if item.get('event')=='landing_confirmed'),default=0.)
    try:
        live_at=float(live.get('updated_at',0.))
    except (TypeError,ValueError):
        return False
    return live.get('armed') is False or (terminal_wall>0 and live_at<=terminal_wall)


def _unarmed_preflight_session_evidence(status, run_dir, run_id):
    """Verify an interrupted preflight never armed; this is not landing evidence."""
    # ISS-62 (1 Dec 2026, campaign 3348e5b1 sortie 5): the communication
    # preflight refused to arm and the run was FINALIZED cleanly (session
    # stopped, ISS-50; exit-trap contact and disarm verified). The same bag
    # audit below must still prove that no armed state was ever observed.
    refused_finalized=(status.get('mission')=='startup_failed' and
        status.get('navigation_failure_reason')=='communication_preflight_refused_arming' and
        status.get('export') in {'succeeded','csv_only'} and status.get('disarm_confirmed') is True and
        status.get('flight_attempted') is False and status.get('landing_confirmed') is not True and
        not status.get('coverage_keys_photographed'))
    if not refused_finalized and (status.get('mission')!='startup_failed' or
        status.get('navigation_failure_reason')!='navigation_launch_not_started' or
        status.get('export') not in {'recorder_close_failed','interrupted_unfinalized'} or
        (status.get('return_result') or {}).get('status') not in {'pending','unconfirmed'} or
        ((status.get('landing_result') or {}).get('status') not in {'pending','unconfirmed'}
         if status.get('landing_result') else False) or
        status.get('landing_confirmed') is True or status.get('disarm_confirmed') is True):
        return {'valid':False,'reason':'run_not_an_unfinalized_preflight_failure'}
    if not re.fullmatch(r'full_inspection_\d{8}_\d{6}_\d+',str(run_id)):
        return {'valid':False,'reason':'invalid_run_id'}
    bag=run_dir/'bag'/'bag_0.db3'
    if not bag.is_file():
        return {'valid':False,'reason':'unfinalized_rosbag_missing'}
    container_bag=f'/home/uas/rosbags/{run_id}/bag/bag_0.db3'
    command=("source /opt/ros/humble/setup.bash && "
             "python3 /home/uas/scripts/analysis/audit_unarmed_preflight.py " +
             shlex.quote(container_bag))
    try:
        result=subprocess.run(['docker','exec','uas_sim','bash','-lc',command],
            capture_output=True,text=True,timeout=12,check=False)
        report=json.loads(result.stdout.strip().splitlines()[-1]) if result.stdout.strip() else {}
        report['docker_returncode']=result.returncode
        if result.returncode and not report.get('reason'):
            report['reason']='unarmed_bag_audit_failed'
        return report
    except (OSError,subprocess.TimeoutExpired,ValueError,json.JSONDecodeError) as exc:
        return {'valid':False,'reason':f'{type(exc).__name__}: {str(exc)[:180]}'}


def _pre_navigation_setup_failure(status, run_dir, mission_dir, lifecycle, events):
    """Recognize the known PX4-diagnostic-script mount failure before SITL starts.

    This narrow case has no bag to audit because the launcher exits immediately
    after creating the container. It is retryable only with the exact recorded
    launcher error, zero captures, no navigation/bag artifacts, and a finished
    exit trap whose STARTED flag stayed false. Process inventories are checked
    separately by startup_retry_checks before the retry can be authorized.
    """
    try:
        stages=[json.loads(line) for line in (Path(run_dir)/'stages.jsonl').read_text().splitlines() if line.strip()]
        stage_names={item.get('stage') for item in stages}
        log=(Path(mission_dir)/'executor.log').read_text(errors='replace')
    except (OSError,ValueError,json.JSONDecodeError):
        return False
    expected_errors=(
        "python3: can't open file '/home/uas/scripts/simulation/patch_px4_workqueue_diagnostics.py'",
        f"PermissionError: [Errno 13] Permission denied: '/home/uas/rosbags/{Path(run_dir).name}/px4_startup.sh'",
    )
    try:
        start=log.rfind(f'Journaux et résultats : {run_dir}')
        next_run=log.find('Journaux et résultats : ',start+1) if start>=0 else -1
        recorded=False
        if start>=0:
            failure_positions=[log.find(message,start) for message in expected_errors]
            failure=min((position for position in failure_positions if position>=0),default=-1)
            recorded=(failure>=0 and (next_run<0 or failure<next_run))
    except (TypeError,ValueError):
        recorded=False
    return bool(
        status.get('mission')=='startup_failed' and
        status.get('stop_reason')=='navigation_launch_not_started' and
        status.get('exit_code') in {1,2} and
        (status.get('inspection_result') or {}).get('completed_points',0)==0 and
        not (Path(run_dir)/'navigation.log').exists() and
        not (Path(run_dir)/'bag').exists() and
        not ((Path(run_dir)/'inspection_frames').exists() and
             any((Path(run_dir)/'inspection_frames').glob('*.jpg'))) and
        stage_names in ({'selected','container_ready','cleanup_started'},
                        {'selected','container_ready','assets_ready','cleanup_started'}) and
        'exit_trap_finished' in events and bool(lifecycle) and
        lifecycle[-1].get('event')=='exit_trap_finished' and
        lifecycle[-1].get('started') is False and recorded)


def _checkpoint_proofs_valid(checkpoint_path, mission_id):
    """Verify every completed key still has an intact accepted image and sidecar."""
    try:
        state=json.loads(Path(checkpoint_path).read_text())
        completed=set(state.get('completed',[]))
        total=set(state.get('total_keys',[]))
        proofs={}
        for proof in state.get('observations',[]):
            image=_host_rosbag_path(proof['image']);sidecar=_host_rosbag_path(proof['sidecar'])
            if not image.is_file() or not sidecar.is_file(): continue
            image_hash=hashlib.sha256(image.read_bytes()).hexdigest()
            sidecar_bytes=sidecar.read_bytes();sidecar_hash=hashlib.sha256(sidecar_bytes).hexdigest()
            evidence=json.loads(sidecar_bytes);context=evidence.get('inspection_context') or {}
            if (proof.get('validation') in {'accepted_camera_sidecar_and_sha256','accepted_exposure_and_decoded_image'} and
                evidence.get('accepted') is True and proof.get('image_sha256')==image_hash==evidence.get('image_sha256') and
                proof.get('sidecar_sha256')==sidecar_hash and context.get('coverage_key')==proof.get('coverage_key') and
                context.get('mission_id') in {mission_id,f'appdrone_{mission_id}'}):
                proofs[proof['coverage_key']]=proof
        return bool(total) and completed.issubset(proofs.keys()), len(completed), len(completed.intersection(proofs.keys()))
    except (OSError,KeyError,TypeError,ValueError,json.JSONDecodeError):
        return False,0,0


def _checkpoint_campaign_complete(checkpoint_path, mission_id):
    """A mission is complete only when every planned key has accepted proof."""
    try:
        state=json.loads(Path(checkpoint_path).read_text())
        total=set(state.get('total_keys',[]))
        completed=set(state.get('completed',[]))
        proofs_ok,_,verified=_checkpoint_proofs_valid(checkpoint_path,mission_id)
        return bool(total) and total.issubset(completed) and proofs_ok and verified==len(total)
    except (OSError,TypeError,ValueError,json.JSONDecodeError):
        return False


def _verified_partial_sortie_ready(row, latest):
    """Allow automatic continuation only after a proven, exported H landing."""
    run_dir=Path(latest.get('path',''))
    try:
        status=json.loads((run_dir/'run_status.json').read_text())
        landing_log=(run_dir/'landing.log').read_text(errors='replace')
        events=[json.loads(line).get('event') for line in (run_dir/'lifecycle.jsonl').read_text().splitlines() if line.strip()]
        live=json.loads((ROOT/'rosbags/app_missions'/row['id']/'live.json').read_text())
        checkpoint=json.loads(Path(row['checkpoint_path']).read_text())
    except (OSError,KeyError,TypeError,ValueError,json.JSONDecodeError):
        return False
    returned=status.get('return_result') or {}
    landed=status.get('landing_result') or {}
    total=set(checkpoint.get('total_keys',[]));done=set(checkpoint.get('completed',[]))
    # Nothing left to fly: skip re-hashing every photo each scheduler pass.
    if not total or not done<total: return False
    proofs_ok,_,verified=_checkpoint_proofs_valid(row['checkpoint_path'],row['id'])
    # A persisted operator stop must be honored at the next sortie boundary.
    stop_marker=ROOT/'rosbags/app_missions'/row['id']/'stop.request'
    terminal=('landing_confirmed' in events and
        ('exit_trap_finished' in events or 'postprocessing_reconciled' in events) and
        'recorder_cleanup_finished' in events and
        'Landed and disarmed (shutdown verified)' in landing_log)
    return (not stop_marker.exists() and status.get('mission')=='succeeded' and
        status.get('export') in {'succeeded','csv_only'} and
        returned.get('status')=='returned' and landed.get('status')=='landed_on_H' and
        isinstance(landed.get('horizontal_error_m'),(int,float)) and landed['horizontal_error_m']<=0.5 and
        live.get('armed') is False and terminal and (run_dir/'bag'/'metadata.yaml').is_file() and
        bool(total) and done<total and done.issubset(total) and proofs_ok and verified==len(done))


def startup_retry_checks(conn, row, campaign_lock_held=False):
    """Permit retry only after a zero-progress startup failure cleaned up safely."""
    snapshot=run_snapshot(row)
    runs=sorted(snapshot.get('runs',[]),key=lambda item:item.get('run_id',''))
    latest=runs[-1] if runs else {}
    run_dir=Path(latest.get('path',''))
    try: status=json.loads((run_dir/'run_status.json').read_text())
    except (OSError,json.JSONDecodeError): status={}
    try: lifecycle=[json.loads(line) for line in (run_dir/'lifecycle.jsonl').read_text().splitlines() if line.strip()]
    except (OSError,json.JSONDecodeError): lifecycle=[]
    events={item.get('event') for item in lifecycle}
    try: landing_log=(run_dir/'landing.log').read_text(errors='replace')
    except OSError: landing_log=''
    frames=list((run_dir/'inspection_frames').glob('*.jpg')) if (run_dir/'inspection_frames').is_dir() else []
    mission_dir=ROOT/'rosbags/app_missions'/row['id']
    try: live=json.loads((mission_dir/'live.json').read_text())
    except (OSError,json.JSONDecodeError): live={}
    checks=[]
    def add(name,passed,detail): checks.append({'name':name,'passed':bool(passed),'detail':detail})
    startup_safe=(status.get('mission')=='startup_failed' and (status.get('inspection_result') or {}).get('completed_points',0)==0 and not frames and not latest.get('frames'))
    setup_failure=_pre_navigation_setup_failure(status,run_dir,mission_dir,lifecycle,events) if startup_safe else False
    unarmed_preflight=_unarmed_preflight_session_evidence(status,run_dir,latest.get('run_id')) if startup_safe else {'valid':False,'reason':'not_a_zero_capture_startup_failure'}
    try: sortie=json.loads((ROOT/'rosbags/app_missions'/row['id']/'last_sortie.json').read_text())
    except (OSError,json.JSONDecodeError): sortie={}
    landing=sortie.get('landing_result') or status.get('landing_result') or {}
    return_safe=(status.get('mission')=='navigation_failed' and status.get('run')==str(run_dir) and sortie.get('run')==str(run_dir) and
        len(sortie.get('coverage_keys_photographed') or [])>0 and
        (sortie.get('return_result') or {}).get('status')=='returned' and
        landing.get('status')=='landed_on_H' and isinstance(landing.get('horizontal_error_m'),(int,float)) and
        landing['horizontal_error_m']<=0.5)
    successful_partial=(status.get('mission')=='succeeded' and status.get('run')==str(run_dir) and
        status.get('export') in {'succeeded','csv_only'} and sortie.get('run')==str(run_dir) and
        len(sortie.get('coverage_keys_photographed') or [])>0 and
        (sortie.get('return_result') or {}).get('status')=='returned' and
        landing.get('status')=='landed_on_H' and isinstance(landing.get('horizontal_error_m'),(int,float)) and
        landing['horizontal_error_m']<=0.5)
    if successful_partial:
        try:
            checkpoint=json.loads(Path(row['checkpoint_path']).read_text())
            total=set(checkpoint.get('total_keys',[]));done=set(checkpoint.get('completed',[]))
            successful_partial=bool(total) and done<total
        except (OSError,TypeError,ValueError,json.JSONDecodeError):
            successful_partial=False
    no_progress_safe=_safe_return_without_progress(status,sortie,run_dir,events,landing_log,frames)
    checkpoint_ok,checkpoint_total,checkpoint_valid=_checkpoint_proofs_valid(row['checkpoint_path'],row['id'])
    no_progress_safe=no_progress_safe and checkpoint_ok
    ground_abort_safe=(_safe_ground_abort_without_progress(status,run_dir,events,lifecycle,
        landing_log,frames,latest.get('frames') or [],live) and checkpoint_ok)
    startup_landed_safe=(_safe_startup_failure_after_confirmed_landing(status,run_dir,events,lifecycle,
        landing_log,frames,latest.get('frames') or [],live) and checkpoint_ok)
    resumable_state=(row['state'] in {'failed','finished'} or
        (row['state']=='recovery_required' and
         (startup_safe or return_safe or no_progress_safe or ground_abort_safe or successful_partial)))
    add('mission_resumable_state',resumable_state,
        'La mission a une sortie terminale vérifiable.' if resumable_state else
        f"État actuel: {row['state']}; la dernière sortie ne justifie pas de lever le verrou de récupération.")
    add('checkpoint_proofs_intact',checkpoint_ok,
        f'{checkpoint_valid}/{checkpoint_total} points du checkpoint conservent leurs preuves.' if checkpoint_ok else
        f'Checkpoint non vérifiable : {checkpoint_valid}/{checkpoint_total} points vérifiés.')
    add('latest_failure_is_retryable',startup_safe and (unarmed_preflight.get('valid') or startup_landed_safe or setup_failure or not status.get('navigation_failure_reason')) or return_safe or no_progress_safe or ground_abort_safe or successful_partial,
        ('Échec de préparation avant PX4/navigation; l’erreur de montage est identifiée, aucun artefact de vol n’existe et les inventaires de processus doivent rester vides.' if setup_failure else
         'Échec avant navigation; le bag confirme qu’aucun état armé n’a été observé. L’atterrissage ancien reste non confirmé.'
         if unarmed_preflight.get('valid') else 'Le dernier run est un échec de démarrage sans capture.' if startup_safe else
        'Le dernier run a des captures et confirme le retour au H à moins de 0,5 m.' if return_safe else
        'La sortie est réussie, le retour au H et l’export sont confirmés, et le checkpoint reste incomplet.' if successful_partial else
        'Le dernier run n’a validé aucune photo, mais l’atterrissage au H, le désarmement et l’export sont confirmés; checkpoint intact.' if no_progress_safe else
        'Le dernier run a échoué sans photo; les journaux terminalisés confirment le contact au H et le désarmement.' if ground_abort_safe else
        'Le dernier run ne satisfait pas les preuves requises pour une reprise sûre.'))
    landed=(terminal_h_landing_evidence(status,events,landing_log) and
            'recorder_cleanup_finished' in events and 'exit_trap_finished' in events and
            status.get('export') in {'succeeded','csv_only'})
    # A startup failure before launch_obstacle_stack starts the simulator has
    # no flight to land or disarm. Accept only the explicit launcher evidence
    # that cleanup ran with STARTED=0; the process inventories below still
    # have to prove that no SITL process remains. Once STARTED=1, terminal
    # landing and disarm evidence remain mandatory.
    startup_clean=(startup_safe and 'exit_trap_finished' in events and
        bool(lifecycle) and lifecycle[-1].get('started') is False and
        status.get('landing_confirmed') is not True and status.get('disarm_confirmed') is not True)
    terminal_safe=landed or startup_clean or startup_landed_safe or ground_abort_safe or bool(unarmed_preflight.get('valid'))
    terminal_detail=('Le lancement a échoué avant le démarrage du simulateur; le nettoyage est terminé et aucun atterrissage n’est revendiqué.'
        if startup_clean else 'Le prévol a échoué avant le contrôleur; le journal terminal confirme le contact au H et le désarmement.' if startup_landed_safe else 'Le run a échoué sans photo; le journal terminal confirme le contact au H et le désarmement.' if ground_abort_safe else 'Le nettoyage du run confirme atterrissage et désarmement.' if landed else
        ('Le bag MAVROS confirme qu’aucun message armé n’a été observé; la session SITL est arrêtée et l’atterrissage n’est pas revendiqué.'
         if unarmed_preflight.get('valid') else 'La preuve de fin au sol est absente.'))
    add('shutdown_safe_for_retry',terminal_safe,terminal_detail)
    unarmed_preflight_required=bool(startup_safe and status.get('navigation_failure_reason') and not startup_landed_safe and not setup_failure)
    add('preflight_unarmed_bag_verified',
        (not unarmed_preflight_required) or bool(unarmed_preflight.get('valid')),
        ('non applicable: aucun échec de lancement de navigation à auditer' if not unarmed_preflight_required
         else json.dumps(unarmed_preflight,ensure_ascii=False,sort_keys=True)[:500]))
    # A documented SITL-loss decision belongs only to the interrupted-session
    # recovery path. Safe retries after a verified H landing or startup failure
    # must not depend on that unrelated record; their own landing, disarm,
    # export, checkpoint and process checks below remain mandatory.
    add('campaign_lock_free',campaign_lock_held,'Verrou détenu pour la vérification.' if campaign_lock_held else 'Verrou de campagne indisponible.')
    other=conn.execute("SELECT id,state FROM missions WHERE id<>? AND state IN ('queued','running','stop_requested','recovery_required','interrupted_sitl') LIMIT 1",(row['id'],)).fetchone()
    add('no_other_mission',other is None,'Aucune autre mission en attente ou active.' if other is None else f"Mission concurrente {other['id']} ({other['state']}).")
    try:
        ps=subprocess.run(['ps','-eo','pid=,comm=,args='],capture_output=True,text=True,timeout=4,check=True).stdout
        active=active_sitl_process_lines(ps)
        add('host_sitl_absent',not active,'Aucun processus SITL/navigation hôte.' if not active else 'Un processus SITL/navigation hôte est actif.')
    except Exception as exc: add('host_sitl_absent',False,f'Inventaire processus indisponible: {type(exc).__name__}')
    try:
        containers=subprocess.run(['docker','ps','--format','{{.Names}}'],capture_output=True,text=True,timeout=6,check=True).stdout.splitlines()
        active=[]
        for name in containers:
            if name=='uas_sim' or name.startswith('uas_sim_'):
                probe=subprocess.run(['docker','exec',name,'sh','-lc','ps -eo pid=,comm=,args='],capture_output=True,text=True,timeout=6)
                matches=active_sitl_process_lines(probe.stdout)
                if probe.returncode or matches: active.append(f'{name}: {"; ".join(matches[:3]) or probe.stderr.strip()[:200]}')
        add('docker_sitl_absent',not active,'Aucun processus SITL dans les conteneurs.' if not active else 'Processus SITL encore actif: '+', '.join(active))
    except Exception as exc: add('docker_sitl_absent',False,f'Inventaire Docker indisponible: {type(exc).__name__}')
    return {'retryable':all(item['passed'] for item in checks),'run_id':latest.get('run_id'),
        'retry_kind':'safe_returned_sortie' if return_safe or successful_partial else 'safe_return_no_progress' if no_progress_safe else 'safe_ground_abort' if ground_abort_safe else 'startup_failure_after_confirmed_landing' if startup_landed_safe else 'unarmed_preflight_session_lost' if unarmed_preflight.get('valid') else 'pre_navigation_setup_failure' if setup_failure else 'startup_failure' if startup_safe else None,'checks':checks}


def outside_h_restart_checks(conn, row, campaign_lock_held=False):
    """Allow only an explicit new SITL session after a confirmed, disarmed outside-H landing."""
    snapshot=run_snapshot(row)
    runs=sorted(snapshot.get('runs',[]),key=lambda item:item.get('run_id',''))
    latest=runs[-1] if runs else {}
    run_dir=Path(latest.get('path',''))
    try: status=json.loads((run_dir/'run_status.json').read_text())
    except (OSError,json.JSONDecodeError): status={}
    try: sortie=json.loads((ROOT/'rosbags/app_missions'/row['id']/'last_sortie.json').read_text())
    except (OSError,json.JSONDecodeError): sortie={}
    try: live=json.loads((ROOT/'rosbags/app_missions'/row['id']/'live.json').read_text())
    except (OSError,json.JSONDecodeError): live={}
    try: lifecycle=[json.loads(line) for line in (run_dir/'lifecycle.jsonl').read_text().splitlines() if line.strip()]
    except (OSError,json.JSONDecodeError): lifecycle=[]
    events={item.get('event') for item in lifecycle}
    try: landing_log=(run_dir/'landing.log').read_text(errors='replace')
    except OSError: landing_log=''
    # run_status.json is written by the terminal EXIT-trap verifier and is
    # authoritative for a completed run. last_sortie.json/live.json are live
    # snapshots and can legitimately remain pending/armed after the process
    # has exited; do not let those stale snapshots erase terminal evidence.
    same_run=sortie.get('run')==str(run_dir) or status.get('run')==str(run_dir)
    verified_terminal_status=(same_run and status.get('landing_result_source')=='verified_exit_trap_contact'
        and status.get('disarm_confirmed') is True
        and status.get('export') in {'succeeded','csv_only'})
    result=(status.get('landing_result') if verified_terminal_status else None) or sortie.get('landing_result') or status.get('landing_result') or {}
    return_result=(status.get('return_result') if verified_terminal_status else None) or sortie.get('return_result') or status.get('return_result') or {}
    contact_evidence=verified_post_run_contact_evidence(run_dir,row['id'],latest.get('run_id'),status,sortie)
    if contact_evidence:
        result=dict(result,status='outside_H',reason='landing_outside_H',
                    landing_confirmation_source='post_run_physical_contact_check.json')
    checks=[]
    def add(name,passed,detail): checks.append({'name':name,'passed':bool(passed),'detail':str(detail)[:500]})
    add('mission_waits_for_recovery',row['state']=='recovery_required',
        'La mission est verrouillée en recovery_required.' if row['state']=='recovery_required' else f"État actuel: {row['state']}.")
    failure_status=(status.get('mission')=='navigation_failed' or
                    (status.get('mission')=='runtime_failed' and
                     status.get('stop_reason')=='landing_outside_H'))
    exit_trap_outside=verified_exit_trap_contact_terminal(status,events,landing_log,run_dir)
    latest_outside=(exit_trap_outside or (failure_status and
        sortie.get('run')==str(run_dir) and return_result.get('status')=='failed' and
        result.get('status')=='outside_H' and
        isinstance(result.get('horizontal_error_m'),(int,float)) and result['horizontal_error_m']>0.5))
    add('latest_run_confirmed_outside_H',latest_outside,
        f"Run {latest.get('run_id')} : outside_H à {result.get('horizontal_error_m')} m." if latest_outside else 'Le dernier run ne contient pas la preuve terminale attendue d’un atterrissage hors H.')
    terminal=(terminal_landing_and_disarm_confirmed(status,events,landing_log,live) or
              terminal_outside_h_contact_confirmed(status,events,landing_log,live) or
              verified_exit_trap_contact_terminal(status,events,landing_log,run_dir) or
              bool(contact_evidence and live.get('armed') is False))
    add('terminal_landing_and_disarm_confirmed',terminal,
        ('La mesure post-run confirme un contact physique stable et désarmé hors H; l’atterrissage au H reste refusé.'
         if contact_evidence else 'Le journal terminal confirme atterrissage, désarmement et export terminé.'
         if terminal else 'La preuve terminale d’atterrissage, de désarmement ou d’export manque.'))

    checkpoint_path=Path(row['checkpoint_path'])
    checkpoint_ok=False;checkpoint_detail='Checkpoint absent ou illisible.';verified=set()
    total=set();completed=set()
    try:
        state=json.loads(checkpoint_path.read_text())
        total=set(state.get('total_keys',[]));completed=set(state.get('completed',[]))
        observations=state.get('observations',[])
        for proof in observations:
            image=_host_rosbag_path(proof['image']);sidecar=_host_rosbag_path(proof['sidecar'])
            if not image.is_file() or not sidecar.is_file(): continue
            image_hash=hashlib.sha256(image.read_bytes()).hexdigest()
            sidecar_bytes=sidecar.read_bytes();sidecar_hash=hashlib.sha256(sidecar_bytes).hexdigest()
            evidence=json.loads(sidecar_bytes);context=evidence.get('inspection_context') or {}
            if (evidence.get('accepted') is True and proof.get('image_sha256')==image_hash==evidence.get('image_sha256') and
                proof.get('sidecar_sha256')==sidecar_hash and context.get('coverage_key')==proof.get('coverage_key') and
                context.get('mission_id') in {row['id'],f"appdrone_{row['id']}"}):
                verified.add(proof['coverage_key'])
        digest=hashlib.sha256()
        with GLB.open('rb') as stream:
            for block in iter(lambda:stream.read(1024*1024),b''): digest.update(block)
        checkpoint_ok=_checkpoint_coverage_verified(
            state.get('total_keys',[]),completed,verified,
            state.get('asset_sha256')==digest.hexdigest())
        checkpoint_detail=f"{len(verified)}/{len(total)} preuves vérifiées; {len(completed)} clés terminées; asset={'conforme' if state.get('asset_sha256')==digest.hexdigest() else 'différent'}"
    except Exception as exc:
        checkpoint_detail=f'{type(exc).__name__}: {str(exc)[:180]}'
    add('checkpoint_integrity_verified',checkpoint_ok,checkpoint_detail)

    alive=process_alive(row)
    add('mission_launcher_absent',not alive,'Le PID du lanceur est toujours actif.' if alive else 'Le processus du lanceur est absent.')
    try:
        listing=subprocess.run(['ps','-eo','pid=,comm=,args='],capture_output=True,text=True,timeout=4,check=True).stdout
        active=active_sitl_process_lines(listing)
        add('host_sitl_absent',not active,'Aucun processus Gazebo/PX4/navigation sur l’hôte.' if not active else '; '.join(active[:4]))
    except Exception as exc: add('host_sitl_inventory',False,f'{type(exc).__name__}: inventaire hôte indisponible')
    docker_inventory_complete=False
    try:
        containers=subprocess.run(['docker','ps','--format','{{.Names}}\t{{.Image}}\t{{.Command}}'],capture_output=True,text=True,timeout=6,check=True).stdout.splitlines()
        candidates=[]
        for line in containers:
            fields=line.split('\t',2)
            if len(fields)==3 and (fields[0]=='uas_sim' or fields[0].startswith('uas_sim_') or any(t in (fields[1]+' '+fields[2]).lower() for t in ('gazebo','px4-autopilot','px4_sitl'))): candidates.append(fields[0])
        active=[]
        for name in candidates:
            probe=subprocess.run(['docker','exec',name,'sh','-lc','ps -eo pid=,comm=,args='],capture_output=True,text=True,timeout=6)
            matches=active_sitl_process_lines(probe.stdout)
            if probe.returncode or matches: active.append(f'{name}: {"; ".join(matches[:3]) or probe.stderr.strip()[:200]}')
        docker_inventory_complete=not active
        add('docker_sitl_absent',not active,'Aucun processus SITL dans les conteneurs.' if not active else '; '.join(active[:4]))
    except Exception as exc: add('docker_inventory_available',False,f'{type(exc).__name__}: inventaire Docker indisponible')
    try:
        tmux=subprocess.run(['tmux','has-session','-t','uas_obstacle'],capture_output=True,text=True,timeout=3)
        add('launcher_tmux_absent',tmux.returncode!=0,'Aucune session tmux uas_obstacle.' if tmux.returncode else 'Session uas_obstacle encore présente.')
    except FileNotFoundError as exc:
        # The containerized executor has no view of WSL's tmux socket. A
        # successful Docker-wide process inventory is the authoritative
        # check for a live manual Gazebo/PX4 session in this deployment.
        isolated_container=Path('/.dockerenv').exists()
        passed=isolated_container and docker_inventory_complete
        add('launcher_tmux_absent',passed,
            'tmux hôte non visible depuis le conteneur; inventaire complet des processus SITL Docker sans processus actif.'
            if passed else f'{type(exc).__name__}: état tmux inconnu')
    except Exception as exc: add('launcher_tmux_inventory',False,f'{type(exc).__name__}: état tmux inconnu')
    other=conn.execute("SELECT id,state FROM missions WHERE id<>? AND state IN ('queued','running','stop_requested','recovery_required','interrupted_sitl') LIMIT 1",(row['id'],)).fetchone()
    add('no_other_mission',other is None,'Aucune autre mission ne bloque le simulateur.' if not other else f"Mission concurrente {other['id']} ({other['state']}).")
    add('campaign_lock_available',campaign_lock_held,'Verrou détenu par la récupération explicite.' if campaign_lock_held else 'Verrou de campagne indisponible.')
    return {'mission_id':row['id'],'state':row['state'],'run_id':latest.get('run_id'),
        'checkpoint_summary':checkpoint_detail,'verified_points':len(verified),'total_points':len(total),
        'last_landing_error_m':result.get('horizontal_error_m'),
        'recoverable':all(item['passed'] for item in checks),'checks':checks}


def terminal_landing_and_disarm_confirmed(status, events, landing_log, live):
    """Accept either finalized export profile without weakening flight proof."""
    return (status.get('export') in {'succeeded','csv_only'} and
        terminal_h_landing_evidence(status,events,landing_log) and
        'recorder_cleanup_finished' in events and 'exit_trap_finished' in events and
        live.get('armed') is False)


def terminal_h_landing_evidence(status, events, landing_log):
    """Recognize both controller log formats while requiring measured H contact."""
    landing=status.get('landing_result') or {}
    distance=landing.get('horizontal_error_m')
    log_proves_disarm=('Landed and disarmed (shutdown verified)' in landing_log or
                       'Physical contact and disarm verified' in landing_log)
    return ('landing_confirmed' in events and log_proves_disarm and
        landing.get('status')=='landed_on_H' and isinstance(distance,(int,float)) and distance<=.5)


def terminal_outside_h_contact_confirmed(status, events, landing_log, live):
    """Permit a fresh-session recovery after proven outside-H contact, never as a successful return."""
    landing=status.get('landing_result') or {}
    distance=landing.get('horizontal_error_m')
    # A navigation process loss is recorded as runtime_failed even when its
    # EXIT trap subsequently proves a complete, disarmed outside-H landing.
    # Accept that classification only with the exact terminal reason; all
    # physical-contact and export evidence below remains mandatory.
    failure_status=(status.get('mission')=='navigation_failed' or
                    (status.get('mission')=='runtime_failed' and
                     status.get('stop_reason')=='landing_outside_H'))
    log_proves_contact=('Physical contact and disarm verified' in landing_log or
                        'Landed and disarmed (shutdown verified)' in landing_log)
    return (failure_status and
        status.get('export') in {'succeeded','csv_only'} and
        status.get('landing_result_source')=='verified_exit_trap_contact' and
        status.get('disarm_confirmed') is True and
        landing.get('status')=='outside_H' and isinstance(distance,(int,float)) and distance>.5 and
        'landing_confirmed' in events and log_proves_contact and
        'recorder_cleanup_finished' in events and 'exit_trap_finished' in events)


def verified_exit_trap_contact_terminal(status, events, landing_log, run_dir):
    """Reconcile a stale navigation summary with independently verified cleanup.

    This does not turn an outside-H landing into a successful return. It only
    allows the explicit new-SITL recovery path when the EXIT trap log records
    physical contact/disarm and the recorder/export lifecycle is terminal.
    Older run_status files may contain the same measured outside-H position
    but still say navigation_summary/disarm=false; reconcile those fields in
    memory from the later structured EXIT-trap evidence instead of rewriting
    the archived run or weakening the landing-distance requirement.
    """
    landing=_landing_result_from_shutdown_log(landing_log)
    recorded=status.get('landing_result') or {}
    distance=landing.get('horizontal_error_m') if landing else None
    return bool(
        landing and landing.get('status')=='outside_H' and
        isinstance(distance,(int,float)) and distance>.5 and
        status.get('mission') in {'navigation_failed','runtime_failed'} and
        status.get('stop_reason')=='landing_outside_H' and
        status.get('export') in {'succeeded','csv_only'} and
        status.get('run')==str(run_dir) and
        recorded.get('status')=='outside_H' and
        isinstance(recorded.get('horizontal_error_m'),(int,float)) and
        abs(recorded['horizontal_error_m']-distance)<1e-3 and
        (status.get('return_result') or {}).get('status')=='failed' and
        (status.get('return_result') or {}).get('reason')=='landing_outside_H' and
        'landing_requested' in events and 'landing_confirmed' in events and
        'recorder_cleanup_finished' in events and 'exit_trap_finished' in events
    )


def outside_h_restart_record_path(mission_dir, run_id):
    """Keep each explicit restart authorization idempotent per failed sortie."""
    if not isinstance(run_id, str) or not re.fullmatch(r'full_inspection_\d{8}_\d{6}_\d+', run_id):
        raise ValueError('invalid_run_id_for_outside_h_restart')
    return Path(mission_dir) / f'outside_h_restart_{run_id}.json'


def outside_h_restart_record_matches(path, mission_id, run_id):
    """Validate a prior explicit authorization for a retry before any new run exists."""
    try:
        record=json.loads(Path(path).read_text())
    except (OSError,json.JSONDecodeError):
        return False
    return (record.get('mission_id')==mission_id and
        record.get('previous_run_id')==run_id and
        record.get('landing_result')=='outside_H' and
        record.get('landing_confirmed') is True and
        record.get('disarm_confirmed') is True and
        record.get('new_simulation_must_initialize_at_H') is True and
        record.get('normal_preflight_required') is True)


def reconcile_unstarted_outside_h_restarts(conn):
    """Return a spawn failure to explicit recovery only when no new run began."""
    rows=conn.execute("SELECT * FROM missions WHERE state='start_failed'").fetchall()
    for row in rows:
        runs=sorted(run_snapshot(row).get('runs',[]),key=lambda item:item.get('run_id',''))
        if not runs:
            continue
        previous_run_id=runs[-1].get('run_id')
        mission_dir=ROOT/'rosbags/app_missions'/row['id']
        record_path=outside_h_restart_record_path(mission_dir,previous_run_id) if previous_run_id else None
        if not record_path or not outside_h_restart_record_matches(record_path,row['id'],previous_run_id):
            continue
        try:
            events=[json.loads(line) for line in (mission_dir/'lifecycle.jsonl').read_text().splitlines() if line.strip()]
        except (OSError,json.JSONDecodeError):
            continue
        authorization_indices=[i for i,event in enumerate(events)
            if event.get('event') in {'fresh_sitl_restart_after_outside_H_authorized','fresh_sitl_restart_retry_authorized'}
            and event.get('previous_run_id')==previous_run_id]
        if not authorization_indices:
            continue
        after=events[authorization_indices[-1]+1:]
        spawn_failed=any(event.get('event')=='process_spawn_failed' for event in after)
        process_started=any(event.get('event')=='process_spawned' for event in after)
        # The executor's process spawn failed before a child/run existed. Keep
        # the explicit outside-H recovery gate visible for an admin retry.
        if spawn_failed and not process_started:
            conn.execute("UPDATE missions SET state='recovery_required',updated=? WHERE id=?",
                (time.time(),row['id']))
            conn.commit()
            log_lifecycle(mission_dir,'outside_h_restart_spawn_failure_reconciled',
                previous_run_id=previous_run_id,error=str(row['error'])[:300],
                retry_requires_explicit_admin_action=True)


def verified_post_run_contact_evidence(run_dir,mission_id,run_id,status,sortie):
    """Accept an append-only physical-contact check without rewriting run history."""
    path=Path(run_dir)/'post_run_physical_contact_check.json'
    try: evidence=json.loads(path.read_text())
    except (OSError,json.JSONDecodeError): return None
    original=status.get('landing_result') or {}
    original_pos=original.get('position_world')
    position=evidence.get('position_world')
    if not (isinstance(original_pos,list) and isinstance(position,list) and len(original_pos)==3 and len(position)==3):
        return None
    try:
        position_error=math.dist([float(x) for x in original_pos],[float(x) for x in position])
        h_error=float(evidence['horizontal_error_m'])
        original_h=float(original['horizontal_error_m'])
        settled=float(evidence['stable_duration_s'])>=.5
        fresh_status=((status.get('mission')=='navigation_failed' or
                       (status.get('mission')=='runtime_failed' and
                        status.get('stop_reason')=='landing_outside_H')) and
                      status.get('export') in {'succeeded','csv_only'} and
                      (sortie.get('return_result') or {}).get('status')=='failed')
        return (evidence if evidence.get('schema_version')==1 and
                evidence.get('mission_id')==mission_id and evidence.get('run_id')==run_id and
                evidence.get('armed') is False and evidence.get('landed_state')==1 and
                evidence.get('physical_contact_settled') is True and settled and
                evidence.get('landing_result')=='outside_H' and h_error>.5 and
                abs(h_error-original_h)<.05 and position_error<.05 and fresh_status and
                evidence.get('run_status_sha256')==hashlib.sha256((Path(run_dir)/'run_status.json').read_bytes()).hexdigest()
                else None)
    except (KeyError,TypeError,ValueError,OSError):
        return None


def _checkpoint_coverage_verified(total_keys, completed_keys, verified_keys, asset_matches):
    """Validate any mission's checkpoint size without assuming B13's 96 points."""
    total_list=list(total_keys)
    total=set(total_list)
    completed=set(completed_keys)
    verified=set(verified_keys)
    return (bool(total) and len(total_list)==len(total) and completed<=total and
            completed==verified and bool(asset_matches))


def record_sitl_loss_interruption(row, check_result, admin_id):
    """Record an administrative SITL-loss decision without touching live telemetry."""
    mission_dir=ROOT/'rosbags/app_missions'/row['id']
    run_id=check_result['run_id']
    run_dir=ROOT/'rosbags'/run_id
    plan=json.loads((run_dir/'coverage_plan.json').read_text())
    checkpoint=json.loads(Path(row['checkpoint_path']).read_text())
    run_status_path=run_dir/'run_status.json'
    decision_path=mission_dir/'recovery_decision.json'
    if decision_path.exists():
        raise RuntimeError('recovery_decision_already_exists')
    original_status=run_status_path.read_bytes() if run_status_path.exists() else None
    backup_path=run_dir/'run_status_before_session_loss.json'
    if original_status is not None:
        try:
            previous=json.loads(original_status)
        except (json.JSONDecodeError,UnicodeDecodeError) as exc:
            raise RuntimeError('old_run_status_unreadable') from exc
        if previous.get('mission')!='interrupted_session_lost':
            if backup_path.exists():
                if backup_path.read_bytes()!=original_status:
                    raise RuntimeError('old_run_status_backup_mismatch')
            else:
                descriptor=os.open(backup_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644)
                with os.fdopen(descriptor,'wb') as stream:
                    stream.write(original_status);stream.flush();os.fsync(stream.fileno())
    decision={
        'decision':'interrupted_session_lost','label':'Interrompu — session de simulation perdue',
        'mission_id':row['id'],'run_id':run_id,'admin_user_id':admin_id,
        'decided_at':time.time(),'reason':'Administrateur a confirmé la perte de la session Gazebo/PX4 SITL après vérification des processus.',
        'checks':check_result['checks'],'checkpoint_path':row['checkpoint_path'],
        'checkpoint_summary':check_result['checkpoint_summary'],
        'landing_confirmed':False,'disarm_confirmed':False,
        'live_json_modified':False,
    }
    status={
        'schema_version':1,'mission':'interrupted_session_lost',
        'mission_label':'Interrompu — session de simulation perdue',
        'export':'interrupted_unfinalized','mission_id':row['id'],'run_id':run_id,
        'run':str(run_dir),'asset_sha256':checkpoint.get('asset_sha256'),
        'source_configuration_sha256':checkpoint.get('source_configuration_sha256'),
        'source_json_sha256':checkpoint.get('source_json_sha256'),
        'sortie':plan.get('sortie',{}),'inspection_result':{'completed_points':check_result['verified_points'],'total_points':check_result['total_points']},
        'return_result':{'status':'unconfirmed','reason':'simulation_session_lost'},
        'landing_result':{'status':'unconfirmed','reason':'Aucune preuve terminale; session SITL perdue.'},
        'landing_confirmed':False,'disarm_confirmed':False,
        'recovery_decision_path':str(decision_path),'admin_user_id':admin_id,
    }
    temporary_status=run_status_path.with_name(f'.{run_status_path.name}.{uuid.uuid4().hex}.tmp')
    descriptor=os.open(temporary_status,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644)
    with os.fdopen(descriptor,'w') as stream:
        json.dump(status,stream,ensure_ascii=False,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    if original_status is not None:
        os.replace(temporary_status,run_status_path)
    else:
        os.link(temporary_status,run_status_path)
        temporary_status.unlink()
    descriptor=os.open(decision_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(descriptor,'w') as stream:
        json.dump(decision,stream,ensure_ascii=False,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    log_lifecycle(mission_dir,'sitl_session_loss_confirmed',run_id=run_id,admin_user_id=admin_id,
        landing_confirmed=False,disarm_confirmed=False,checkpoint_summary=check_result['checkpoint_summary'])
    return decision


def log_lifecycle(mission_dir, event, **fields):
    """Append executor/run handoff facts without storing request secrets."""
    path=Path(mission_dir)/'lifecycle.jsonl'
    try:
        boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    except OSError:
        boot_id=None
    item={'event':event,'wall_time':time.time(),'monotonic':time.monotonic(),
          'host_boot_id':boot_id,**fields}
    try:
        with path.open('a') as stream:
            stream.write(json.dumps(item,separators=(',',':'),allow_nan=False)+'\n')
            stream.flush();os.fsync(stream.fileno())
    except (OSError,TypeError,ValueError) as exc:
        print(f'[APP_EXECUTOR] lifecycle_log_failed mission_dir={Path(mission_dir).name} error={type(exc).__name__}',flush=True)


def reconcile(conn, row):
    if row['state']=='finished':
        # A successful per-sortie summary is not a completed campaign. If its
        # durable checkpoint still has work, queue the next sortie only after
        # export, disarm, H landing and every existing photo proof are verified.
        snapshot=run_snapshot(row)
        runs=sorted(snapshot.get('runs',[]),key=lambda item:item.get('run_id',''))
        latest=runs[-1] if runs else {}
        if (latest.get('run_status') and
                _verified_partial_sortie_ready(row,latest) and
                not _checkpoint_campaign_complete(row['checkpoint_path'],row['id'])):
            other=conn.execute("SELECT id FROM missions WHERE id<>? AND state IN ('queued','running','stop_requested','recovery_required','interrupted_sitl') LIMIT 1",(row['id'],)).fetchone()
            if other is None:
                log_lifecycle(ROOT/'rosbags/app_missions'/row['id'],'partial_campaign_sortie_verified',
                    run_id=latest.get('run_id'),checkpoint_path=row['checkpoint_path'],
                    completed=len(json.loads(Path(row['checkpoint_path']).read_text()).get('completed',[])),
                    next_action='queue_next_sortie_after_H_landing')
                conn.execute("UPDATE missions SET state='queued',updated=?,error='' WHERE id=?",
                    (time.time(),row['id']))
                conn.commit()
                return conn.execute('SELECT * FROM missions WHERE id=?',(row['id'],)).fetchone()
    if row['state'] in {'recovery_required','failed'} and row['pid'] and process_alive(row):
        # The recorded exit was wrong: the launcher still runs for this
        # mission. Restore supervision (status, stop) instead of leaving a
        # flight under a terminal label.
        log_lifecycle(ROOT/'rosbags/app_missions'/row['id'],'process_readopted',
            previous_state=row['state'],new_state='running',pid=row['pid'])
        conn.execute("UPDATE missions SET state='running',updated=?,error='' WHERE id=?",(time.time(),row['id']))
        conn.commit()
        return conn.execute('SELECT * FROM missions WHERE id=?',(row['id'],)).fetchone()
    if row['state'] in ACTIVE and row['pid'] and row['state']!='interrupted_sitl':
        if process_alive(row):
            row=conn.execute('SELECT * FROM missions WHERE id=?',(row['id'],)).fetchone()
        else:
            snap=run_snapshot(row)
            has_final=any(r.get('mission_summary') for r in snap.get('runs',[]))
            runs=sorted(snap.get('runs',[]),key=lambda r:r.get('run_id',''))
            latest=runs[-1] if runs else {}
            status=latest.get('run_status') or {}
            summary=latest.get('mission_summary') or {}
            landing=status.get('return_result') or summary.get('return_result') or {}
            landing_result=status.get('landing_result') or summary.get('landing_result') or {}
            landed=(landing.get('status') in {'returned','landed_on_H'} or
                    (landing_result.get('status')=='landed_on_H' and
                     status.get('landing_confirmed') is True and
                     status.get('disarm_confirmed') is True) or
                    # Never left H (return not_attempted): the verified EXIT
                    # trap contact/disarm on H is the terminal ground evidence.
                    (status.get('flight_attempted') is False and
                     landing_result.get('status')=='landed_on_H' and
                     isinstance(landing_result.get('horizontal_error_m'),(int,float)) and
                     landing_result['horizontal_error_m']<=.5 and
                     status.get('landing_result_source')=='verified_exit_trap_contact' and
                     status.get('disarm_confirmed') is True))
            latest_failed=status.get('mission') in {'startup_failed','navigation_failed'}
            sortie_completed=status.get('mission')=='succeeded' or (
                summary.get('inspection_completed') is True and landed and not latest_failed)
            checkpoint_path=Path(row['checkpoint_path'])
            campaign_complete=_checkpoint_campaign_complete(checkpoint_path,row['id'])
            completed=sortie_completed and campaign_complete
            startup_never_started=False
            if latest_failed and status.get('mission')=='startup_failed':
                try:
                    run_events=[json.loads(line) for line in
                        (Path(latest.get('path',''))/'lifecycle.jsonl').read_text().splitlines()
                        if line.strip()]
                    startup_never_started=bool(run_events and
                        run_events[-1].get('event')=='exit_trap_finished' and
                        run_events[-1].get('started') is False and
                        status.get('landing_confirmed') is not True and
                        status.get('disarm_confirmed') is not True)
                except (OSError,json.JSONDecodeError):
                    startup_never_started=False
            # A vanished run without terminal landing evidence stays locked for
            # explicit recovery. A generic pending status is not a safe landing.
            safe_failure=latest_failed and (startup_never_started or landed)
            if not runs:
                safe_failure=safe_preflight_refusal(row,snap)
            # A sortie whose navigation fell back on a safety fault but whose
            # drone is confirmed landed ON H and disarmed is a finished sortie,
            # not a failed building: finish when the checkpoint proves every
            # view, otherwise queue the next sortie, but only if this sortie
            # made verified progress (no endless retry of a repeating fault).
            on_h=(landing_result.get('status')=='landed_on_H' and status.get('disarm_confirmed') is True and
                  isinstance(landing_result.get('horizontal_error_m'),(int,float)) and landing_result['horizontal_error_m']<=.5)
            fallback_on_h=status.get('mission')=='navigation_failed' and on_h
            progressed=bool(status.get('coverage_keys_photographed'))
            state=('finished' if completed or (fallback_on_h and campaign_complete) else
                   'queued' if (sortie_completed and landed) or (fallback_on_h and progressed) else
                   'failed' if safe_failure else 'recovery_required')
            if state=='queued' and latest_launch_refused_before_takeoff(ROOT/'rosbags/app_missions'/row['id']):
                # ISS-52: the next sortie was refused before takeoff (no new
                # run); the drone is on H and disarmed. Release the executor
                # instead of relaunching the same refusal forever.
                state='failed'
                log_lifecycle(ROOT/'rosbags/app_missions'/row['id'],'next_sortie_refused_before_takeoff',
                    run_id=latest.get('run_id'),new_state=state)
            if fallback_on_h and state in {'finished','queued'}:
                log_lifecycle(ROOT/'rosbags/app_missions'/row['id'],'safety_fallback_landed_on_H',
                    run_id=latest.get('run_id'),reason=status.get('navigation_failure_reason') or status.get('stop_reason'),
                    horizontal_error_m=landing_result.get('horizontal_error_m'),campaign_complete=campaign_complete,
                    photographed_this_sortie=len(status.get('coverage_keys_photographed') or []),new_state=state)
            mission_dir=ROOT/'rosbags/app_missions'/row['id']
            if row['state'] != state:
                try:
                    live=json.loads((mission_dir/'live.json').read_text())
                except (OSError,json.JSONDecodeError):
                    live={}
                try:
                    import subprocess
                    proc=subprocess.run(['docker','inspect','-f','{{.Id}} {{.State.Status}} {{.State.ExitCode}} {{.State.StartedAt}} {{.State.FinishedAt}}','uas_sim'],
                        capture_output=True,text=True,timeout=3,check=False)
                    docker_state={'returncode':proc.returncode,'summary':proc.stdout.strip() or proc.stderr.strip()[-300:]}
                except Exception as exc:
                    docker_state={'error':type(exc).__name__}
                log_lifecycle(mission_dir,'process_exited',previous_state=row['state'],new_state=state,
                    pid=row['pid'],process_alive=False,has_final=has_final,run_ids=[r.get('run_id') for r in runs],
                    latest_run_status=status.get('mission'),landing_status=landing.get('status'),
                    campaign_complete=campaign_complete,checkpoint_path=str(checkpoint_path),
                    live_updated_at=live.get('updated_at'),live_armed=live.get('armed'),
                    live_mode=live.get('mode'),live_phase=live.get('phase'),docker=docker_state)
            # ISS-49 (30 Nov 2026): compare-and-set. schedule_queue() reads
            # every row first and reconciles them one by one (each run_snapshot
            # scans all run folders); an operator decision taken meanwhile
            # (recovery acknowledgement → failed) was overwritten by this
            # stale recomputation and re-locked the executor.
            # A-04 (7 Dec 2026): a failed or interrupted mission must say why.
            # The reason was only in executor.log / navigation.log and the
            # application showed « failed » with an empty error.
            failure_reason=(mission_failure_reason(mission_dir,status)
                            if state in {'failed','recovery_required'} else '')
            cursor=conn.execute("UPDATE missions SET state=?,updated=?,snapshot=? WHERE id=? AND state=?",
                         (state,time.time(),json.dumps(snap),row['id'],row['state']))
            if not cursor.rowcount:
                log_lifecycle(mission_dir,'stale_reconcile_discarded',computed_state=state,read_state=row['state'])
            elif failure_reason:
                # Same transaction: the reason is written only when the compare-and-set won.
                conn.execute("UPDATE missions SET error=? WHERE id=?",(failure_reason,row['id']))
            conn.commit();row=conn.execute('SELECT * FROM missions WHERE id=?',(row['id'],)).fetchone()
    return row


def latest_launch_refused_before_takeoff(mission_dir):
    """ISS-52: did the MOST RECENT launcher of this mission stop on an explicit
    pre-takeoff refusal (resource pre-check before a later sortie)?

    Such a launch creates no run directory, so the latest run is still the
    previous, safely landed sortie; re-queuing on that evidence relaunched the
    same refused sortie every 5 s (1 Dec 2026, 16 launches, no takeoff). Only
    the log segment of the latest launch is read (each launch starts with the
    « [SIM] Facteur demandé » line)."""
    try:
        log=(Path(mission_dir)/'executor.log').read_text(errors='replace')
    except OSError:
        return False
    segment=log.rsplit('[SIM] Facteur demandé',1)[-1] if '[SIM] Facteur demandé' in log else ''
    return bool(re.search(r'Ressources insuffisantes avant la sortie \d+; aucun décollage',segment) or
                '[RESOURCE_PREFLIGHT] ressources insuffisantes : aucun démarrage' in segment)


def mission_failure_reason(mission_dir, status=None):
    """Operator-readable cause of a failed sortie, from recorded evidence only.

    Order: refusal of the next sortie before takeoff (executor.log, latest
    launch segment), then the stop/failure reason of the latest run status.
    Returns '' when no evidence names a cause (never a guess)."""
    try:
        log=(Path(mission_dir)/'executor.log').read_text(errors='replace')
    except OSError:
        log=''
    segment=log.rsplit('[SIM] Facteur demandé',1)[-1] if '[SIM] Facteur demandé' in log else log
    for line in reversed(segment.splitlines()):
        if 'Ressources insuffisantes avant la sortie' in line or '[RESOURCE_PREFLIGHT] ressources insuffisantes' in line:
            refusals=re.findall(r'"refusals": \[([^\]]*)\]',line)
            detail=refusals[0].replace('"','') if refusals else line.split(' : ',1)[0]
            return ('Sortie suivante refusée avant décollage (drone posé sur H, désarmé) : '+detail)[:500]
    status=status or {}
    reason=status.get('navigation_failure_reason') or status.get('stop_reason') or ''
    return f'Arrêt de la sortie : {reason}'[:500] if reason else ''


def consume_previous_stop_request(mission_dir, reason):
    """ISS-66: an explicit administrator resume supersedes an EARLIER operator
    stop. Without this, launch_queued read the old stop.request again and
    finished the resumed campaign immediately (1 Dec 2026, 3348e5b1 after the
    user's pause). The file is archived (renamed), never deleted."""
    marker=Path(mission_dir)/'stop.request'
    if not marker.exists():
        return None
    archived=marker.with_name(f'stop.request.consumed_{int(time.time())}')
    marker.rename(archived)
    log_lifecycle(mission_dir,'previous_stop_request_consumed',reason=reason,archived=archived.name)
    return archived


def safe_preflight_refusal(row, snapshot):
    """Release the queue only for explicit pre-simulation checks with no run."""
    if snapshot.get('runs'):
        return False
    mission_dir=ROOT/'rosbags/app_missions'/row['id']
    live=mission_dir/'live.json'
    try:
        if live.exists() and json.loads(live.read_text()).get('armed') is True:
            return False
        log=(mission_dir/'executor.log').read_text(errors='replace')
    except (OSError,json.JSONDecodeError):
        return False
    explicit_preflight_refusals=(
        'nvidia-smi absent : accès NVIDIA WSL requis.',
        'Aucune RTX 4060 détectée.',
        'DISPLAY absent : lance ce script dans Ubuntu WSL avec WSLg actif.',
        # ISS-51 (1 Dec 2026): ISS-28 resource pre-check, before any simulator start.
        '[RESOURCE_PREFLIGHT] ressources insuffisantes : aucun démarrage',
        'Ressources insuffisantes avant la sortie 1; aucun décollage',
        # 5 Dec 2026 (post-format restore): run_full_inspection.sh checks its host
        # commands (docker, tmux, python3, npm) before any simulator start.
        'Commande manquante : ',
    )
    return any(reason in log for reason in explicit_preflight_refusals)



def navigation_profile(environ=None):
    """Navigation profile of app missions (ISS-07/29).

    'stable' (default) navigates on Gazebo ground truth. 'sensors_experimental'
    flies on the PX4 EKF2 estimate with the wider margins of
    make_sensor_profile.SENSOR_OVERRIDES; it is opt-in only, for supervised
    validation, and the plan is computed and checked with those margins.
    """
    value=(environ if environ is not None else os.environ).get('APPDRONE_NAVIGATION_PROFILE','stable').strip().lower()
    if value not in {'stable','sensors_experimental','sensors_vo_experimental'}:
        raise ValueError(f'APPDRONE_NAVIGATION_PROFILE invalide : {value!r} '
                         '(stable, sensors_experimental ou sensors_vo_experimental)')
    return value


def gz_renderer(environ=None):
    """Gazebo sensor renderer for app missions: 'gpu' (default) or 'software'.

    Ground measurements (28 Nov 2026) put the camera memory growth of ~345 MB/min
    in the WSL d3d12 GPU path; llvmpipe produced the same frame count with no
    growth. Opt-in through APPDRONE_GZ_RENDERER until validated in flight.
    """
    value=(environ if environ is not None else os.environ).get('APPDRONE_GZ_RENDERER','gpu').strip().lower()
    if value not in {'gpu','software'}:
        raise ValueError(f'APPDRONE_GZ_RENDERER invalide : {value!r} (gpu ou software)')
    return value

def launch_queued(conn, row):
    mid=row['id']; mission_dir=ROOT/'rosbags/app_missions'/mid
    marker=mission_dir/'stop.request'
    if marker.exists():
        # A mission re-queued after a landed sortie is stopped *after* that
        # sortie; only a mission that never flew is stopped before its first.
        flown=bool(run_snapshot(row).get('runs'))
        reason='operator_stop_after_sortie' if flown else 'operator_stop_before_first_sortie'
        conn.execute("UPDATE missions SET state='finished',updated=?,error=? WHERE id=?",(time.time(),reason,mid));conn.commit()
        return conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
    env=dict(os.environ, MISSION_PROFILE='targeted', APP_MISSION_ID=mid,
        APP_STOP_REQUEST_FILE=str(marker),ENVIRONMENT_CONFIG=row['config_path'],
        UAS_SIM_SPEED='1',SAADA_CHECKPOINT=row['checkpoint_path'],HEADLESS='1',
        UAS_GZ_RENDERER=gz_renderer(),UAS_EXECUTOR_DOCKER_SIDELOAD='1')
    command=['bash',str(ROOT/'scripts/run_full_inspection.sh'),str(GLB)]
    try:
        stream=(mission_dir/'executor.log').open('a')
        proc=subprocess.Popen(command,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        stream.close()
        log_lifecycle(mission_dir,'process_spawned',pid=proc.pid,command=command,
            configured_checkpoint=row['checkpoint_path'],headless=True,speed=1)
        conn.execute("UPDATE missions SET state='running',pid=?,updated=? WHERE id=?",(proc.pid,time.time(),mid));conn.commit()
    except OSError as exc:
        log_lifecycle(mission_dir,'process_spawn_failed',error_type=type(exc).__name__,error=str(exc)[:500])
        latest_runs=sorted(run_snapshot(row).get('runs',[]),key=lambda item:item.get('run_id',''))
        latest_run_id=latest_runs[-1].get('run_id') if latest_runs else None
        authorized_restart=(latest_run_id and outside_h_restart_record_matches(
            outside_h_restart_record_path(mission_dir,latest_run_id),mid,latest_run_id))
        # A process-spawn failure after an explicit outside-H recovery created
        # no new SITL run. Keep the mission in the recovery UI so the admin can
        # retry after fixing the host runtime; retain the original authorization
        # and error instead of stranding the mission in an unhandled state.
        failed_state='recovery_required' if authorized_restart else 'start_failed'
        conn.execute("UPDATE missions SET state=?,updated=?,error=? WHERE id=?",
            (failed_state,time.time(),str(exc)[:500],mid));conn.commit()
    return conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()


def schedule_queue():
    with LOCK:
        conn=db()
        # Closed explicitly (7 Dec 2026): this runs every second; an unclosed
        # connection left 2 file descriptors per tick to the cyclic GC, and the
        # executor reached its 1024-descriptor limit during a flight
        # (sqlite3.OperationalError, API timeouts).
        try:
            rows=conn.execute("SELECT * FROM missions WHERE state IN ('running','stop_requested','recovery_required','interrupted_sitl','finished') ORDER BY created").fetchall()
            for row in rows:
                reconcile(conn,row)
            blocked=conn.execute("SELECT id FROM missions WHERE state IN ('running','stop_requested','recovery_required','interrupted_sitl') LIMIT 1").fetchone()
            if blocked: return
            queued=conn.execute("SELECT * FROM missions WHERE state='queued' ORDER BY created LIMIT 1").fetchone()
            if queued: launch_queued(conn,queued)
        finally:
            conn.close()


class Handler(BaseHTTPRequestHandler):
    server_version='AppDroneExecutor/1.0'
    def log_message(self, fmt, *args):
        print('[APP_EXECUTOR] '+fmt%args,flush=True)
    def read_body(self):
        length=int(self.headers.get('Content-Length','0'))
        if length>65536: raise ValueError('request too large')
        raw=self.rfile.read(length)
        stamp=self.headers.get('X-ADI-Timestamp',''); nonce=self.headers.get('X-ADI-Nonce',''); signature=self.headers.get('X-ADI-Signature','')
        if not stamp.isdigit() or abs(time.time()-int(stamp))>60 or not nonce or len(nonce)>100:
            raise PermissionError('invalid request timestamp or nonce')
        key=self.server.secret
        canonical='\n'.join([stamp,nonce,self.command,self.path,hashlib.sha256(raw).hexdigest()]).encode()
        expected=hmac.new(key,canonical,hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected,signature): raise PermissionError('invalid request signature')
        conn=db()
        try:
            try: conn.execute('INSERT INTO nonces VALUES (?,?)',(nonce,time.time()))
            except sqlite3.IntegrityError: raise PermissionError('replayed request')
            conn.execute('DELETE FROM nonces WHERE created < ?', (time.time()-300,));conn.commit()
        finally:
            conn.close()
        return json.loads(raw or b'{}')
    def send(self, status, payload):
        data=json.dumps(payload,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        try:
            self.read_body()
            match=re.fullmatch(r'/plan/([0-9a-f-]{36})',self.path)
            if match:
                mid=str(uuid.UUID(match.group(1)))
                with db() as conn:
                    row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                    if not row: return self.send(404,{'error':'plan_not_found'})
                    result=plan_snapshot(row)
                    if row['state']=='planned':
                        active=conn.execute("SELECT id FROM missions WHERE state IN ('queued','running','stop_requested','recovery_required','interrupted_sitl') ORDER BY created LIMIT 1").fetchone()
                        result['plan']['executor_busy']=bool(active)
                        result['plan']['busy_mission_id']=active['id'] if active else None
                return self.send(200,result)
            if self.path!='/health': return self.send(404,{'error':'not found'})
            schedule_queue()
            conn=db(); row=conn.execute("SELECT * FROM missions WHERE state IN ('queued','running','stop_requested','recovery_required','interrupted_sitl') ORDER BY created DESC LIMIT 1").fetchone()
            return self.send(200,{'online':True,'active':run_snapshot(row) if row else None})
        except PermissionError as exc: return self.send(403,{'error':str(exc)})
        except Exception as exc: return self.send(503,{'online':False,'error':type(exc).__name__})
    def do_POST(self):
        try: body=self.read_body()
        except PermissionError as exc: return self.send(403,{'error':str(exc)})
        except Exception as exc: return self.send(400,{'error':str(exc)})
        try:
            if self.path=='/plan':
                mid=str(uuid.UUID(body['mission_id']));scope=body['scope'];targets=body['target_references']
                if scope not in {'residence','buildings','apartments'} or not isinstance(targets,list) or not all(isinstance(x,str) for x in targets):
                    return self.send(422,{'error':'invalid_plan_request'})
                mission_dir=ROOT/'rosbags/app_missions'/mid
                mission_dir.mkdir(parents=True,exist_ok=True)
                with db() as conn:
                    row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                    if row:
                        if row['scope']!=scope or json.loads(row['targets'])!=targets: return self.send(409,{'error':'plan_request_conflict'})
                        return self.send(202,plan_snapshot(row))
                    now=time.time();idem=body.get('idempotency_key') or mid
                    conn.execute('INSERT INTO missions(id,idempotency_key,scope,targets,state,config_path,checkpoint_path,created,updated) VALUES(?,?,?,?,?,?,?,?,?)',
                        (mid,idem,scope,json.dumps(targets),'planning',str(mission_dir/'navigation_config.json'),str(mission_dir/'checkpoint.json'),now,now));conn.commit()
                schedule_plans()
                with db() as conn: row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                return self.send(202,plan_snapshot(row))
            if self.path=='/start':
                mid=str(uuid.UUID(body['mission_id']));idem=body['idempotency_key']
                conn=db();conn.execute('BEGIN IMMEDIATE')
                existing=conn.execute('SELECT * FROM missions WHERE id=? OR idempotency_key=?',(mid,idem)).fetchone()
                if existing:
                    if existing['id']!=mid: conn.rollback();return self.send(409,{'error':'idempotency_key_conflict'})
                    if existing['state']=='planning': conn.rollback();return self.send(409,{'error':'plan_still_running'})
                    if existing['state']=='plan_failed': conn.rollback();return self.send(409,{'error':existing['error'] or 'plan_failed'})
                    if existing['state']=='planned':
                        conn.execute("UPDATE missions SET state='queued',updated=? WHERE id=?",(time.time(),mid));conn.commit()
                        schedule_queue()
                        existing=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        return self.send(202,run_snapshot(existing))
                    conn.commit()
                    return self.send(200,run_snapshot(existing))
                mission_dir=ROOT/'rosbags/app_missions'/mid
                config_path=mission_dir/'navigation_config.json'
                plan_path=mission_dir/'plan.json'
                if not config_path.is_file() or not plan_path.is_file():
                    conn.rollback()
                    return self.send(409,{'error':'plan_missing_or_expired'})
                checkpoint=mission_dir/'checkpoint.json'
                now=time.time()
                conn.execute('INSERT INTO missions(id,idempotency_key,scope,targets,state,config_path,checkpoint_path,created,updated) VALUES(?,?,?,?,?,?,?,?,?)',
                    (mid,idem,body.get('scope',''),json.dumps(body.get('target_references',[])),'queued',str(config_path),str(checkpoint),now,now));conn.commit()
                schedule_queue()
                row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                return self.send(202,run_snapshot(row))
            if self.path=='/stop':
                mid=str(uuid.UUID(body['mission_id']));conn=db()
                try:
                    row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                    if not row: return self.send(404,{'error':'mission_not_found'})
                    previous_state=row['state']
                    if previous_state not in STOPPABLE:
                        print(f'[APP_EXECUTOR] stop rejected mission={mid} state={previous_state} reason=mission_not_stopable',flush=True)
                        return self.send(409,{'error':'mission_not_stopable','state':previous_state,
                            'message':'La mission ne peut plus engager un retour au H; consultez son résultat d’atterrissage.'})
                    mission_dir=ROOT/'rosbags/app_missions'/mid;mission_dir.mkdir(parents=True,exist_ok=True)
                    existing_marker=mission_dir/'stop.request'
                    live_path=mission_dir/'live.json'
                    if previous_state=='running' and not existing_marker.exists() and live_path.is_file():
                        try: live=json.loads(live_path.read_text())
                        except (OSError,json.JSONDecodeError): live={}
                        # ISS-44: between two sorties live.json still holds the
                        # PREVIOUS sortie (disarmed, landed). It proves a
                        # terminal flight only if written after the current run started.
                        if live_proves_terminal_flight(live,run_snapshot(row).get('runs',[])):
                            print(f'[APP_EXECUTOR] stop rejected mission={mid} state={previous_state} reason=flight_already_terminal',flush=True)
                            return self.send(409,{'error':'flight_already_terminal','state':previous_state,
                                'message':'Le contrôleur a déjà terminé le vol; consultez le résultat de l’atterrissage.'})
                    marker,created=persist_stop_request(mission_dir,mid)
                    if previous_state=='queued':
                        conn.execute("UPDATE missions SET state='finished',updated=?,error='operator_stop_before_first_sortie' WHERE id=?",
                                     (time.time(),mid))
                    else:
                        conn.execute("UPDATE missions SET state='stop_requested',updated=? WHERE id=?",(time.time(),mid))
                    conn.commit()
                    print(f'[APP_EXECUTOR] stop_request mission={mid} persisted=true created={str(created).lower()} '
                          f'previous_state={previous_state} requested_at={marker["requested_at"]:.6f}',flush=True)
                    snapshot=run_snapshot(conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone())
                    snapshot['stop_request']={'persisted':True,'created':created,'requested_at':marker['requested_at']}
                    if previous_state=='queued': snapshot['stop_reason']='operator_stop_before_first_sortie'
                    return self.send(200,snapshot)
                finally:
                    conn.close()
            if self.path=='/recovery/ack':
                mid=str(uuid.UUID(body['mission_id']))
                with db() as conn:
                    row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                    if not row: return self.send(404,{'error':'mission_not_found'})
                    if row['state']!='recovery_required':
                        return self.send(409,{'error':'mission_not_recovery_required','state':row['state']})
                    if process_alive(row):
                        return self.send(409,{'error':'mission_process_still_active'})
                    mission_dir=ROOT/'rosbags/app_missions'/mid
                    try:
                        live=json.loads((mission_dir/'live.json').read_text())
                        snapshot=run_snapshot(row)
                        runs=sorted(snapshot.get('runs',[]),key=lambda item:item.get('run_id',''))
                        latest=runs[-1] if runs else {}
                        status=latest.get('run_status') or {}
                        landing=(status.get('landing_result') or
                                 (latest.get('mission_summary') or {}).get('landing_result') or
                                 status.get('return_result') or {})
                    except (OSError,json.JSONDecodeError):
                        return self.send(409,{'error':'terminal_flight_evidence_missing'})
                    if live.get('armed') is not False:
                        return self.send(409,{'error':'vehicle_not_confirmed_disarmed'})
                    if landing.get('status') not in {'outside_H','landed_on_H'}:
                        return self.send(409,{'error':'terminal_landing_not_confirmed'})
                    reason='recovery_acknowledged_after_disarmed_terminal_landing'
                    conn.execute("UPDATE missions SET state='failed',updated=?,error=? WHERE id=?",
                                 (time.time(),reason,mid));conn.commit()
                    print(f'[APP_EXECUTOR] recovery_ack mission={mid} persisted=true armed=false landing={landing.get("status")} process_alive=false',flush=True)
                    row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                    return self.send(200,run_snapshot(row))
            if self.path=='/recovery/kept-session/check':
                # ISS-48: what is the kept simulation session doing now?
                mid=str(uuid.UUID(body['mission_id']))
                with db() as conn:
                    row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                    if not row: return self.send(404,{'error':'mission_not_found'})
                    if row['state']!='recovery_required':
                        return self.send(409,{'error':'mission_not_recovery_required','state':row['state']})
                    return self.send(200,kept_session_probe(row))
            if self.path=='/recovery/kept-session/stop':
                mid=str(uuid.UUID(body['mission_id']))
                if body.get('confirmation')!='I_STOP_KEPT_SESSION' or not body.get('admin_user_id'):
                    return self.send(422,{'error':'explicit_kept_session_stop_confirmation_required'})
                with LOCK, campaign_exclusion(mid) as campaign_locked:
                    if not campaign_locked:
                        return self.send(409,{'error':'campaign_lock_is_held'})
                    with db() as conn:
                        row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        if not row: return self.send(404,{'error':'mission_not_found'})
                        if row['state']!='recovery_required':
                            return self.send(409,{'error':'mission_not_recovery_required','state':row['state']})
                        # Re-probe under the lock: never act on an old answer.
                        decision=kept_session_probe(row)
                        mission_dir=ROOT/'rosbags/app_missions'/mid
                        record=dict(decision,mission_id=mid,admin_user_id=str(body['admin_user_id']),
                                    requested_at=time.time())
                        if not decision['allowed']:
                            log_lifecycle(mission_dir,'kept_session_stop_refused',run_id=decision.get('run_id'),
                                admin_user_id=str(body['admin_user_id']),
                                failed=[c['name'] for c in decision['checks'] if not c['passed']])
                            return self.send(409,{'error':'kept_session_stop_refused','decision':decision})
                        env=dict(os.environ,UAS_SIM_CONTAINER='uas_sim',UAS_OBSTACLE_TMUX_SESSION='uas_obstacle')
                        stop=subprocess.run(['bash',str(ROOT/'scripts/simulation/stop_simulation.sh')],cwd=ROOT,env=env,
                                            capture_output=True,text=True,timeout=180,check=False)
                        record.update(stop_exit_code=stop.returncode,stop_output=(stop.stdout+stop.stderr)[-2000:])
                        path=mission_dir/f'kept_session_stop_{int(time.time())}.json'
                        path.write_text(json.dumps(record,indent=2,default=str))
                        log_lifecycle(mission_dir,'kept_session_stopped',run_id=decision.get('run_id'),
                            admin_user_id=str(body['admin_user_id']),reason=decision['reason'],
                            stop_exit_code=stop.returncode,landing_confirmed=False,disarm_confirmed=None)
                        print(f'[APP_EXECUTOR] kept_session_stop mission={mid} reason={decision["reason"]} exit={stop.returncode}',flush=True)
                        # The mission stays recovery_required: landing is NOT confirmed.
                        return self.send(200 if stop.returncode==0 else 500,
                            dict(run_snapshot(row),kept_session=dict(decision,stop_exit_code=stop.returncode,record=str(path))))
            if self.path=='/recovery/sitl-loss/check':
                mid=str(uuid.UUID(body['mission_id']))
                with db() as conn:
                    row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                    if not row: return self.send(404,{'error':'mission_not_found'})
                    if row['state'] not in {'recovery_required','interrupted_sitl'}:
                        return self.send(409,{'error':'mission_not_sitl_recovery_required','state':row['state']})
                    return self.send(200,sitl_loss_checks(conn,row))
            if self.path=='/recovery/sitl-loss/confirm':
                mid=str(uuid.UUID(body['mission_id']))
                if body.get('confirmation')!='I_CONFIRM_SITL_SESSION_LOSS' or not body.get('admin_user_id'):
                    return self.send(422,{'error':'explicit_sitl_loss_confirmation_required'})
                with LOCK, campaign_exclusion(mid) as campaign_locked:
                    if not campaign_locked:
                        return self.send(409,{'error':'campaign_lock_is_held'})
                    conn=db()
                    try:
                        conn.execute('BEGIN IMMEDIATE')
                        row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        if not row: conn.rollback();return self.send(404,{'error':'mission_not_found'})
                        if row['state']=='interrupted_sitl':
                            conn.commit()
                            return self.send(200,dict(run_snapshot(row),sitl_recovery=sitl_loss_checks(conn,row,campaign_lock_held=True)))
                        if row['state']!='recovery_required':
                            conn.rollback();return self.send(409,{'error':'mission_not_recovery_required','state':row['state']})
                        checked=sitl_loss_checks(conn,row,campaign_lock_held=True)
                        if not checked['recoverable']:
                            conn.rollback();return self.send(409,{'error':'sitl_loss_recovery_checks_failed','checks':checked})
                        decision_path=ROOT/'rosbags/app_missions'/mid/'recovery_decision.json'
                        if decision_path.exists():
                            try: decision=json.loads(decision_path.read_text())
                            except (OSError,json.JSONDecodeError):
                                conn.rollback();return self.send(409,{'error':'recovery_decision_unreadable'})
                        else:
                            try:
                                decision=record_sitl_loss_interruption(row,checked,str(body['admin_user_id']))
                            except FileExistsError:
                                conn.rollback();return self.send(409,{'error':'recovery_decision_already_exists'})
                            except RuntimeError as exc:
                                conn.rollback();return self.send(409,{'error':str(exc)})
                        if decision.get('mission_id')!=mid or decision.get('run_id')!=checked.get('run_id'):
                            conn.rollback();return self.send(409,{'error':'recovery_decision_mismatch'})
                        reason='interrupted_session_lost: SITL Gazebo/PX4 perdu; atterrissage non confirmé'
                        conn.execute("UPDATE missions SET state='interrupted_sitl',updated=?,error=? WHERE id=?",
                                     (time.time(),reason,mid));conn.commit()
                        log_lifecycle(ROOT/'rosbags/app_missions'/mid,'sitl_interruption_recorded',run_id=decision['run_id'],
                            admin_user_id=str(body['admin_user_id']),landing_confirmed=False,disarm_confirmed=False)
                        row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        return self.send(200,dict(run_snapshot(row),sitl_recovery=sitl_loss_checks(conn,row,campaign_lock_held=True)))
                    finally:
                        conn.close()
            if self.path=='/recovery/sitl-loss/close':
                # ISS-38: after a recorded SITL loss the operator may close the
                # mission WITHOUT a new flight. Same fail-closed checks as a
                # resume; landing stays unconfirmed; evidence is kept.
                mid=str(uuid.UUID(body['mission_id']))
                if body.get('confirmation')!='I_CLOSE_WITHOUT_NEW_FLIGHT' or not body.get('admin_user_id'):
                    return self.send(422,{'error':'explicit_close_confirmation_required'})
                with LOCK, campaign_exclusion(mid) as campaign_locked:
                    if not campaign_locked:
                        return self.send(409,{'error':'campaign_lock_is_held'})
                    conn=db()
                    try:
                        conn.execute('BEGIN IMMEDIATE')
                        row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        if not row: conn.rollback();return self.send(404,{'error':'mission_not_found'})
                        if row['state'] not in {'interrupted_sitl','recovery_required'}:
                            conn.rollback();return self.send(409,{'error':'mission_not_closable','state':row['state']})
                        checked=sitl_loss_checks(conn,row,campaign_lock_held=True)
                        if row['state']=='interrupted_sitl':
                            if not checked['recoverable']:
                                conn.rollback();return self.send(409,{'error':'sitl_close_checks_failed','checks':checked})
                            recovery=json.loads((ROOT/'rosbags/app_missions'/mid/'recovery_decision.json').read_text())
                            if recovery.get('run_id')!=checked.get('run_id') or recovery.get('landing_confirmed') is not False:
                                conn.rollback();return self.send(409,{'error':'sitl_recovery_record_invalid'})
                        elif not never_flown_close_allowed(row,checked):
                            conn.rollback();return self.send(409,{'error':'close_requires_never_flown_start_and_clean_host','checks':checked})
                        reason='closed_after_sitl_loss_without_resume: atterrissage non confirmé; aucun nouveau vol'
                        conn.execute("UPDATE missions SET state='failed',updated=?,error=? WHERE id=?",(time.time(),reason,mid));conn.commit()
                        log_lifecycle(ROOT/'rosbags/app_missions'/mid,'sitl_mission_closed_without_resume',
                            run_id=checked['run_id'],admin_user_id=str(body['admin_user_id']),
                            landing_confirmed=False,disarm_confirmed=False,checkpoint_summary=checked['checkpoint_summary'])
                        row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        return self.send(200,run_snapshot(row))
                    finally:
                        conn.close()
            if self.path=='/recovery/sitl-loss/resume':
                mid=str(uuid.UUID(body['mission_id']))
                if body.get('confirmation')!='I_RESUME_SITL_MISSION' or not body.get('admin_user_id'):
                    return self.send(422,{'error':'explicit_resume_confirmation_required'})
                with LOCK, campaign_exclusion(mid) as campaign_locked:
                    if not campaign_locked:
                        return self.send(409,{'error':'campaign_lock_is_held'})
                    conn=db()
                    try:
                        conn.execute('BEGIN IMMEDIATE')
                        row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        if not row: conn.rollback();return self.send(404,{'error':'mission_not_found'})
                        if row['state']!='interrupted_sitl':
                            conn.rollback();return self.send(409,{'error':'mission_not_ready_to_resume','state':row['state']})
                        checked=sitl_loss_checks(conn,row,campaign_lock_held=True)
                        if not checked['recoverable']:
                            conn.rollback();return self.send(409,{'error':'sitl_resume_checks_failed','checks':checked})
                        recovery=json.loads((ROOT/'rosbags/app_missions'/mid/'recovery_decision.json').read_text())
                        if recovery.get('run_id')!=checked.get('run_id') or recovery.get('landing_confirmed') is not False:
                            conn.rollback();return self.send(409,{'error':'sitl_recovery_record_invalid'})
                        conn.execute("UPDATE missions SET state='queued',updated=?,error='' WHERE id=?",(time.time(),mid));conn.commit()
                        log_lifecycle(ROOT/'rosbags/app_missions'/mid,'sitl_mission_resume_authorized',
                            run_id=checked['run_id'],admin_user_id=str(body['admin_user_id']),
                            checkpoint_path=row['checkpoint_path'],checkpoint_summary=checked['checkpoint_summary'],
                            launch_requires_preflight=True)
                        row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        response=run_snapshot(row)
                    finally:
                        conn.close()
                schedule_queue()
                conn=db()
                try: row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                finally: conn.close()
                response=run_snapshot(row)
                return self.send(202,dict(response,resume={'explicit_admin_action':True,
                    'checkpoint_summary':checked['checkpoint_summary']}))
            if self.path=='/recovery/startup-retry':
                mid=str(uuid.UUID(body['mission_id']))
                if body.get('confirmation')!='I_RETRY_SAFE_STARTUP_FAILURE' or not body.get('admin_user_id'):
                    return self.send(422,{'error':'explicit_startup_retry_confirmation_required'})
                with LOCK, campaign_exclusion(mid) as campaign_locked:
                    if not campaign_locked: return self.send(409,{'error':'campaign_lock_is_held'})
                    conn=db()
                    try:
                        conn.execute('BEGIN IMMEDIATE')
                        row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        if not row: conn.rollback();return self.send(404,{'error':'mission_not_found'})
                        checked=startup_retry_checks(conn,row,campaign_lock_held=True)
                        if not checked['retryable']:
                            conn.rollback();return self.send(409,{'error':'startup_retry_checks_failed','checks':checked})
                        conn.execute("UPDATE missions SET state='queued',updated=?,error='' WHERE id=?",(time.time(),mid));conn.commit()
                        consume_previous_stop_request(ROOT/'rosbags/app_missions'/mid,'explicit_startup_retry')
                        log_lifecycle(ROOT/'rosbags/app_missions'/mid,'safe_startup_retry_authorized',
                            failed_run_id=checked['run_id'],admin_user_id=str(body['admin_user_id']),
                            checkpoint_path=row['checkpoint_path'],launch_requires_preflight=True)
                    finally: conn.close()
                schedule_queue()
                with db() as conn: row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                return self.send(202,dict(run_snapshot(row),retry={'explicit_admin_action':True,'failed_run_id':checked['run_id']}))
            if self.path=='/recovery/safe-sortie-resume':
                mid=str(uuid.UUID(body['mission_id']))
                if body.get('confirmation')!='I_RESUME_AFTER_CONFIRMED_H_LANDING' or not body.get('admin_user_id'):
                    return self.send(422,{'error':'explicit_safe_landing_resume_confirmation_required'})
                with LOCK, campaign_exclusion(mid) as campaign_locked:
                    if not campaign_locked: return self.send(409,{'error':'campaign_lock_is_held'})
                    conn=db()
                    try:
                        conn.execute('BEGIN IMMEDIATE')
                        row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        if not row: conn.rollback();return self.send(404,{'error':'mission_not_found'})
                        checked=startup_retry_checks(conn,row,campaign_lock_held=True)
                        if not checked['retryable'] or checked.get('retry_kind') not in {'safe_returned_sortie','safe_return_no_progress'}:
                            conn.rollback();return self.send(409,{'error':'safe_sortie_resume_checks_failed','checks':checked})
                        try:
                            consumed_stop=archive_stop_request_for_resume(ROOT/'rosbags/app_missions'/mid,mid)
                        except RuntimeError as exc:
                            conn.rollback();return self.send(409,{'error':'stop_request_resume_reconciliation_failed','message':str(exc)})
                        try:
                            conn.execute("UPDATE missions SET state='queued',updated=?,error='' WHERE id=?",(time.time(),mid));conn.commit()
                        except Exception:
                            conn.rollback()
                            if consumed_stop:
                                archived=Path(consumed_stop['archived_path'])
                                marker=ROOT/'rosbags/app_missions'/mid/'stop.request'
                                if archived.exists() and not marker.exists(): os.replace(archived,marker)
                            raise
                        log_lifecycle(ROOT/'rosbags/app_missions'/mid,'safe_returned_sortie_resume_authorized',
                            failed_run_id=checked['run_id'],admin_user_id=str(body['admin_user_id']),
                            checkpoint_path=row['checkpoint_path'],retry_kind=checked['retry_kind'],
                            archived_stop_request=consumed_stop,launch_requires_preflight=True)
                    finally: conn.close()
                schedule_queue()
                with db() as conn: row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                return self.send(202,dict(run_snapshot(row),retry={'explicit_admin_action':True,'failed_run_id':checked['run_id'],'kind':checked['retry_kind']}))
            if self.path=='/recovery/outside-h/check':
                mid=str(uuid.UUID(body['mission_id']))
                with db() as conn:
                    row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                    if not row: return self.send(404,{'error':'mission_not_found'})
                    with campaign_exclusion(mid) as campaign_locked:
                        return self.send(200,outside_h_restart_checks(conn,row,campaign_lock_held=campaign_locked))
            if self.path=='/recovery/outside-h/restart':
                mid=str(uuid.UUID(body['mission_id']))
                if body.get('confirmation')!='I_CONFIRM_FRESH_SITL_AFTER_OUTSIDE_H' or not body.get('admin_user_id'):
                    return self.send(422,{'error':'explicit_outside_h_sitl_restart_confirmation_required'})
                with LOCK, campaign_exclusion(mid) as campaign_locked:
                    if not campaign_locked: return self.send(409,{'error':'campaign_lock_is_held'})
                    conn=db()
                    try:
                        conn.execute('BEGIN IMMEDIATE')
                        row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                        if not row: conn.rollback();return self.send(404,{'error':'mission_not_found'})
                        checked=outside_h_restart_checks(conn,row,campaign_lock_held=True)
                        if not checked['recoverable']:
                            conn.rollback();return self.send(409,{'error':'outside_h_restart_checks_failed','checks':checked})
                        mission_dir=ROOT/'rosbags/app_missions'/mid
                        record_path=outside_h_restart_record_path(mission_dir,checked['run_id'])
                        try:
                            consumed_stop=archive_stop_request_for_resume(mission_dir,mid)
                        except RuntimeError as exc:
                            conn.rollback()
                            return self.send(409,{'error':'stop_request_resume_reconciliation_failed','message':str(exc)})
                        record={'mission_id':mid,'previous_run_id':checked['run_id'],
                            'admin_user_id':str(body['admin_user_id']),'confirmed_at':time.time(),
                            'landing_result':'outside_H','landing_confirmed':True,
                            'disarm_confirmed':True,'checkpoint_summary':checked['checkpoint_summary'],
                            'new_simulation_must_initialize_at_H':True,'normal_preflight_required':True}
                        retrying_authorized_restart=record_path.exists()
                        if retrying_authorized_restart:
                            if not outside_h_restart_record_matches(record_path,mid,checked['run_id']):
                                if consumed_stop:
                                    archived=Path(consumed_stop['archived_path'])
                                    marker=mission_dir/'stop.request'
                                    if archived.exists() and not marker.exists(): os.replace(archived,marker)
                                conn.rollback();return self.send(409,{'error':'outside_h_restart_record_mismatch'})
                        else:
                            try:
                                with record_path.open('x') as stream:
                                    json.dump(record,stream,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
                            except FileExistsError:
                                if consumed_stop:
                                    archived=Path(consumed_stop['archived_path'])
                                    marker=mission_dir/'stop.request'
                                    if archived.exists() and not marker.exists(): os.replace(archived,marker)
                                conn.rollback();return self.send(409,{'error':'outside_h_restart_already_recorded'})
                        try:
                            conn.execute("UPDATE missions SET state='queued',updated=?,error='' WHERE id=?",(time.time(),mid));conn.commit()
                        except Exception:
                            conn.rollback()
                            record_path.unlink(missing_ok=True)
                            if consumed_stop:
                                archived=Path(consumed_stop['archived_path'])
                                marker=mission_dir/'stop.request'
                                if archived.exists() and not marker.exists(): os.replace(archived,marker)
                            raise
                        consume_previous_stop_request(mission_dir,'explicit_outside_h_restart')
                        log_lifecycle(mission_dir,'fresh_sitl_restart_retry_authorized' if retrying_authorized_restart else 'fresh_sitl_restart_after_outside_H_authorized',
                            previous_run_id=checked['run_id'],admin_user_id=str(body['admin_user_id']),
                            # The historical last_sortie snapshot can retain
                            # landing_result=null. Use the terminal measurement
                            # already validated by outside_h_restart_checks.
                            landing_status='outside_H',horizontal_error_m=checked.get('last_landing_error_m'),
                            checkpoint_path=row['checkpoint_path'],checkpoint_summary=checked['checkpoint_summary'],
                            explicit_admin_action=True,normal_preflight_required=True,
                            archived_stop_request=consumed_stop)
                    finally: conn.close()
                schedule_queue()
                with db() as conn: row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                return self.send(202,dict(run_snapshot(row),resume={'explicit_admin_action':True,
                    'previous_run_id':checked['run_id'],'checkpoint_summary':checked['checkpoint_summary'],
                    'fresh_sitl_at_H':True,'normal_preflight_required':True}))
            if self.path=='/status':
                mid=str(uuid.UUID(body['mission_id']));conn=db();row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                if not row: return self.send(404,{'error':'mission_not_found'})
                schedule_queue();row=conn.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
                result=run_snapshot(row)
                if row['state']=='planned':
                    active=conn.execute("SELECT id FROM missions WHERE state IN ('queued','running','stop_requested','recovery_required','interrupted_sitl') ORDER BY created LIMIT 1").fetchone()
                    result.setdefault('plan',{})['executor_busy']=bool(active)
                    result['plan']['busy_mission_id']=active['id'] if active else None
                return self.send(200,result)
            return self.send(404,{'error':'not found'})
        except ValueError as exc: return self.send(422,{'error':str(exc)})
        except Exception as exc:
            print(f'[APP_EXECUTOR] request failed: {type(exc).__name__}: {exc}',flush=True)
            return self.send(500,{'error':type(exc).__name__})


EXECUTOR_LEASE_S=30.0


def _pid_alive(pid):
    try:
        os.kill(int(pid),0)
        return True
    except (OSError,ValueError,TypeError):
        return False


def acquire_single_instance(app_dir, *, now=None, hostname=None, pid=None):
    """Guarantee one executor per mission folder.

    Two executors on the same SQLite state and campaign folders were observed
    on 27 Nov (host service + container profile). Layer 1: an exclusive
    flock on ``executor.lock`` (same kernel). Layer 2: a heartbeat lease in
    ``executor.instance.json``, visible to an executor running elsewhere on
    the shared folder. A lease is ignored only when it is released, expired
    (older than EXECUTOR_LEASE_S) or held by a dead PID on this same host.
    Returns (lock_handle, lease_path, instance_id); raises SystemExit otherwise.
    """
    app_dir=Path(app_dir);app_dir.mkdir(parents=True,exist_ok=True)
    now=time.time() if now is None else now
    hostname=hostname or os.uname().nodename
    pid=os.getpid() if pid is None else pid
    lock=open(app_dir/'executor.lock','a+')
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        raise SystemExit('[APP_EXECUTOR] refused: another executor holds executor.lock')
    lease_path=app_dir/'executor.instance.json'
    try:
        lease=json.loads(lease_path.read_text())
    except (OSError,json.JSONDecodeError):
        lease={}
    fresh=now-float(lease.get('heartbeat',0) or 0)<EXECUTOR_LEASE_S
    stale_same_host=lease.get('hostname')==hostname and not _pid_alive(lease.get('pid'))
    if lease and not lease.get('released') and fresh and not stale_same_host:
        fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
        raise SystemExit(f"[APP_EXECUTOR] refused: executor {lease.get('instance')} on {lease.get('hostname')} "
                         f"pid {lease.get('pid')} renewed its lease {now-float(lease['heartbeat']):.1f}s ago")
    instance=uuid.uuid4().hex
    _write_lease(lease_path,dict(instance=instance,hostname=hostname,pid=pid,started=now,heartbeat=now,released=False))
    return lock,lease_path,instance


def _write_lease(path,lease):
    temporary=Path(str(path)+'.tmp')
    temporary.write_text(json.dumps(lease)+'\n')
    os.replace(temporary,path)


def release_single_instance(lease_path,instance):
    try:
        lease=json.loads(Path(lease_path).read_text())
        if lease.get('instance')==instance:
            lease['released']=True;lease['heartbeat']=time.time()
            _write_lease(lease_path,lease)
    except (OSError,json.JSONDecodeError):
        pass


def main():
    global ROOT,GLB,METADATA,DB_PATH,TEST_POINT_LIMIT
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT)
    # Loopback only: Docker Desktop reaches WSL loopback services through
    # host.docker.internal (verified 29 Nov), so nothing needs eth0/LAN.
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--secret-file',type=Path,required=True)
    parser.add_argument('--test-point-limit',type=int,default=0,help='Validation-only point cap; production default is unlimited')
    args=parser.parse_args()
    if args.test_point_limit < 0: raise SystemExit('--test-point-limit must be nonnegative')
    TEST_POINT_LIMIT=args.test_point_limit
    ROOT=args.root.resolve();GLB=ROOT/'gazebo_simulation/worlds/environments/residence_saada.glb'
    METADATA=ROOT/'gazebo_simulation/worlds/environments/residence_saada.metadata.json';DB_PATH=ROOT/'rosbags/app_missions/executor.sqlite3'
    secret=args.secret_file.read_bytes().strip()
    if len(secret)<32: raise SystemExit('executor secret must contain at least 32 bytes')
    for required in (GLB,METADATA):
        if not required.is_file(): raise SystemExit(f'required Saada file missing: {required}')
    lock,lease_path,instance=acquire_single_instance(DB_PATH.parent)
    def heartbeat():
        while True:
            time.sleep(5)
            try:
                lease=json.loads(lease_path.read_text())
                if lease.get('instance')!=instance:
                    print('[APP_EXECUTOR] lease taken by another executor; stopping',flush=True)
                    os._exit(3)
                lease['heartbeat']=time.time();_write_lease(lease_path,lease)
            except (OSError,json.JSONDecodeError) as exc:
                print(f'[APP_EXECUTOR] lease heartbeat failed: {type(exc).__name__}',flush=True)
    threading.Thread(target=heartbeat,name='executor-lease',daemon=True).start()
    import atexit,signal
    atexit.register(release_single_instance,lease_path,instance)
    signal.signal(signal.SIGTERM,lambda *_: (release_single_instance(lease_path,instance),os._exit(0)))
    db().close()
    with db() as conn:
        reconcile_unstarted_outside_h_restarts(conn)
    server=ThreadingHTTPServer((args.host,args.port),Handler);server.secret=secret
    def worker():
        while True:
            try: schedule_plans(); schedule_queue()
            except Exception as exc: print(f'[APP_EXECUTOR] scheduler failed: {type(exc).__name__}',flush=True)
            time.sleep(2)
    threading.Thread(target=worker,name='mission-queue',daemon=True).start()
    print(f'[APP_EXECUTOR] ready root={ROOT} listen={args.host}:{args.port}',flush=True)
    server.serve_forever()


if __name__=='__main__': main()
