"""Freshness policy for a change-published obstacle map and its depth source."""
import math


DEPTH_SOURCE_RECEIPT_TIMEOUT_S = 2.5
# The native Gazebo clock bridge was measured up to 200 ms ahead of a
# consumer's local ROS time while the host was under SITL load. Keep this
# bounded allowance for that callback lag; positive-age limits and monotonic
# receipt watchdogs remain unchanged.
SIM_CLOCK_FUTURE_SKEW_S = 0.25
# Saada point clouds arrive at about 1 Hz and were measured up to 1.212 s old
# under the normal render/bridge pipeline. Keep 38 ms of margin over that
# measured maximum and remain well inside the 2.5 s receipt watchdog.
DEPTH_ACQUISITION_MAX_AGE_S = 1.25


def acquisition_stamp_is_fresh(age_s, max_age_s=DEPTH_ACQUISITION_MAX_AGE_S):
    return (age_s is not None and math.isfinite(age_s) and
            -SIM_CLOCK_FUTURE_SKEW_S <= age_s <= max_age_s)


def live_obstacle_failure_reason(map_available, depth_receipt_age_s,
                                 depth_timeout_s=DEPTH_SOURCE_RECEIPT_TIMEOUT_S):
    """Require an initialized map and a current depth stream.

    OctoMap's centers topic is change-published: a stable world can have no
    new map message while the depth camera continues to observe it. The
    cleaned depth stream is therefore the liveness signal; the map is never
    allowed to be absent. Receipt age accounts for measured sanitizer cadence,
    while the callback independently validates the acquisition stamp.
    """
    if not map_available:
        return 'Live obstacle map absent'
    if (depth_receipt_age_s is None or not math.isfinite(depth_receipt_age_s) or
            depth_receipt_age_s < 0.0 or depth_receipt_age_s > depth_timeout_s):
        age = 'unknown' if depth_receipt_age_s is None else f'{depth_receipt_age_s:.3f}s'
        return f'Depth cloud stale: received_age={age} limit={depth_timeout_s:.3f}s'
    return None


def home_descent_can_use_initialized_map(returning_home, home_approach_phase):
    """Depth liveness is not required inside the checked, vertical H descent.

    The descent still needs fresh position/velocity telemetry and a valid map;
    its corridor is checked against that initialized map on every control tick.
    """
    return returning_home and home_approach_phase == 'descending'


def depth_stream_required(returning_home, home_approach_phase):
    """A depth timeout triggers return once; a checked H return reuses its map.

    The caller must still require an initialized obstacle map and keep pose,
    route, collision, geofence, and home-corridor checks active.
    """
    return not returning_home and not home_descent_can_use_initialized_map(
        returning_home, home_approach_phase
    )


def return_replan_map_usable(map_age_s, map_timeout_s, map_initialized, depth_receipt_age_s,
                             depth_timeout_s=DEPTH_SOURCE_RECEIPT_TIMEOUT_S):
    """Map condition for ONE collision-checked return replan (A-05, 7 Dec 2026).

    A recent OctoMap revision is always usable. An unchanged one is usable only
    when it was initialized AND the depth stream is still alive: in open sky
    every depth image has no return (sanitizer « no_finite_points »), so the
    octree is not republished although the sensor is fresh. Run
    full_inspection_20261207_032717_66439 then rejected the replan at
    map_age=141 s with depth 0.1 s old and landed 22 m off H. This matches the
    in-flight guard, which already keeps the initialized map in that case.
    A dead depth stream or a never-initialized map still rejects the replan."""
    if 0 <= map_age_s <= map_timeout_s:
        return True
    return bool(map_initialized) and 0 <= depth_receipt_age_s <= depth_timeout_s
