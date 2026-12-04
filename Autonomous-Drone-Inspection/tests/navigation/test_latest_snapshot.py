from queue import Queue

from safety.latest_snapshot import close_latest_queue, offer_latest


def test_pending_full_snapshot_is_replaced_with_newest():
    queue = Queue(maxsize=1)
    assert offer_latest(queue, ('old', 1.0)) is False
    assert offer_latest(queue, ('new', 2.0)) is True
    assert queue.get_nowait() == ('new', 2.0)


def test_close_wakes_worker_without_waiting_for_queue_space():
    queue = Queue(maxsize=1)
    queue.put_nowait(('pending', 1.0))
    assert close_latest_queue(queue, None) is True
    assert queue.get_nowait() is None
