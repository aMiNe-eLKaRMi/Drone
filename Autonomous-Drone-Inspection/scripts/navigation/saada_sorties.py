#!/usr/bin/env python3
"""Bounded Saada sorties using the unchanged flight entry point and a checkpoint."""
import argparse
from copy import deepcopy
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from safety.config import ROOT,load_config


def coverage_key(view):
    return json.dumps([view['building_id'],view['facade_id'],view.get('floor_ref'),
                       round(view['sample'],8)],separators=(',',':'))


def campaign_paths(root, identity, checkpoint_override=None):
    root=Path(root).resolve()
    if checkpoint_override:
        checkpoint=Path(checkpoint_override).expanduser().resolve()
        try:
            checkpoint.relative_to(root)
        except ValueError:
            raise ValueError('SAADA_CHECKPOINT must be inside the repository')
        return checkpoint.parent,checkpoint
    folder=root/'rosbags'/('saada_campaign_'+identity[:16])
    return folder,folder/'coverage_checkpoint.json'


MAX_UNARMED_STARTUP_RETRIES=2


def unarmed_startup_retry_reason(result):
    """Why a sortie that never armed may be retried in a fresh session, or None.

    Only transient bring-up failures qualify (PX4 first start, arming denied,
    navigation not launched). The vehicle must be proven on H and disarmed by
    the EXIT trap, with no photograph. A rejected coverage preflight is
    deterministic and is not retried.
    """
    landing=result.get('landing_result') or {}
    failure=str(result.get('navigation_failure_reason') or result.get('stop_reason') or '')
    if (result.get('flight_attempted') is not False or result.get('coverage_keys_photographed') or
            landing.get('status')!='landed_on_H' or
            not isinstance(landing.get('horizontal_error_m'),(int,float)) or landing['horizontal_error_m']>.5 or
            result.get('landing_result_source')!='verified_exit_trap_contact' or
            result.get('disarm_confirmed') is not True or
            failure.startswith('coverage_preflight_failed')):
        return None
    if failure.startswith(('px4_first_start_failed','navigation_launch_not_started','startup_OFFBOARD_not_confirmed')):
        return failure[:200]
    return None


PRELIMINARY_DETOUR=1.3
PRELIMINARY_CAPTURE_S=9.


def choose(plan,checkpoint,limit=None,config=None):
    if limit is not None and limit<1:
        raise ValueError('SORTIE_MAX_POINTS must be positive')
    # Failed attempts remain pending coverage. Only verified photographs
    # suppress a waypoint; inaccessible views are kept outside waypoints.
    done=set(checkpoint.get('completed',[]))
    total=[];remaining=[]
    for w in plan['waypoints']:
        w['coverage_key']=coverage_key(w)
        total.append(w['coverage_key'])
        if w['coverage_key'] not in done:
            remaining.append(w)
    if config is not None and limit is None:
        # Preliminary bound; preflight subsequently measures collision-checked
        # routes and trims again against the same flight-time budget.
        budget=float(config['navigation'].get('sortie_flight_budget_s',600.))
        speed=float(config['navigation'].get('inspection_speed_mps',1.))
        if not math.isfinite(budget) or budget<=45 or not math.isfinite(speed) or speed<=0:
            raise ValueError('Sortie budget must exceed 45 seconds and speed must be positive/finite')
        home=tuple(config['mission']['takeoff']);last=home;elapsed=45.;selected=[]
        for view in remaining:
            goal=tuple(view[k] for k in ('x','y','z'))
            # Same per-photo allowance as the preflight estimate (9 s) and a
            # 1.3 detour factor; the former 15 s and 2x bounds stopped every
            # Saada sortie near 55 points with 50-65 % battery left. The
            # preflight still trims on collision-checked routes, and the live
            # battery/reserve gate ends the flight.
            candidate=elapsed+PRELIMINARY_DETOUR*math.dist(last,goal)/speed+PRELIMINARY_CAPTURE_S
            if candidate+PRELIMINARY_DETOUR*math.dist(goal,home)/speed>budget:
                break
            selected.append(view);elapsed=candidate;last=goal
        if remaining and not selected:
            raise ValueError('No next point fits the flight budget including return reserve')
        plan['waypoints']=selected
    else:
        plan['waypoints']=remaining[:limit]
    if len(total)!=len(set(total)):
        raise ValueError('Duplicate stable coverage point identifiers')
    plan['sortie']=dict(source_total=len(total),total_keys=total,remaining_before=len(remaining),
                        selected_keys=[w['coverage_key'] for w in plan['waypoints']],max_points=limit)
    plan['campaign_completed_keys']=list(checkpoint.get('completed',[]))
    plan['campaign_inventory']=plan.get('inventory_counts',{})
    plan['campaign_unavailable_views']=plan.get('unavailable_views',[])
    plan['buildings_planned']=len({w['building_id'] for w in plan['waypoints']})
    plan['facades_planned']=len({w['facade_id'] for w in plan['waypoints']})
    return plan


