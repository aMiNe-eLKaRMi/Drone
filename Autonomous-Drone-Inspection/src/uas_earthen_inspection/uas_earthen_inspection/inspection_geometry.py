"""Pinhole/FLU geometry for level-camera facade inspection (no ROS dependency)."""
import math
import numpy as np

MODEL_TO_SENSOR = (.13233, 0., .50078)


def rotate(vector, quaternion):
    q = np.asarray(quaternion[:3], dtype=float)
    v = np.asarray(vector, dtype=float)
    return v+2*np.cross(q, np.cross(q, v)+quaternion[3]*v)


def surface_normal(depth, u, v, intrinsics, quaternion, target, origin):
    h, w = depth.shape
    points = []
    fx, fy, cx, cy = intrinsics
    for y in range(max(0, int(v)-12), min(h, int(v)+13), 3):
        for x in range(max(0, int(u)-12), min(w, int(u)+13), 3):
            z = float(depth[y, x])
            if math.isfinite(z) and z > 0:
                points.append((z, -(x-cx)*z/fx, -(y-cy)*z/fy))
    if len(points) < 12:
        return None
    points = np.asarray(points)
    median = np.median(points[:, 0])
    points = points[np.abs(points[:, 0]-median) < max(.15, median*.08)]
    if len(points) < 12:
        return None
    _, singular, vh = np.linalg.svd(points-np.mean(points, axis=0), full_matrices=False)
    if singular[1] < 1e-5 or singular[2]/singular[1] > .3:
        return None
    normal = rotate(vh[-1], quaternion)
    if abs(normal[2]) > .5:  # no gimbal: don't treat a roof/ground as a vertical facade
        return None
    normal[2] = 0.
    normal /= np.linalg.norm(normal)
    if np.dot(normal, np.asarray(origin)-np.asarray(target)) < 0:
        normal = -normal
    return normal


def revisit_pose(target, normal, camera_distance=2.5, min_wall_distance=2.5):
    normal = np.asarray(normal, dtype=float)
    normal[2] = 0.
    length = np.linalg.norm(normal)
    if not np.isfinite(length) or length < .5:
        raise ValueError('Facade normal unavailable')
    normal /= length
    # Distance is measured to the CAMERA, not merely the vehicle origin.
    distance = max(camera_distance, min_wall_distance)+MODEL_TO_SENSOR[0]+.2
    goal = np.asarray(target)+normal*distance
    goal[2] = target[2]-MODEL_TO_SENSOR[2]
    yaw = math.atan2(target[1]-goal[1], target[0]-goal[0])
    return tuple(map(float, goal)), yaw


def confirmation_view(bbox, width, height, min_area=.002, max_area=.6):
    u, v, w, h = bbox
    if not .2*width <= u <= .8*width or not .2*height <= v <= .8*height:
        return 'recenter'
    area = w*h/(width*height)
    return 'approach' if area < min_area else 'move_back' if area > max_area else 'accept'
