#!/usr/bin/env python3
"""Replay a completed mission's sparse RGB-D captures through real YOLO.

Run in an isolated ROS_DOMAIN_ID, with ROS and the inspection workspace sourced.
No PX4/Gazebo nodes are launched or armed. Original recordings are read-only.
"""
import argparse
import json
import re
import signal
import subprocess
import time
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('run', type=Path)
args = parser.parse_args()
run = args.run
log = run/'replay_detection.log'
parameters = '/home/uas/inspection/src/uas_earthen_inspection/config/inspection_params.yaml'
executable = '/home/uas/ros2_ws/install/uas_earthen_inspection/lib/uas_earthen_inspection/detection_node.py'
with log.open('w') as output:
    detector = subprocess.Popen(['python3', executable, '--ros-args', '--params-file', parameters,
        '-p', 'detector_backend:=yolo', '-p', 'use_sim_time:=true', '--log-level', 'detection_node:=debug'],
        stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        deadline = time.monotonic()+45
        while 'Successfully loaded YOLOv11 model weights' not in log.read_text(errors='replace'):
            if detector.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError('Replay detector did not initialize')
            time.sleep(.2)
        # Allow discovery before the first recorded flight state arrives.
        time.sleep(2)
        with (run/'replay_transport.log').open('w') as transport:
            subprocess.run(['ros2', 'bag', 'play', str(run/'bag'), '--rate', '3', '--topics',
                '/clock', '/uas1/state', '/uas1/extended_state', '/uas1/local_position/pose',
                '/uas1/local_position/velocity_local',
                '/path_follower/status', '/inspection/captured_frame', '/inspection/captured_depth'],
                stdin=subprocess.DEVNULL, stdout=transport, stderr=subprocess.STDOUT,
                check=True, timeout=300)
        time.sleep(2)
    finally:
        detector.send_signal(signal.SIGINT)
        try:
            detector.wait(timeout=10)
        except subprocess.TimeoutExpired:
            detector.terminate()
            detector.wait(timeout=5)
text = log.read_text(errors='replace')
report = dict(valid_frames_inferred=len(re.findall(r'\[YOLO\] frame=\d+', text)),
              skipped=text.count('[INFERENCE SKIPPED]'),
              raw_detections=sum(map(int, re.findall(r'detections_raw=(\d+)', text))),
              errors=[line for line in text.splitlines() if 'Traceback' in line or 'AttributeError' in line],
              detector_exit_code=detector.returncode)
(run/'replay_validation.json').write_text(json.dumps(report, indent=2)+'\n')
print(json.dumps(report, indent=2))
# Rejected views are expected with the safety gate. Never require a particular
# historical image count or turn rejected frames into model negatives.
assert report['valid_frames_inferred']+report['skipped'] > 0 and not report['errors']