def commit(checkpoint,result):
    for name in ('asset_sha256','source_configuration_sha256','source_json_sha256'):
        if checkpoint.get(name) and checkpoint[name]!=result.get(name):
            raise ValueError('Scene/configuration changed during campaign; checkpoint unchanged')
    landing=result.get('landing_result') or {}
    observations=result.get('verified_observations',[])
    keys={o['coverage_key'] for o in observations}
    sortie=result.get('sortie') or {}
    selected=set(sortie.get('selected_keys',[]))
    if (not keys<=selected or not set(sortie.get('failed_keys',[]))<=selected or
            not selected<=set(sortie.get('total_keys',[]))):
        raise ValueError('Capture keys absent from the executed sortie inventory')
    completed=set(checkpoint.get('completed',[]))
    sortie_start=set(checkpoint.pop('active_sortie_start_completed',completed))
    by_image={o['image']:o for o in checkpoint.get('observations',[])}
    by_image.update({o['image']:o for o in observations})
    checkpoint['observations']=list(by_image.values())
    checkpoint['completed']=sorted(completed|keys)
    checkpoint['failed']=sorted((set(checkpoint.get('failed',[]))|set(sortie.get('failed_keys',[])))-(completed|keys))
    checkpoint['total_keys']=sortie.get('total_keys',checkpoint.get('total_keys',[]))
    checkpoint['unavailable_views']=result.get('campaign_unavailable_views',checkpoint.get('unavailable_views',[]))
    checkpoint['rejected_evidence']=checkpoint.get('rejected_evidence',[])+result.get('rejected_evidence',[])
    returned=(landing.get('status')=='landed_on_H' and landing.get('horizontal_error_m',999)<.5)
    from flight_gates import return_outcome
    outcome=return_outcome(landing)
    checkpoint['last_return']=dict(confirmed=returned,landing_result=landing,
        cause=outcome['reason'] if not returned else None,
        initial_return_reason=result.get('initial_return_reason'),run=result.get('run'),
        horizontal_error_m=landing.get('horizontal_error_m'))
    checkpoint['stop_cause']=('return_to_H_failed: '+str(outcome['reason']) if not returned else
        ('no_new_validated_observation' if not keys-sortie_start else None))
    checkpoint.setdefault('sorties',[]).append(dict(run=result.get('run'),
        initial_return_reason=result.get('initial_return_reason'),landing_result=landing,
        battery_start=result.get('battery_start'),battery_end=result.get('battery_end'),
        navigation_failure_reason=result.get('navigation_failure_reason'),
        photographed=len(keys),new_photographed=len(keys-sortie_start),
        failed_keys=sorted(set(sortie.get('failed_keys',[]))-keys)))
    return checkpoint


