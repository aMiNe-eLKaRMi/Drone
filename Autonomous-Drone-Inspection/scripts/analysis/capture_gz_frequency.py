#!/usr/bin/env python3
"""Capture bounded, wall-clock-stamped Gazebo Transport topic frequencies."""
import argparse
import json
import os
import selectors
import signal
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path


def capture(topic, stream, duration, stop):
    command = ['gz', 'topic', '--frequency', '-t', topic]
    started = time.monotonic()
    process = None
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, bufsize=1, start_new_session=True)
        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        while not stop.is_set() and time.monotonic() - started < duration:
            if selector.select(timeout=.25):
                line = process.stdout.readline()
            else:
                line = ''
            if line:
                line = line.strip()
                # gz topic --frequency prints ten per-message interval lines
                # for each useful summary. Retain the rate/window summaries,
                # but omit the repetitive interval detail to keep the trace small.
                if not line or line.startswith('interval ['):
                    continue
                record = {'source': 'gazebo_transport_frequency', 'topic': topic,
                          'time_utc': datetime.now(timezone.utc).isoformat(),
                          'wall_ns': time.time_ns(), 'monotonic_ns': time.monotonic_ns(),
                          'raw': line}
                stream.write(json.dumps(record, separators=(',', ':')) + '\n')
                stream.flush()
            elif process.poll() is not None:
                break
        if process.poll() is None:
            process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--duration', type=float, default=900)
    parser.add_argument('--topics', nargs='+', default=['/rgbd_camera/points', '/clock'])
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error('--duration must be positive')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    args.output.with_suffix(args.output.suffix + '.pid').write_text(str(os.getpid()) + '\n')
    with args.output.open('a', encoding='utf-8', buffering=1) as stream:
        threads = [threading.Thread(target=capture, args=(topic, stream, args.duration, stop),
                                    name='gz-frequency-' + topic.rsplit('/', 1)[-1])
                   for topic in args.topics]
        for thread in threads:
            thread.start()
        deadline = time.monotonic() + args.duration
        while not stop.is_set() and time.monotonic() < deadline:
            time.sleep(.2)
        stop.set()
        for thread in threads:
            thread.join(timeout=5)
        stream.write(json.dumps({'source': 'capture_finished', 'time_utc': datetime.now(timezone.utc).isoformat(),
                                 'wall_ns': time.time_ns(), 'monotonic_ns': time.monotonic_ns()}) + '\n')


if __name__ == '__main__':
    main()
