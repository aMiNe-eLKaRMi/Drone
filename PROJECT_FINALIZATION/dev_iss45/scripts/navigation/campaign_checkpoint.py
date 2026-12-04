"""Durable per-capture updates for a Saada campaign checkpoint."""
import fcntl
import hashlib
import json
import os
from pathlib import Path


def persist_capture(checkpoint_path, run_dir, request, coverage_plan, asset_sha256):
    key=(request.get('inspection_context') or {}).get('coverage_key')
    request_id=request.get('request_id')
    if not key or not request_id:
        return None
    run_dir=Path(run_dir)
    sidecar=run_dir/'inspection_frames'/f'{request_id}.json'
    image=sidecar.with_suffix('.jpg')
    evidence=json.loads(sidecar.read_text())
    context=evidence.get('inspection_context',{})
    if (evidence.get('accepted') is not True or not image.is_file() or
            context.get('coverage_key')!=key or
            context.get('plan_sha256')!=coverage_plan.get('plan_sha256')):
        raise ValueError('capture sidecar is not accepted for the active plan')
    digest=hashlib.sha256(image.read_bytes()).hexdigest()
    if evidence.get('image_sha256')!=digest:
        raise ValueError('capture image hash differs from accepted sidecar')
    proof=dict(coverage_key=key,run=str(run_dir),mission_id=context.get('mission_id'),
        request_id=request_id,image=str(image),image_sha256=digest,
        sidecar=str(sidecar),sidecar_sha256=hashlib.sha256(sidecar.read_bytes()).hexdigest(),
        validation='accepted_camera_sidecar_and_sha256')
    path=Path(checkpoint_path)
    lock_path=path.with_suffix('.progress.lock')
    with lock_path.open('a+') as lock:
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
        state=json.loads(path.read_text())
        if state.get('asset_sha256')!=asset_sha256:
            raise ValueError('campaign checkpoint asset identity mismatch')
        completed=set(state.get('completed',[]));completed.add(key)
        observations={item.get('image'):item for item in state.get('observations',[]) if item.get('image')}
        observations[str(image)]=proof
        state['completed']=sorted(completed)
        state['observations']=list(observations.values())
        state['total_keys']=coverage_plan.get('sortie',{}).get('total_keys',state.get('total_keys',[]))
        temp=path.with_suffix('.live.partial')
        with temp.open('w') as stream:
            json.dump(state,stream,indent=2,allow_nan=False);stream.write('\n');stream.flush();os.fsync(stream.fileno())
        temp.replace(path)
        fcntl.flock(lock.fileno(),fcntl.LOCK_UN)
    return proof