def atomic_write(path,value):
    temporary=path.with_suffix('.partial.json')
    with temporary.open('w') as stream:
        json.dump(value,stream,indent=2,allow_nan=False);stream.write('\n')
        stream.flush();os.fsync(stream.fileno())
    temporary.replace(path)
    directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def collect_result(result,asset_hash,configuration_hash,inventory_hash,camera_settings=None):
    # A cancelled/failed startup can have a run_status.json without ever
    # producing navigation evidence. Do not label that as a changed scene or
    # attempt to reconcile it into the campaign checkpoint.
    if not result.get('asset_sha256') or not result.get('source_configuration_sha256'):
        raise ValueError('Sortie has no finalized scene/configuration identity; checkpoint unchanged')
    from capture_evidence import verify_run
    observations,rejected=verify_run(result['run'],asset_hash,configuration_hash,inventory_hash,camera_settings)
    result=dict(result,verified_observations=observations,rejected_evidence=rejected,source_json_sha256=inventory_hash)
    plan=json.loads((Path(result['run'])/'coverage_plan.json').read_text())
    result['campaign_unavailable_views']=plan.get('campaign_unavailable_views',plan.get('unavailable_views',[]))
    result['sortie']=dict(result.get('sortie') or {},total_keys=plan.get('sortie',{}).get('total_keys',[]))
    return result


def saved_run_result(run):
    """Recover exposure bookkeeping even when shutdown never wrote run_status."""
    run=Path(run).resolve()
    plan=json.loads((run/'coverage_plan.json').read_text())
    status=run/'run_status.json'
    if status.exists():
        result=json.loads(status.read_text())
    else:
        report=run/'anomalies/inspection_report.json'
        navigation=json.loads(report.read_text()).get('navigation',{}) if report.exists() else {}
        cfg=json.loads((run/'navigation_config.yaml').read_text())
        result=dict(navigation,asset_sha256=cfg['environment'].get('asset_sha256'),
                    source_configuration_sha256=cfg.get('source_configuration_sha256'),
                    recovered_without_run_status=True)
        # An interrupted, unfinalized run supplies exposure evidence, not a
        # definitive list of permanently failed campaign views.
        result['unfinalized_failed_keys']=(navigation.get('sortie') or {}).get('failed_keys',[])
        result['sortie']=dict(plan.get('sortie') or {},failed_keys=[])
    # Saved statuses can name the container mount or an earlier checkout.
    result['reported_run']=result.get('run')
    result['run']=str(run)
    return result,plan


