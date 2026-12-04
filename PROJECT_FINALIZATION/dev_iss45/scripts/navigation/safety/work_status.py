"""Separate flight-work failures from terminal anomaly-review outcomes."""


def navigation_failure_reason(failed_captures, work_status=None):
    """Return a flight blocker only for failed navigation/capture waypoints.

    ``work_status.unresolved`` is the anomaly registry's terminal YOLO state.
    It remains visible in results, but is not a flight-safety failure.
    """
    del work_status
    count = len(failed_captures or ())
    return f'work_blocked_after_retries: failed_waypoints={count}' if count else None
