#!/usr/bin/env python3
"""Explicit synthetic-hypothesis SITL relay; never used by normal missions.

Start a test mission with DETECTOR_OUTPUT_TOPIC=/inspection/test_detector_output,
then run this script in uas_sim before the first coverage capture. YOLO still
runs on the real RTX and images. Only TEST_* hypotheses are added to its output.
Two candidates exercise dedicated positive and negative confirmation flights.
"""
import copy
import argparse
import json
import time
from pathlib import Path
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from rclpy.qos import QoSProfile, DurabilityPolicy
from vision_msgs.msg import Detection2DArray, Detection2D, ObjectHypothesisWithPose
from sensor_msgs.msg import CameraInfo
from tf2_ros import Buffer, TransformListener
from rclpy.time import Time
from uas_earthen_inspection.inspection_geometry import rotate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    rclpy.init()
    node = Node('explicit_managed_sitl_test_relay')
    contexts, pending = {}, {}
    injected = False
    completed = False
    sent = set()
    publisher = node.create_publisher(Detection2DArray, '/inspection/detections', 10)
    buffer = Buffer()
    _listener = TransformListener(buffer,node)  # keeps the TF subscription alive
    calibration = None
    def camera_info(msg):
        nonlocal calibration
        calibration = msg
    node.create_subscription(CameraInfo,'/camera/color/camera_info',camera_info,10)
    def key(header):
        return header.stamp.sec*10**9+header.stamp.nanosec
    def flush():
        nonlocal injected
        for stamp,msg in list(pending.items()):
            if stamp not in contexts or stamp in sent:
                continue
            ctx = contexts.pop(stamp)
            pending.pop(stamp)
            output = copy.deepcopy(msg)
            labels = []
            u,v = 320.,240.
            if ctx['phase'] == 'initial' and not injected:
                # Same class/point twice must merge, not schedule two flights.
                labels = ['TEST_CONFIRMED', 'TEST_CONFIRMED', 'TEST_FALSE_POSITIVE']
                injected = True
            elif ctx['phase'] == 'revisit':
                registry = json.loads(args.report.read_text())
                target = next(a for a in registry['anomalies'] if a['id'] == ctx['anomaly_id'])
                if target['class_name'] == 'TEST_CONFIRMED':
                    labels = ['TEST_CONFIRMED']
                    transform = buffer.lookup_transform('odom',msg.header.frame_id,Time.from_msg(msg.header.stamp))
                    p,q = transform.transform.translation,transform.transform.rotation
                    flu = rotate([a-b for a,b in zip(target['world_position'],(p.x,p.y,p.z))],
                                 (-q.x,-q.y,-q.z,q.w))
                    if calibration is None or flu[0] <= 0:
                        raise RuntimeError('Test target projection unavailable')
                    u = calibration.k[2]-calibration.k[0]*flu[1]/flu[0]
                    v = calibration.k[5]-calibration.k[4]*flu[2]/flu[0]
            for label in labels:
                det = Detection2D()
                det.header = msg.header
                det.bbox.center.position.x, det.bbox.center.position.y = float(u),float(v)
                det.bbox.size_x = det.bbox.size_y = 80.
                result = ObjectHypothesisWithPose()
                result.hypothesis.class_id, result.hypothesis.score = label,.95
                det.results.append(result)
                output.detections.append(det)
            publisher.publish(output)
            sent.add(stamp)
            print('[EXPLICIT SYNTHETIC SITL TEST] '+json.dumps(dict(stamp=stamp,phase=ctx['phase'],
                anomaly_id=ctx.get('anomaly_id'), injected=labels, real_yolo_boxes=len(msg.detections))),flush=True)
    def context(msg):
        item = json.loads(msg.data)
        contexts[int(item['stamp'])] = item
        flush()
    def detection(msg):
        pending[key(msg.header)] = msg
        flush()
    def status(msg):
        nonlocal completed
        if msg.data in ('MISSION_COMPLETE','MISSION_INCOMPLETE','ABORT_LANDED'):
            completed = True
    node.create_subscription(String,'/inspection/frame_context',context,10)
    node.create_subscription(Detection2DArray,'/inspection/test_detector_output',detection,10)
    node.create_subscription(String,'/path_follower/status',status,
                             QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))
    try:
        deadline = time.monotonic()+480
        while not completed and time.monotonic() < deadline:
            rclpy.spin_once(node,timeout_sec=.1)
        if not injected or not completed:
            raise RuntimeError('Synthetic SITL test did not complete; inspect flight/relay logs')
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