def revalidate_checkpoint(checkpoint,runs_root,asset_hash,configuration_hash,inventory_hash,camera_settings=None):
    """Rebuild verified progress without erasing the history of missing evidence."""
    state=deepcopy(checkpoint)
    previous=set(state.get('completed',[]))
    previous_observations=state.get('observations',[])
    state['completed']=[];state['observations']=[]
    historical={Path(s['run']).name:s for s in state.get('sorties',[]) if s.get('run')}
    candidates={p.parent.name:p.parent for p in Path(runs_root).glob('full_inspection_*/coverage_plan.json')}
    for name,record in historical.items():
        # A verified campaign may be resumed from a protected candidate
        # worktree. Revalidate its recorded evidence at the original location
        # when that directory is still present; otherwise use this repository's
        # local archive path as before.
        recorded=Path(record['run'])
        candidates.setdefault(name,recorded if recorded.is_absolute() and recorded.is_dir()
                              else Path(runs_root)/name)
    report=dict(previous_verified_points=len(previous),runs=[],rejected_evidence=[])
    latest=None
    for name,run in sorted(candidates.items()):
        entry=dict(run=str(run.resolve()),historical=name in historical)
        if name in historical:
            entry['previous_photographed']=historical[name].get('photographed',0)
            entry['previous_new_photographed']=historical[name].get('new_photographed',0)
        try:
            if not run.is_dir():
                raise FileNotFoundError('Historical run directory is missing; saved photos cannot be revalidated')
            result,plan=saved_run_result(run)
            if not (plan.get('sortie') or {}).get('total_keys'):
                entry.update(status='excluded',reason='not a campaign sortie')
                report['runs'].append(entry)
                continue
            result=collect_result(result,asset_hash,configuration_hash,inventory_hash,camera_settings)
            # Validate associations for previously imported runs too. Do not
            # duplicate their historical sortie entries or acquisition counts.
            verdict=commit(dict(completed=[],failed=[]),result)
            if name not in historical:
                commit(state,result)
            else:
                state['observations'].extend(result['verified_observations'])
                state['completed']=sorted(set(state['completed'])|set(verdict['completed']))
            if result.get('landing_result'):
                latest=verdict
            entry.update(status='verified',verified_images=len(result['verified_observations']),
                verified_points=len(verdict['completed']),
                recovered_without_run_status=result.get('recovered_without_run_status',False),
                unfinalized_failed_keys=result.get('unfinalized_failed_keys',[]),
                rejected_evidence=result['rejected_evidence'])
            report['rejected_evidence'].extend(result['rejected_evidence'])
        except (ValueError,OSError,KeyError,TypeError) as exc:
            entry.update(status='unverifiable',reason=f'{type(exc).__name__}: {exc}')
        report['runs'].append(entry)
    by_image={o['image']:o for o in state['observations']}
    state['observations']=list(by_image.values())
    # commit() appends each sortie's rejections forever. After a revalidation
    # the list must state the CURRENT verdict: 44 photos rejected by an older
    # pose computation stayed listed while the verifier accepted them (28 Nov).
    # Earlier verdicts are kept, separately, as history.
    current={str(r.get('sidecar')) for r in report['rejected_evidence']}
    history={json.dumps(r,sort_keys=True):r for r in
             state.get('rejected_evidence_history',[])+state.get('rejected_evidence',[])}
    state['rejected_evidence_history']=[r for r in history.values() if str(r.get('sidecar')) not in current]
    state['rejected_evidence']=list(report['rejected_evidence'])
    state['completed']=sorted({o['coverage_key'] for o in state['observations']})
    state['failed']=sorted(set(state.get('failed',[]))-set(state['completed']))
    # Keep old claims separately; they are not eligible to suppress new work
    # until their actual files can be checked again.
    verified=set(state['completed'])
    state['unverified_completed_keys']=sorted((previous|set(state.get('unverified_completed_keys',[])))-verified)
    quarantined={o['image']:o for o in state.get('unverified_observations',[])+previous_observations
                 if o['image'] not in by_image}
    state['unverified_observations']=list(quarantined.values())
    if latest:
        # Importing an older interrupted run must not overwrite the outcome
        # of a more recent sortie already present in the checkpoint.
        state['last_return']=latest['last_return']
        state['stop_cause']=latest['stop_cause']
    report.update(verified_points=len(verified),verified_images=len(state['observations']),
                  unverified_completed_keys=state['unverified_completed_keys'],
                  removed_from_verified=sorted(previous-verified),
                  added_to_verified=sorted(verified-previous))
    # Never let a tooling/configuration outage silently turn a previously
    # populated campaign into an empty checkpoint.  Keep the prior checkpoint
    # intact and require an operator-visible retry after the verifier is fixed.
    # This does not claim that the new audit verified those records.
    if previous and not verified:
        report['revalidation_blocked']=True
        report['revalidation_block_reason']='zero evidence verified; prior checkpoint preserved for explicit retry'
        return deepcopy(checkpoint),report
    state['revalidation_summary']=dict(verified_points=report['verified_points'],
        verified_images=report['verified_images'],
        unverifiable_runs=[r for r in report['runs'] if r['status']=='unverifiable'],
        rejected_evidence=report['rejected_evidence'])
    return state,report


