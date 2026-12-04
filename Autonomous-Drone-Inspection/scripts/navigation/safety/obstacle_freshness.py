"""Freshness policy for a change-published obstacle map and its depth source."""
import math


DEPTH_SOURCE_RECEIPT_TIMEOUT_S = 2.5
# Saada point clouds arrive at about 1 Hz and were measured up to 1.212 s old
# under the normal render/bridge pipeline. Keep 38 ms of margin over that
# measured maximum and remain well inside the 2.5 s receipt watchdog.
DEPTH_ACQUISITION_MAX_AGE_S = 1.25


def acquisition_stamp_is_fresh(age_s, max_age_s=DEPTH_ACQUISITION_MAX_AGE_S):
    return (age_s is not None and math.isfinite(age_s) and
            -.1 <= age_s <= max_age_s)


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
