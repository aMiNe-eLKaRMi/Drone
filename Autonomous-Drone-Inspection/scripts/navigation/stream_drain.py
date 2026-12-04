"""Service high-rate ROS streams without losing or replaying samples (ISS-64).

2 Dec 2026: path_follower used ~90 % of one core (one GIL). During a 0.48 s
stall, 14 of the Gazebo poses that the bridge had received every 20 ms were
overwritten in this node's 5-message DDS queue, so the synchronizer saw a
0.288 s hole that never existed at the source. A deeper queue alone replays a
backlog one message per executor cycle and lags. Here one callback takes
everything pending, in acquisition order. No freshness, ordering, skew or
interpolation gate changes: a real outage still delivers nothing.
"""
import struct
import sys
import time
import gc
import threading


def drained(subscription, first, limit=256):
    """Yield ``first`` then every message already queued on ``subscription``.

    Must run in the subscription's own mutually exclusive callback group.
    """
    yield first
    for _ in range(limit):
        with subscription.handle:
            taken = subscription.handle.take_message(subscription.msg_type, subscription.raw)
        if taken is None:
            return
        yield taken[0]


def mavlink_msgid(raw):
    """msgid of a serialized mavros_msgs/Mavlink, or None when unreadable.

    CDR little endian: 4-byte encapsulation, Header (int32, uint32, string),
    framing_status, magic, len, incompat, compat, seq, sysid, compid (uint8),
    then uint32 msgid aligned on 4 (offsets relative to the encapsulation end).
    Unreadable data returns None and the caller must decode it normally.
    """
    if len(raw) < 16 or raw[1] != 1:
        return None
    body = memoryview(raw)[4:]
    size, = struct.unpack_from('<I', body, 8)
    offset = 12+size+8
    offset += -offset % 4
    if offset+4 > len(body):
        return None
    return struct.unpack_from('<I', body, offset)[0]


class StallMonitor(threading.Thread):
    """Attribute interpreter stalls: GC, GIL (process CPU) or descheduling."""

    def __init__(self, log, threshold_s=.15, period_s=.01):
        super().__init__(name='stall_monitor', daemon=True)
        self.log, self.threshold, self.period = log, threshold_s, period_s
        self.stop_event = threading.Event()
        self._gc_started = None
        self.gc_total = 0.
        gc.callbacks.append(self._gc)

    def _gc(self, phase, info):
        now = time.monotonic()
        if phase == 'start':
            self._gc_started = now
        elif self._gc_started is not None:
            self.gc_total += now-self._gc_started

    def run(self):
        last, cpu, collected = time.monotonic(), time.process_time(), self.gc_total
        while not self.stop_event.wait(self.period):
            now, used, gc_now = time.monotonic(), time.process_time(), self.gc_total
            if now-last > self.threshold:
                me = threading.get_ident()
                where = sorted(f'{f.f_code.co_filename.rsplit("/", 1)[-1]}:{f.f_lineno}'
                               for ident, f in sys._current_frames().items() if ident != me)
                self.log('[STALL] wall=%.3fs process_cpu=%.3fs gc=%.3fs threads=%s' %
                         (now-last, used-cpu, gc_now-collected, ','.join(where)))
            last, cpu, collected = now, used, gc_now

    def close(self):
        self.stop_event.set()
        if self._gc in gc.callbacks:
            gc.callbacks.remove(self._gc)