def backup_checkpoint(path):
    """Content-addressed immutable snapshot before replacing verified progress."""
    if not path.exists():
        return
    content=path.read_bytes()
    folder=path.parent/'revalidation_backups';folder.mkdir(exist_ok=True)
    target=folder/('checkpoint_'+hashlib.sha256(content).hexdigest()+'.json')
    if not target.exists():
        with target.open('xb') as stream:
            stream.write(content);stream.flush();os.fsync(stream.fileno())


def global_report(checkpoint,metadata):
    if checkpoint.get('asset_sha256') and metadata['asset_sha256']!=checkpoint['asset_sha256']:
        raise ValueError('Coverage metadata belongs to a different scene')
    from exterior_coverage import summarize
    views=[]
    for key in checkpoint.get('total_keys',[]):
        building,facade,floor,sample=json.loads(key)
        views.append(dict(waypoint_id=key,building_id=building,facade_id=facade,floor_ref=floor,sample=sample))
    plan=dict(waypoints=views,coverage_scope='all_exterior',unavailable_views=checkpoint.get('unavailable_views',[]),
              apartment_inventory=metadata['residia']['apartments'],building_inventory=metadata['residia']['buildings'])
    report=summarize(plan,checkpoint['completed'],checkpoint['completed'],
                     [dict(waypoint=key,reason='see sortie report') for key in checkpoint['failed']])
    report.update(inventory_counts={k:len(metadata['residia'][k]) for k in ('buildings','facades','floors','apartments')},
        remaining=len(set(checkpoint.get('total_keys',[]))-set(checkpoint['completed'])),
        unresolved=len(checkpoint['failed']),last_return=checkpoint.get('last_return'),
        evidence_count=len(checkpoint.get('observations',[])),source_json_sha256=checkpoint.get('source_json_sha256'))
    return report


