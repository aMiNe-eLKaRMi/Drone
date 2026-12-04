"""Pinhole geometry for level-camera facade inspection (no ROS dependency).

Camera convention (verified 29 Nov 2026 against the 1 628 recorded exposures
and the Blender defect geometry): the TF frame of the images,
``x500_depth_0/rgbd_camera_link/rgbd_camera``, is an OPTICAL frame
(x right, y down, z forward). Pixel rays are rotated as optical vectors. The
former code converted them to FLU first and then applied this optical
rotation, which placed defects a median 9.5 m away (max 33.7 m, 417 cases).
"""
import math
import numpy as np

MODEL_TO_SENSOR = (.13233, 0., .50078)
PLANE_BAND_M = .05          # dominant depth band around the median
PLANE_INLIER_M = .02        # distance to the fitted plane
MIN_INLIER_FRACTION = .4    # share of the patch that must be that plane


def pixel_ray_optical(u, v, depth, intrinsics):
    """Optical-frame point (x right, y down, z forward) of pixel (u, v) at depth."""
    fx, fy, cx, cy = intrinsics
    return np.array([(u-cx)*depth/fx, (v-cy)*depth/fy, depth], dtype=float)


def project_optical(point, intrinsics):
    """Pixel (u, v) and depth of an optical-frame point, or None behind the camera."""
    fx, fy, cx, cy = intrinsics
    if point[2] <= 0:
        return None
    return cx+fx*point[0]/point[2], cy+fy*point[1]/point[2], float(point[2])


def rotate(vector, quaternion):
    q = np.asarray(quaternion[:3], dtype=float)
    v = np.asarray(vector, dtype=float)
    return v+2*np.cross(q, np.cross(q, v)+quaternion[3]*v)


NORMAL_RADII_PX = (64, 40, 24, 12)


def surface_normal(depth, u, v, intrinsics, quaternion, target, origin, radius=None):
    """Facade normal under a detection, or None when no dominant plane exists.

    Default: cascade from the most accurate (widest) window to the most
    tolerant. Replay of 120 visible ground-truth defects (30 Nov 2026):
    12 px alone accepted 67 % with a 6.2 deg median error; widest-first
    cascade 70 % at 2.8 deg. The 30 Nov L13/L14 flights had their only
    detections rejected at 12 px (a slab 1 m in front filled half the window)
    and recovered at 64 px with the true facade normal (0.006, -1.000, 0).
    """
    if radius is None:
        for r in NORMAL_RADII_PX:
            normal = surface_normal(depth, u, v, intrinsics, quaternion, target, origin, radius=r)
            if normal is not None:
                return normal
        return None
    h, w = depth.shape
    points = []
    fx, fy, cx, cy = intrinsics
    step = max(3, radius//4)                  # ~9x9 samples whatever the radius
    for y in range(max(0, int(v)-radius), min(h, int(v)+radius+1), step):
        for x in range(max(0, int(u)-radius), min(w, int(u)+radius+1), step):
            z = float(depth[y, x])
            if math.isfinite(z) and z > 0:
                points.append(pixel_ray_optical(x, y, z, intrinsics))
    if len(points) < 12:
        return None
    points = np.asarray(points)
    total = len(points)
    # Robust plane: the simulated depth is clean (~0.1 mm between pixels) but
    # a defect patch often holds two surfaces 10-20 cm apart (wall and relief,
    # frame or recess). The former +/-max(15 cm, 8 %) band kept both and
    # 62 % of real visible defects were rejected as non planar, with accepted
    # normals 48 deg (median) off (replay of 120 cases, 30 Nov 2026). Keep the
    # dominant depth band, fit, then refit on the inliers of that plane.
    median = np.median(points[:, 2])          # optical z = depth
    points = points[np.abs(points[:, 2]-median) < PLANE_BAND_M]
    if len(points) < 12:
        return None
    for _ in range(2):
        centre = np.mean(points, axis=0)
        _, singular, vh = np.linalg.svd(points-centre, full_matrices=False)
        inliers = points[np.abs((points-centre)@vh[-1]) < PLANE_INLIER_M]
        if len(inliers) < 12:
            return None
        points = inliers
    if len(points) < MIN_INLIER_FRACTION*total:
        return None                            # no dominant plane under the box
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


REVISIT_ANGLES_DEG=(0., 20., -20., 35., -35., 50., -50.)
REVISIT_EXTRA_DISTANCES_M=(0., .5, 1.)
REVISIT_HEIGHT_OFFSETS_M=(0., .6, -.6)


def revisit_candidates(target, normal, camera_distance=2.5, min_wall_distance=2.5, max_distance=None):
    """Alternative safe-view candidates for a revisit, best first (phase 10).

    Frontal first, then oblique/lateral views rotated about the vertical by up
    to 50 deg (beyond that the defect is too foreshortened: cos 50 = 0.64),
    then farther and +/-0.6 m higher/lower views (the fixed camera covers
    about +/-1.27 m vertically at 3 m). Each candidate must still pass the
    normal waypoint validation (clearance, line of sight, geofence); this
    function never relaxes a margin.
    """
    normal = np.asarray(normal, dtype=float)
    normal[2] = 0.
    length = np.linalg.norm(normal)
    if not np.isfinite(length) or length < .5:
        raise ValueError('Facade normal unavailable')
    normal /= length
    base = max(camera_distance, min_wall_distance)
    out = []
    for extra in REVISIT_EXTRA_DISTANCES_M:
        distance = base+extra
        if max_distance is not None and distance > max(max_distance, base)+1e-9:
            continue
        for angle in REVISIT_ANGLES_DEG:
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            direction = np.array([c*normal[0]-s*normal[1], s*normal[0]+c*normal[1], 0.])
            for dz in REVISIT_HEIGHT_OFFSETS_M:
                goal = np.asarray(target, dtype=float)+direction*(distance+MODEL_TO_SENSOR[0]+.2)
                goal[2] = target[2]-MODEL_TO_SENSOR[2]+dz
                yaw = math.atan2(target[1]-goal[1], target[0]-goal[0])
                out.append((tuple(map(float, goal)), yaw, dict(angle_deg=angle, camera_distance_m=distance, height_offset_m=dz)))
    out.sort(key=lambda item: (abs(item[2]['angle_deg']), item[2]['camera_distance_m'], abs(item[2]['height_offset_m'])))
    return out


def first_safe_revisit(candidates, validate):
    """Return (goal, yaw, view, tried, reasons) for the first candidate that
    `validate(goal)` accepts unchanged, or (None, None, None, tried, reasons)."""
    reasons = {}
    for index, (goal, yaw, view) in enumerate(candidates, 1):
        ok, reason = validate(goal)
        if ok:
            return goal, yaw, view, index, reasons
        reasons[reason] = reasons.get(reason, 0)+1
    return None, None, None, len(candidates), reasons


def confirmation_view(bbox, width, height, min_area=.002, max_area=.6):
    u, v, w, h = bbox
    if not .2*width <= u <= .8*width or not .2*height <= v <= .8*height:
        return 'recenter'
    area = w*h/(width*height)
    return 'approach' if area < min_area else 'move_back' if area > max_area else 'accept'
