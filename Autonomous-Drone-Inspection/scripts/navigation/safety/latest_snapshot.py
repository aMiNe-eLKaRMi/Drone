"""Bounded queue helpers for full, replaceable sensor-map snapshots."""
from queue import Empty, Full


def offer_latest(target_queue, item):
    """Offer a snapshot, replacing an older pending snapshot when necessary.

    This is appropriate only for topics whose messages represent complete
    snapshots. It is not suitable for deltas, events, or capture requests.
    Returns True when an older queued item was displaced.
    """
    try:
        target_queue.put_nowait(item)
        return False
    except Full:
        try:
            target_queue.get_nowait()
        except Empty:
            # The worker may have consumed the queued item between put/get.
            pass
        target_queue.put_nowait(item)
        return True


def close_latest_queue(target_queue, sentinel):
    """Wake a snapshot worker without blocking during shutdown."""
    try:
        target_queue.put_nowait(sentinel)
    except Full:
        try:
            target_queue.get_nowait()
        except Empty:
            pass
        try:
            target_queue.put_nowait(sentinel)
        except Full:
            # A concurrent consumer can only make more room; this branch is a
            # defensive guard for queue implementations with unusual behavior.
            return False
    return True