def wait_for_resources(env,stop_request=None,wait_s=None,poll_s=15.0,run=subprocess.run,sleep=time.sleep,clock=time.monotonic):
    """A-03 (7 Dec 2026): run the resource preflight, waiting a bounded time.

    Right after a sortie, the simulator teardown has not yet returned its
    memory: sortie 2 of e9853d94 was refused at 10299 MB < 10500 MB a few
    seconds after landing and the whole mission failed. The threshold is
    unchanged; only the measurement is repeated for RESOURCE_PREFLIGHT_WAIT_S
    (default 180 s). No takeoff happens while waiting and an operator stop
    request ends the wait at once."""
    wait_s=float(os.environ.get('RESOURCE_PREFLIGHT_WAIT_S','180') if wait_s is None else wait_s)
    deadline=clock()+max(0.0,wait_s)
    while True:
        result=run([sys.executable,str(ROOT/'scripts/navigation/resource_preflight.py'),str(ROOT/'rosbags')],
                   capture_output=True,text=True,env=env)
        if result.returncode==0 or clock()>=deadline or (stop_request is not None and Path(stop_request).exists()):
            return result
        print(f'[RESOURCE_PREFLIGHT] attente des ressources avant la sortie suivante : {result.stdout.strip()[:300]}',flush=True)
        sleep(poll_s)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('glb',type=Path);p.add_argument('--config',required=True,type=Path)
    p.add_argument('--audit-only',action='store_true',help='Verify saved exposures and checkpoint without launching a sortie')
    a=p.parse_args()
    config=load_config(a.config)
    app_mission=os.environ.get('MISSION_PROFILE')=='targeted' and bool(os.environ.get('APP_MISSION_ID'))
    if config['mission'].get('coverage_scope')!='all_exterior':
        raise SystemExit(subprocess.run(['bash',str(ROOT/'scripts/run_full_inspection.sh'),str(a.glb.resolve())],
            env=dict(os.environ,UAS_SORTIE_CHILD='1')).returncode)
    if not app_mission and any(config['mission'].get(k) for k in ('building_ids','facade_ids','facade_samples','inspection_altitudes','apartment_refs')):
        raise SystemExit('Complete campaign refuses selected-building/facade/height filters; use an explicit short test profile')
    asset_sha256=hashlib.sha256(a.glb.read_bytes()).hexdigest()
    configuration_sha256=hashlib.sha256(a.config.read_bytes()).hexdigest()
    sys.path.insert(0,str(ROOT/'scripts/simulation'))
    from camera_profiles import settings
    from capture_evidence import source_digest
    metadata_path=ROOT/'gazebo_simulation/worlds'/config['environment']['metadata']
    metadata=json.loads(metadata_path.read_text())
    inventory_hash=source_digest(metadata)
    camera_settings=settings(os.environ.get('CAMERA_PROFILE','inspection'),os.environ.get('PERFORMANCE_PROFILE','fluide'))
    identity=hashlib.sha256((asset_sha256+configuration_sha256+inventory_hash).encode()+
        json.dumps(camera_settings,sort_keys=True).encode()).hexdigest()
    try:
        folder,checkpoint_path=campaign_paths(ROOT,identity,os.environ.get('SAADA_CHECKPOINT'))
    except ValueError as exc:
        raise SystemExit(str(exc))
    folder.mkdir(parents=True,exist_ok=True)
    test_mode=os.environ.get('SAADA_TEST_MODE')=='1'
    max_sorties=int(os.environ.get('CAMPAIGN_MAX_SORTIES','0')) if test_mode else 0
    if not test_mode and any(os.environ.get(k) for k in ('SORTIE_MAX_POINTS','CAMPAIGN_MAX_SORTIES')):
        print('[CAMPAIGN] Ignoring test limits: set SAADA_TEST_MODE=1 to enable them',flush=True)
    if max_sorties<0:
        raise SystemExit('CAMPAIGN_MAX_SORTIES must be nonnegative')
    sorties_started=0
    unarmed_retries=0
    with (folder/'campaign.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        checkpoint=json.loads(checkpoint_path.read_text()) if checkpoint_path.exists() else dict(identity=identity,
            asset_sha256=asset_sha256,source_configuration_sha256=configuration_sha256,
            source_json_sha256=inventory_hash,completed=[],failed=[],sorties=[])
        if checkpoint.get('identity')!=identity:
            raise SystemExit('Campaign identity mismatch')
        # Snapshot the durable progress before any revalidation attempt.
        backup_checkpoint(checkpoint_path)
        checkpoint,revalidation=revalidate_checkpoint(checkpoint,ROOT/'rosbags',asset_sha256,
            configuration_sha256,inventory_hash,camera_settings)
        atomic_write(folder/'revalidation_report.json',revalidation)
        if revalidation.get('revalidation_blocked'):
            print('[CAMPAIGN] Revalidation verified zero evidence; existing checkpoint preserved. '
                  'No sortie started. Resolve the verifier issue and retry.',file=sys.stderr,flush=True)
            raise SystemExit(1)
        for entry in revalidation['runs']:
            if entry['status']=='unverifiable' and entry['historical']:
                print(f'[CAMPAIGN] Evidence unavailable: {entry["run"]}: {entry["reason"]}',flush=True)
            elif entry.get('recovered_without_run_status'):
                print(f'[CAMPAIGN] Recovered interrupted run: {entry["run"]} '
                      f'images={entry["verified_images"]} unique_points={entry["verified_points"]}',flush=True)
        if not a.audit_only:
            checkpoint['stop_cause']=None
        stop_request=Path(os.environ.get('APP_STOP_REQUEST_FILE','')) if app_mission else None
        atomic_write(checkpoint_path,checkpoint)
        print('[CAMPAIGN] total_inventory='+json.dumps({k:len(metadata['residia'][k]) for k in ('buildings','facades','floors','apartments')})+
              ' simulation_reset=fresh_PX4_Gazebo_and_battery_after_confirmed_H_landing',flush=True)
        atomic_write(folder/'exterior_coverage.json',global_report(checkpoint,metadata))
        if a.audit_only:
            print(f'[CAMPAIGN] audit acquired={len(checkpoint["completed"])} checkpoint={checkpoint_path}',flush=True)
            return
        print(f'[CAMPAIGN] total_points={len(checkpoint.get("total_keys",[]))} acquired={len(checkpoint["completed"])} remaining={len(set(checkpoint.get("total_keys",[]))-set(checkpoint["completed"]))}',flush=True)
        docker=subprocess.run(['docker','info'],capture_output=True,text=True)
        if docker.returncode:
            checkpoint['stop_cause']='docker_unavailable: '+docker.stderr.strip()
            atomic_write(checkpoint_path,checkpoint)
            print(docker.stderr,file=sys.stderr,end='')
            raise SystemExit('[CAMPAIGN] Docker unavailable; saved exposures verified; no sortie started')
        while True:
            if stop_request and stop_request.exists():
                checkpoint['stop_cause']='operator_stop_before_next_sortie'
                atomic_write(checkpoint_path,checkpoint)
                print(f'[OPERATOR_STOP] no new sortie started; checkpoint={checkpoint_path}',flush=True)
                raise SystemExit(0)
            total=set(checkpoint.get('total_keys',[]));done=set(checkpoint['completed'])
            if total and total<=done:
                print(f'[CAMPAIGN] photographed={len(checkpoint["completed"])} unresolved={len(checkpoint["failed"])} checkpoint={checkpoint_path}',flush=True)
                raise SystemExit(1 if checkpoint['failed'] else 0)
            if not checkpoint_path.exists():
                atomic_write(checkpoint_path,checkpoint)
            result_path=folder/'last_sortie.json';result_path.unlink(missing_ok=True)
            checkpoint['active_sortie_start_completed']=list(checkpoint['completed'])
            atomic_write(checkpoint_path,checkpoint)
            env=dict(os.environ,UAS_SIM_SPEED=os.environ.get('UAS_SIM_SPEED','1'),
                     UAS_SORTIE_CHILD='1',UAS_SORTIE_RESULT=str(result_path),
                     SAADA_CHECKPOINT=str(checkpoint_path),SAADA_TEST_MODE='1' if test_mode else '0',
                     # Saada navigation uses the surveyed GLB plus the live
                     # depth/OctoMap pipeline; no planner or controller
                     # consumes RTAB-Map output. Leave it off by default to
                     # avoid unrelated CPU/RAM work during long campaigns.
                     UAS_ENABLE_SLAM=os.environ.get('UAS_ENABLE_SLAM','false'),
                     SORTIE_MAX_POINTS=os.environ.get('SORTIE_MAX_POINTS','2') if test_mode else '',
                     UAS_SOURCE_JSON_SHA256=inventory_hash)
            if app_mission:
                env['MISSION_PROFILE']='targeted'
                env['APP_MISSION_ID']=os.environ['APP_MISSION_ID']
                env['APP_STOP_REQUEST_FILE']=str(stop_request)
            print(f'[CAMPAIGN] sortie={len(checkpoint["sorties"])+1} completed={len(checkpoint["completed"])} checkpoint={checkpoint_path}',flush=True)
            preflight=wait_for_resources(env,stop_request if app_mission else None)
            if preflight.returncode!=0:
                raise SystemExit(f'Ressources insuffisantes avant la sortie {len(checkpoint["sorties"])+1}; aucun décollage; '
                                 f'checkpoint inchangé ({checkpoint_path}) : {preflight.stdout.strip() or preflight.stderr.strip()}')
            sorties_started+=1
            child=subprocess.run(['bash',str(ROOT/'scripts/run_full_inspection.sh'),str(a.glb.resolve())],env=env)
            if not result_path.exists():
                raise SystemExit(f'Sortie stopped without landing/capture evidence (exit={child.returncode}); checkpoint unchanged: {checkpoint_path}')
            result=json.loads(result_path.read_text())
            retry_reason=unarmed_startup_retry_reason(result)
            if retry_reason and unarmed_retries<MAX_UNARMED_STARTUP_RETRIES and child.returncode not in (130,143):
                unarmed_retries+=1
                print(f'[CAMPAIGN] sortie ended before arming ({retry_reason}); vehicle confirmed on H and '
                      f'disarmed; fresh SITL session retry {unarmed_retries}/{MAX_UNARMED_STARTUP_RETRIES}; '
                      f'journal={result.get("run")}',flush=True)
                continue
            try:
                result=collect_result(result,asset_sha256,configuration_sha256,inventory_hash,camera_settings)
                checkpoint=commit(checkpoint,result)
            except (ValueError,OSError,KeyError) as exc:
                raise SystemExit(f'{exc}; journal={result.get("run")}; checkpoint={checkpoint_path}')
            atomic_write(checkpoint_path,checkpoint)
            metadata_path=ROOT/'gazebo_simulation/worlds'/load_config(a.config)['environment']['metadata']
            metadata=json.loads(metadata_path.read_text())
            report_path=folder/'exterior_coverage.json'
            atomic_write(report_path,global_report(checkpoint,metadata))
            remaining=set(checkpoint['total_keys'])-set(checkpoint['completed'])
            retryable=len(set(checkpoint['failed']) & remaining)
            print(f'[CAMPAIGN] total_points={len(checkpoint["total_keys"])} acquired={len(checkpoint["completed"])} remaining={len(remaining)} retryable_failed={retryable}',flush=True)
            if child.returncode in (130,143):
                raise SystemExit(f'Operator stop; verified photos saved; checkpoint={checkpoint_path}')
            if stop_request and stop_request.exists():
                checkpoint['stop_cause']='operator_stop_after_confirmed_landing'
                atomic_write(checkpoint_path,checkpoint)
                print(f'[OPERATOR_STOP] confirmed landing recorded; no new sortie started; checkpoint={checkpoint_path}',flush=True)
                raise SystemExit(0)
            if checkpoint.get('stop_cause'):
                raise SystemExit(f'{checkpoint["stop_cause"]}; photos saved; checkpoint={checkpoint_path}')
            reason=result.get('initial_return_reason') or ''
            landing=result.get('landing_result') or {}
            return_result=result.get('return_result') or {}
            start_completed=set(checkpoint.get('active_sortie_start_completed',[]))
            made_progress=bool(set(checkpoint.get('completed',[]))-start_completed)
            confirmed_safe_landing=(return_result.get('status')=='returned' and
                landing.get('status')=='landed_on_H' and
                isinstance(landing.get('horizontal_error_m'),(int,float)) and
                landing['horizontal_error_m']<=0.5)
            if result.get('navigation_failure_reason') and not (confirmed_safe_landing and made_progress):
                raise SystemExit(f'Navigation failure without safe landing and verified progress: '
                    f'{result["navigation_failure_reason"]}; checkpoint={checkpoint_path}')
            recoverable_reason=reason.startswith(('battery_return_reserve','work_blocked_after_retries','all_inspection_waypoints','sortie_time_budget_return','host_memory_reserve'))
            if child.returncode and not recoverable_reason and not (confirmed_safe_landing and made_progress):
                raise SystemExit(f'Critical sortie failure: {reason}; verified captures saved, campaign stopped; journal={result.get("run")}')
            if child.returncode and confirmed_safe_landing and made_progress and not recoverable_reason:
                print(f'[CAMPAIGN] sortie_failure_after_confirmed_H_landing={reason}; validated_photos={len(set(checkpoint.get("completed",[]))-start_completed)}; continuing from checkpoint',flush=True)
            unarmed_retries=0
            if max_sorties and sorties_started>=max_sorties:
                print(f'[CAMPAIGN] Requested sortie limit reached; checkpoint={checkpoint_path}',flush=True)
                return


if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\n[CAMPAIGN] Interrupted by operator; saved run evidence will be reverified on resume.',flush=True)
        raise SystemExit(130)
