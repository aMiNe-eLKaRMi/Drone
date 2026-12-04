"""Verify persisted exposures independently of detector results and landing."""
import hashlib
import json
import math
from pathlib import Path
import subprocess


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def camera_profiles_compatible(actual, expected):
    """Allow a cadence change while keeping every image-geometry setting fixed.

    The acquisition rate belongs to each run's camera_profile.json and remains
    part of its provenance. It does not change the geometry or validity of an
    already accepted still image.
    """
    if not isinstance(actual,dict) or not isinstance(expected,dict):
        return False
    return ({k:v for k,v in actual.items() if k!='update_rate'} ==
            {k:v for k,v in expected.items() if k!='update_rate'})


def source_digest(metadata):
    source=metadata['residia']['source_document']
    return hashlib.sha256(json.dumps(source,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def resolve_view_by_capture_key(plan, exposure):
    """Resolve the planned target from immutable capture provenance.

    The numeric ``waypoint`` field is an execution-order index and can differ
    from the index in the full coverage plan after a sortie filters or
    reorders work.  The stable coverage key recorded at capture time is the
    authoritative association.  Still validate the index as well-formed so
    corrupt metadata cannot pass as a capture.
    """
    waypoints=plan.get('waypoints')
    if not isinstance(waypoints,list):
        raise ValueError('coverage plan has no waypoint list')
    index=exposure.get('waypoint')
    if isinstance(index,bool) or not isinstance(index,int) or not 0<=index<len(waypoints):
        raise ValueError('capture waypoint index is invalid')
    context=exposure.get('inspection_context') or {}
    key=context.get('coverage_key')
    if not isinstance(key,str) or not key:
        raise ValueError('capture has no stable coverage key')
    matches=[view for view in waypoints if view.get('coverage_key')==key]
    if not matches:
        raise ValueError('stable coverage key is absent from plan')
    if len(matches)>1:
        raise ValueError('stable coverage key is ambiguous in plan')
    return matches[0]


def expected_camera_position(view, sensor_offset=(.13233, 0., .50078)):
    """Return the RGB-D sensor origin from the planned vehicle pose.

    ``camera_pose.orientation_xyzw`` is expressed in the optical camera frame,
    whose axes include the camera's fixed optical rotation.  The mount offset
    above is expressed in the vehicle body frame, so rotating it by the
    optical-frame quaternion applies that fixed rotation a second time.  The
    plan's yaw is the vehicle-body orientation used for this stationary
    exposure; roll/pitch are constrained by the capture stability gate.
    """
    yaw=float(view['yaw'])
    ox,oy,oz=map(float,sensor_offset)
    c,s=math.cos(yaw),math.sin(yaw)
    return [float(view['x'])+c*ox-s*oy,
            float(view['y'])+s*ox+c*oy,
            float(view['z'])+oz]


def verify_run(run,asset_hash,configuration_hash,inventory_hash,camera_settings=None):
    from saada_sorties import coverage_key
    from safety.config import load_config
    from mission_plan import verify_plan
    run=Path(run).resolve()
    cfg=json.loads((run/'navigation_config.yaml').read_text())
    metadata=json.loads((run/'environment.metadata.json').read_text())
    if (cfg.get('source_configuration_sha256')!=configuration_hash or
            sha256(run/'environment.glb')!=asset_hash or source_digest(metadata)!=inventory_hash):
        raise ValueError('Capture run belongs to a different GLB/configuration/source JSON')
    recorded_camera=cfg.get('rendering',{}).get('camera')
    if camera_settings is not None and not camera_profiles_compatible(recorded_camera,camera_settings):
        raise ValueError('Capture camera geometry differs from the resumed campaign')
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
            view=resolve_view_by_capture_key(plan,exposure)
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
            # The mount offset is vehicle-body relative; the sidecar quaternion
            # is optical-camera relative. Use the planned body yaw instead.
            expected=expected_camera_position(view)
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
