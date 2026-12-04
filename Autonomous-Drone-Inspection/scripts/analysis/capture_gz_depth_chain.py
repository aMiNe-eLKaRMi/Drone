#!/usr/bin/env python3
"""Record Gazebo-native depth-image acquisition and callback timing (headers only)."""
import argparse
import json
import signal
import threading
import time
from datetime import datetime, timezone
from pathlib import Path


def varint(data, offset):
    value = shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7f) << shift
        if byte < 0x80:
            return value, offset
        shift += 7
    raise ValueError('truncated protobuf varint')


def fields(data):
    offset = 0
    while offset < len(data):
        key, offset = varint(data, offset)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, offset = varint(data, offset)
        elif wire == 1:
            value, offset = data[offset:offset+8], offset+8
        elif wire == 2:
            size, offset = varint(data, offset)
            value, offset = data[offset:offset+size], offset+size
        elif wire == 5:
            value, offset = data[offset:offset+4], offset+4
        else:
            raise ValueError(f'unsupported protobuf wire type {wire}')
        yield number, wire, value


def parse_image(data):
    header = b''
    values = {}
    for number, wire, value in fields(data):
        if number == 1 and wire == 2:
            header = value
        elif number in (2, 3, 4, 6) and wire == 0:
            values[number] = int(value)
        elif number == 5 and wire == 2:
            values[5] = len(value)
    sec = nsec = 0
    for number, wire, value in fields(header):
        if number == 1 and wire == 2:
            for time_number, time_wire, time_value in fields(value):
                if time_wire == 0 and time_number == 1:
                    sec = int(time_value)
                elif time_wire == 0 and time_number == 2:
                    nsec = int(time_value)
    return {'acquisition_sec': sec, 'acquisition_nsec': nsec,
            'acquisition_stamp_s': sec+nsec*1e-9,
            'width': values.get(2, 0), 'height': values.get(3, 0),
            'step': values.get(4, 0), 'data_bytes': values.get(5, 0),
            'pixel_format': values.get(6, 0)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--topic', default='/rgbd_camera/depth_image')
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--duration', type=float, default=180)
    args = parser.parse_args()
    import gz.transport13 as gz_transport

    args.output.parent.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    previous = [None]
    count = [0]
    lock = threading.Lock()
    stream = args.output.open('a', encoding='utf-8', buffering=1)

    def callback(data, _info):
        wall_ns, mono_ns = time.time_ns(), time.monotonic_ns()
        image = parse_image(data)
        with lock:
            stream.write(json.dumps({
                'event': 'gazebo_depth_image', 'topic': args.topic, **image,
                'receipt_utc': datetime.fromtimestamp(wall_ns/1e9, timezone.utc).isoformat(),
                'receipt_wall_ns': wall_ns, 'receipt_monotonic_ns': mono_ns,
                'callback_gap_monotonic_s': None if previous[0] is None else (mono_ns-previous[0])/1e9,
            }, separators=(',', ':'))+'\n')
            previous[0] = mono_ns
            count[0] += 1

    node = gz_transport.Node()
    if not node.subscribe_raw(args.topic, callback, 'gz.msgs.Image', gz_transport.SubscribeOptions()):
        raise RuntimeError(f'Gazebo Transport subscription failed for {args.topic}')
    started = time.monotonic()
    try:
        while not stop.is_set() and time.monotonic()-started < args.duration:
            time.sleep(.1)
    finally:
        stream.write(json.dumps({'event': 'capture_finished', 'count': count[0],
                                 'time_utc': datetime.now(timezone.utc).isoformat()})+'\n')
        stream.close()


if __name__ == '__main__':
    main()
