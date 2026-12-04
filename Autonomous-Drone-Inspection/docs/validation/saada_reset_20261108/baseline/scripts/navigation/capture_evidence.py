"""Verify persisted exposures independently of detector results and landing."""
import hashlib
import json
import math
from pathlib import Path
import subprocess


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_digest(metadata):
    source=metadata['residia']['source_document']
    return hashlib.sha256(json.dumps(source,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def verify_run(run,asset_hash,configuration_hash,inventory_hash,camera_settings=None):
    from saada_sorties import coverage_key
    from safety.config import load_config
    from safety.obstacles import transform
    from mission_plan import verify_plan
    run=Path(run).resolve()
    cfg=json.loads((run/'navigation_config.yaml').read_text())
    metadata=json.loads((run/'environment.metadata.json').read_text())
    if (cfg.get('source_configuration_sha256')!=configuration_hash or
            sha256(run/'environment.glb')!=asset_hash or source_digest(metadata)!=inventory_hash):
        raise ValueError('Capture run belongs to a different GLB/configuration/source JSON')
    if camera_settings is not None and cfg.get('rendering',{}).get('camera')!=camera_settings:
        raise ValueError('Capture camera profile differs from the resumed campaign')
    plan=json.loads((run/'coverage_plan.json').read_text())
    verify_plan(plan,load_config(run/'navigation_config.yaml'))
    result=[];rejected=[]
    for sidecar in sorted((run/'inspection_frames').glob('initial_*.json')):
        try:
            exposure=json.loads(sidecar.read_text())
            image=sidecar.with_suffix('.jpg')
            if image.is_symlink() or sidecar.is_symlink():
                raise ValueError('symlink evidence refused')
            context=exposure['inspection_context']
            index=exposure['waypoint']
            view=plan['waypoints'][index]
            refs=context['mission_target_references']
            if (exposure.get('accepted') is not True or context['asset_sha256']!=asset_hash or
                context['run_id']!=run.name or context['mission_id']!=cfg['mission']['id'] or
                exposure['phase']!='initial' or exposure['request_id']!=sidecar.stem or
                any(refs.get(a)!=view.get(b) for a,b in
                    [('building_ref','building_id'),('facade_ref','facade_id'),('floor_ref','floor_ref')])):
                raise ValueError('exposure/mission/waypoint association mismatch')
            if (context.get('plan_sha256',plan.get('plan_sha256'))!=plan.get('plan_sha256') or
                    context.get('source_json_sha256',inventory_hash)!=inventory_hash):
                raise ValueError('exposure plan/source JSON version mismatch')
            key=coverage_key(view)
            if view.get('coverage_key',key)!=key or context.get('coverage_key',key)!=key:
                raise ValueError('stable coverage key mismatch')
            if context['coordinate_transform']['world_to_odom']!=cfg['world_to_odom']:
                raise ValueError('exposure coordinate transform mismatch')
            pose=exposure['camera_pose']
            if (exposure['camera_pose_status']!='exposure_tf' or pose['frame_id']!='odom' or
                pose['stamp_ns']!=exposure['stamp'] or exposure['stamp']<=exposure['requested_stamp'] or
                len(pose['position'])!=3 or len(pose['orientation_xyzw'])!=4 or
                not all(math.isfinite(v) for v in pose['position']+pose['orientation_xyzw'])):
                raise ValueError('missing/invalid exposure pose')
            rotation=transform(rotation=pose['orientation_xyzw'])
            offset=(.13233,0.,.50078)  # model -> x500 RGB-D sensor, as in TfBridge
            expected=[view[k]+sum(rotation[i][j]*offset[j] for j in range(3)) for i,k in enumerate('xyz')]
            error=math.dist(expected,pose['position'])
            if error>.3:
                raise ValueError(f'exposure left the validated waypoint tolerance: {error:.3f} m')
            checksum=sha256(image)
            if exposure.get('image_sha256',checksum)!=checksum:
                raise ValueError('image SHA256 mismatch')
            # Decode the entire file, not only its JPEG magic bytes.
            decode=subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(image),'-frames:v','1','-f','null','-'],
                                  capture_output=True,timeout=20)
            if decode.returncode:
                raise ValueError('JPEG decode failed: '+decode.stderr.decode(errors='replace')[:200])
            result.append(dict(coverage_key=key,run=str(run),mission_id=context['mission_id'],
                request_id=exposure['request_id'],image=str(image),image_sha256=checksum,
                sidecar=str(sidecar),sidecar_sha256=sha256(sidecar),camera_pose=pose,
                building_ref=view['building_id'],facade_ref=view['facade_id'],floor_ref=view.get('floor_ref'),
                apartment_association=refs.get('apartment_association','to_confirm'),
                pose_error_m=error,validation='accepted_exposure_and_decoded_image'))
        except (OSError,ValueError,KeyError,IndexError,TypeError,subprocess.SubprocessError) as exc:
            rejected.append(dict(sidecar=str(sidecar),reason=str(exc)))
    return result,rejected
