#!/usr/bin/env python3
"""Capture Gazebo-native PointCloudPacked stamps and callback arrivals."""
from __future__ import annotations

import argparse
import json
import signal
import threading
import time
from datetime import datetime, timezone
from pathlib import Path


def _varint(data: bytes, offset: int) -> tuple[int, int]:
    value = shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7f) << shift
        if byte < 0x80:
            return value, offset
        shift += 7
        if shift >= 70:
            break
    raise ValueError('truncated or oversized protobuf varint')


def _fields(data: bytes):
    offset = 0
    while offset < len(data):
        key, offset = _varint(data, offset)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, offset = _varint(data, offset)
        elif wire == 1:
            value = data[offset:offset + 8]
            offset += 8
        elif wire == 2:
            size, offset = _varint(data, offset)
            start, end = offset, offset + size
            if end > len(data):
                raise ValueError('truncated protobuf length-delimited field')
            value, offset = (start, end), end
        elif wire == 5:
            value = data[offset:offset + 4]
            offset += 4
        else:
            raise ValueError(f'unsupported protobuf wire type {wire}')
        if offset > len(data):
            raise ValueError('truncated protobuf field')
        yield number, wire, value


def parse_pointcloud_packed(data: bytes) -> dict:
    """Read only the small PointCloudPacked header; skip its large data field."""
    fields = {}
    header = b''
    for number, wire, value in _fields(data):
        if number == 1 and wire == 2:
            start, end = value
            header = data[start:end]
        elif number in (3, 4, 6, 7) and wire == 0:
            fields[number] = int(value)
        elif number == 8 and wire == 2:
            start, end = value
            fields[8] = end - start
    sec = nsec = 0
    for number, wire, value in _fields(header):
        if number == 1 and wire == 2:
            start, end = value
            stamp_data = header[start:end]
            for time_number, time_wire, time_value in _fields(stamp_data):
                if time_wire != 2:
                    if time_number == 1:
                        sec = int(time_value)
                    elif time_number == 2:
                        nsec = int(time_value)
    return {'acquisition_sec': sec, 'acquisition_nsec': nsec,
            'acquisition_stamp_s': sec + nsec * 1e-9,
            'height': fields.get(3, 0), 'width': fields.get(4, 0),
            'point_step': fields.get(6, 0), 'row_step': fields.get(7, 0),
            'data_bytes': fields.get(8, 0)}


def point_record(data: bytes, receipt_wall_ns: int, receipt_monotonic_ns: int,
                 previous_monotonic_ns: int | None) -> dict:
    cloud = parse_pointcloud_packed(data)
    return {
        'event': 'gazebo_points_callback', 'topic': '/rgbd_camera/points',
        **cloud,
        'receipt_utc': datetime.fromtimestamp(receipt_wall_ns / 1e9, timezone.utc).isoformat(),
        'receipt_wall_ns': receipt_wall_ns, 'receipt_monotonic_ns': receipt_monotonic_ns,
        'callback_gap_monotonic_s': (None if previous_monotonic_ns is None else
                                     (receipt_monotonic_ns - previous_monotonic_ns) / 1e9),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--topic', default='/rgbd_camera/points')
    parser.add_argument('--duration', type=float, default=900)
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error('--duration must be positive')

    import gz.transport13 as gz_transport
    args.output.parent.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    stream = args.output.open('a', encoding='utf-8', buffering=1)
    lock = threading.Lock()
    previous = [None]
    count = [0]

    def write(payload):
        stream.write(json.dumps(payload, separators=(',', ':')) + '\n')

    write({'event': 'capture_started', 'topic': args.topic,
           'started_utc': datetime.now(timezone.utc).isoformat(),
           'started_wall_ns': time.time_ns(), 'started_monotonic_ns': time.monotonic_ns(),
           'duration_s': args.duration, 'payload_recorded': False})

    def callback(data, _message_info):
        wall_ns = time.time_ns()
        mono_ns = time.monotonic_ns()
        with lock:
            write(point_record(data, wall_ns, mono_ns, previous[0]))
            previous[0] = mono_ns
            count[0] += 1

    node = gz_transport.Node()
    subscribed = node.subscribe_raw(args.topic, callback, 'gz.msgs.PointCloudPacked',
                                    gz_transport.SubscribeOptions())
    if not subscribed:
        raise RuntimeError(f'Gazebo Transport subscription failed for {args.topic}')
    deadline = time.monotonic() + args.duration
    try:
        while not stop.is_set() and time.monotonic() < deadline:
            time.sleep(.1)
    finally:
        with lock:
            write({'event': 'capture_finished', 'points_received': count[0],
                   'finished_utc': datetime.now(timezone.utc).isoformat(),
                   'finished_wall_ns': time.time_ns(), 'finished_monotonic_ns': time.monotonic_ns()})
        stream.close()


if __name__ == '__main__':
    main()
