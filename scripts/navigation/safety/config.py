"""Strict environment configuration and deterministic GLB-to-config lookup."""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def config_for_glb(glb, directory=None):
    path = Path(directory or ROOT / 'config/environments') / (Path(glb).stem + '.yaml')
    if not path.is_file():
        raise ValueError(f'No navigation configuration for {Path(glb).name}: {path}')
    return path


def load_config(path):
    text = Path(path).read_text()
    # JSON is a subset of YAML 1.2; shipped configs require no extra dependency.
    try:
        cfg = json.loads(text)
    except json.JSONDecodeError:
        import yaml
        cfg = yaml.safe_load(text)
    from .geofence import Geofence, command_geofence
    if cfg.get('rendering', {}).get('renderer', 'auto') not in ('auto', 'gpu', 'software'):
        raise ValueError('rendering.renderer must be auto, gpu or software')
    Geofence(cfg['geofence'])
    nav = cfg['navigation']
    if type(nav.get('ground_truth_navigation',False)) is not bool:
        raise ValueError('ground_truth_navigation must be boolean')
    margin = nav.get('tracking_margin', 0.)
    if isinstance(margin, bool) or not math.isfinite(margin) or margin < 0:
        raise ValueError('navigation.tracking_margin must be finite and nonnegative')
    command_geofence(cfg)
    for section, keys in (('battery', ('critical_percent', 'return_home_percent')),
                          ('revisit', ('target_distance', 'min_distance', 'stabilization_time')),
                          ('anomaly_tracking', ('duplicate_radius',))):
        for key in keys:
            value = cfg.get(section, {}).get(key)
            if value is not None and (isinstance(value, bool) or not math.isfinite(value) or value <= 0):
                raise ValueError(f'{section}.{key} must be positive and finite')
    battery = cfg.get('battery', {})
    if not 0 < battery.get('critical_percent', 15) < battery.get('return_home_percent', 20) <= 100:
        raise ValueError('Battery thresholds require 0 < critical < return_home <= 100')
    attempts = cfg.get('revisit', {}).get('max_attempts', 3)
    if type(attempts) is not int or not 1 <= attempts <= 20:
        raise ValueError('revisit.max_attempts must be an integer in [1,20]')
    wall = nav.get('min_wall_distance', nav['obstacle_clearance'])
    if not math.isfinite(wall) or wall <= 0 or nav['inspection_distance'] < wall:
        raise ValueError('inspection_distance must be >= positive min_wall_distance')
    if nav.get('max_wall_distance',float('inf')) < nav['inspection_distance']:
        raise ValueError('max_wall_distance must be >= inspection_distance')
    retries = nav.get('max_waypoint_retries',3)
    if type(retries) is not int or not 0 <= retries <= 10:
        raise ValueError('max_waypoint_retries must be an integer in [0,10]')
    for key in ('obstacle_clearance', 'ground_clearance', 'roof_clearance',
                'inspection_distance', 'recovery_speed', 'map_timeout', 'pose_timeout'):
        if not math.isfinite(nav[key]) or nav[key] <= 0:
            raise ValueError(f'navigation.{key} must be positive and finite')
    if type(nav['max_replan_attempts']) is not int or not 1 <= nav['max_replan_attempts'] <= 20:
        raise ValueError('max_replan_attempts must be an integer in [1, 20]')
    if not 0 < nav['resolution'] <= nav['obstacle_clearance'] / 2:
        raise ValueError('resolution must be positive and <= obstacle_clearance / 2')
    if type(nav.get('max_search_nodes', 30000)) is not int or nav.get('max_search_nodes', 30000) <= 0:
        raise ValueError('max_search_nodes must be a positive integer')
    if not math.isfinite(nav.get('search_timeout', 2.)) or nav.get('search_timeout', 2.) <= 0:
        raise ValueError('search_timeout must be positive and finite')
    for key in ('recovery_timeout', 'confirmation_time'):
        if not math.isfinite(cfg['emergency'][key]) or cfg['emergency'][key] <= 0:
            raise ValueError(f'emergency.{key} must be positive')
    for key in ('boundary_recovery', 'return_home_on_failure'):
        if not isinstance(cfg['emergency'][key], bool):
            raise ValueError(f'emergency.{key} must be boolean')
    if cfg['frame_id'] != 'odom':
        raise ValueError('Navigation requires the odom frame')
    for key, size in (('map_pose', 6), ('spawn_pose', 6), ('world_to_odom', 3)):
        if len(cfg[key]) != size or not all(math.isfinite(v) for v in cfg[key]):
            raise ValueError(f'Invalid {key}')
    fence = Geofence(cfg['geofence'])
    if not fence.contains(cfg['mission']['takeoff'], safe=True):
        raise ValueError('Takeoff target must be inside the safety zone')
    if not math.isfinite(cfg['ground_z']):
        raise ValueError('Invalid ground_z')
    mission = cfg['mission']
    regions = mission.get('regions', [])
    if not isinstance(regions, list) or any(not isinstance(r, dict) for r in regions):
        raise ValueError('mission.regions must be a list of facade configurations')
    floor = cfg['ground_z'] + nav['ground_clearance']
    if mission['takeoff'][2] < floor:
        raise ValueError('Takeoff target violates ground clearance')
    for override in [None, *regions]:
        region = dict(mission)
        region.update(override or {})
        _validate_region(region, nav, fence, floor)
    cfg['_path'] = str(Path(path).resolve())
    return cfg


def _validate_region(mission, nav, fence, floor):
    """Validate every declared area before any part of the mission can arm."""
    for key in ('facade_x_min', 'facade_x_max', 'wall_y', 'alt_min', 'alt_max'):
        if not math.isfinite(mission[key]):
            raise ValueError(f'mission.{key} must be finite')
    if mission['facade_x_min'] > mission['facade_x_max'] or mission['alt_min'] > mission['alt_max']:
        raise ValueError('Mission coverage ranges must be ordered')
    # The four corners bound the rectangular facade scan generated by coverage.
    normal = mission.get('facade_normal', [0., -1., 0.])
    if len(normal) != 3 or normal[0] != 0 or abs(normal[1]) != 1 or normal[2] != 0:
        raise ValueError('Current facade strips require normal [0, +/-1, 0]')
    y = mission['wall_y'] - .25 + normal[1]*nav['inspection_distance']
    for x in (mission['facade_x_min'], mission['facade_x_max']):
        for z in (mission['alt_min'], mission['alt_max']):
            if not fence.contains((x, y, z), safe=True) or z < floor:
                raise ValueError('Mission coverage must remain inside the geofence safety zone and above ground clearance')


def node_config(node):
    node.declare_parameter('environment_config', '')
    path = node.get_parameter('environment_config').value
    if path:
        return load_config(path)
    if node.has_parameter('environment_glb') and node.get_parameter('environment_glb').value:
        raise ValueError('environment_glb requires an explicit environment_config')
    return None
