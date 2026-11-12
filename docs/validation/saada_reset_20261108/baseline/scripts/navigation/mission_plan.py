"""One audited plan shared by preflight, ROS publication and path following."""
import hashlib
import json
import math


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def config_digest(config):
    return digest({k:config.get(k) for k in
                   ('environment','map_pose','world_to_odom','mission','navigation','geofence','rendering','physics','drone_home')})


def seal_plan(plan, config):
    result = dict(plan)
    result['configuration_sha256'] = config_digest(config)
    result.pop('plan_sha256',None)
    result['plan_sha256'] = digest(result)
    return result


def verify_plan(plan, config):
    content = dict(plan)
    expected = content.pop('plan_sha256',None)
    if expected != digest(content) or plan.get('configuration_sha256') != config_digest(config):
        raise ValueError('Inspection plan digest/configuration mismatch; refusing to arm')
    if not plan.get('waypoints'):
        raise ValueError('Empty inspection plan; refusing to arm')
    return plan


def path_matches(plan, poses):
    if len(poses) != len(plan['waypoints']):
        return False
    for item,pose in zip(plan['waypoints'],poses):
        p,q = pose.pose.position,pose.pose.orientation
        if math.dist((p.x,p.y,p.z),tuple(item[k] for k in ('x','y','z'))) > 1e-5:
            return False
        yaw = math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
        if abs(math.remainder(yaw-item['yaw'],2*math.pi)) > 1e-5:
            return False
    return True
