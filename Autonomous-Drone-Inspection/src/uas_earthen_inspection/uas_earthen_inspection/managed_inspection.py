"""Candidate/confirmation lifecycle added to the existing revisit generator.

One outstanding revisit is dispatched to the existing A* planner. Completion
is acknowledged only after the exposure's validity and detections are handled.
"""
import json
import math
import os
import tempfile
from pathlib import Path
import sys
import time
import cv2
import numpy as np
from geometry_msgs.msg import PoseArray, Pose, PoseStamped
from sensor_msgs.msg import Image
from std_msgs.msg import String
from rclpy.qos import QoSProfile, DurabilityPolicy, qos_profile_sensor_data
from rclpy.time import Time
from uas_earthen_inspection.anomaly_tracking import AnomalyRegistry
from uas_earthen_inspection.inspection_geometry import surface_normal, revisit_pose, confirmation_view, rotate, project_optical, revisit_candidates, first_safe_revisit
from uas_earthen_inspection.detection_utils import get_detection_score, get_detection_class


class ManagedInspection:
    def _init_managed(self):
        defaults = dict(explicit_capture_control=False, anomaly_output_dir=os.path.join(tempfile.gettempdir(), 'inspection_anomalies'),
                        duplicate_radius=.75, max_confirmation_attempts=3,
                        revisit_target_distance=2.5, revisit_max_distance=3.0, min_wall_distance=2.5, navigation_config='')
        for key, value in defaults.items():
            self.declare_parameter(key, value)
        self.managed = bool(self.get_parameter('explicit_capture_control').value)
        if not self.managed:
            return
        self._saved_report = None
        self.navigation_work = {}
        self.registry = AnomalyRegistry(float(self.get_parameter('duplicate_radius').value),
                                        int(self.get_parameter('max_confirmation_attempts').value))
        self.artifacts = Path(self.get_parameter('anomaly_output_dir').value)
        self.contexts, self.images, self.inference, self.pending = {}, {}, {}, {}
        self._captured_stamps, self._inferred_stamps = set(),set()
        self.requests, self.finished = set(), set()
        self.coverage_finished = False
        self.leg_available = False
        self.vehicle_position = (0., 0., 0.)
        self.revisit_distances = {}
        self.view_targets = {}
        self.active_goal = None
        self.nav_config, self.obstacles = None, None
        config_path = self.get_parameter('navigation_config').value
        if config_path:
            root = Path(os.environ.get('UAS_INSPECTION_ROOT', '/home/uas/inspection'))
            sys.path.insert(0, str(root/'scripts/navigation'))
            from safety.config import load_config
            from safety.obstacles import ObstacleMap, glb_boxes
            self.nav_config = load_config(config_path)
            source = Path(config_path).parent/'environment.glb'
            boxes = glb_boxes(source, self.nav_config['map_pose'], self.nav_config['world_to_odom'])
            self.obstacles = ObstacleMap(self.nav_config, boxes)
            self.facade_boxes = [b for b in boxes if b.name.startswith(('Facade_','Doublage_'))]
            self.scope_units = set(self.nav_config.get('mission',{}).get('apartment_refs') or [])
            self.scope_plan = Path(config_path).parent/'coverage_plan.json'
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.work_pub = self.create_publisher(String, '/inspection/work_status', latched)
        self.complete_pub = self.create_publisher(String, '/inspection/capture_complete', 10)
        self.revisit_context_pub = self.create_publisher(String, '/inspection/revisit_context', latched)
        self.create_subscription(String, '/inspection/navigation_work', self._navigation_work_cb, latched)
        self.create_subscription(String, '/inspection/frame_context', self._context_cb, 10)
        self.create_subscription(String, '/inspection/capture_request', self._request_cb, 10)
        self.create_subscription(String, '/inspection/capture_result', self._capture_result_cb, 10)
        self.create_subscription(String, '/inspection/inference_result', self._inference_cb, 10)
        self.create_subscription(Image, '/inspection/captured_frame', self._image_cb, 10)
        self.create_subscription(String, '/path_follower/status', self._managed_status, latched)
        self.create_subscription(String, '/planner/revisit_failed', self._planning_failed, 10)
        self.create_subscription(String, '/inspection/revisit_failed', self._execution_failed, 10)
        pose_topic = '/navigation/vehicle_pose' if (self.nav_config or {}).get('navigation',{}).get('ground_truth_navigation',False) else '/uas1/local_position/pose'
        self.create_subscription(PoseStamped, pose_topic, self._position_cb, qos_profile_sensor_data)
        self.create_timer(.1, self._managed_tick)
        self._publish_work()

    def _navigation_work_cb(self, msg):
        self.navigation_work = json.loads(msg.data)
        self.registry.navigation = self.navigation_work

    def _position_cb(self, msg):
        p = msg.pose.position
        self.vehicle_position = (p.x, p.y, p.z)

    def _request_cb(self, msg):
        key = json.loads(msg.data)['request_id']
        if key not in self.finished:
            self.requests.add(key)

    def _context_cb(self, msg):
        item = json.loads(msg.data)
        self._captured_stamps.add(int(item['stamp']))
        self.registry.frames_captured = len(self._captured_stamps)
        self.contexts[int(item['stamp'])] = item
        self._drain_managed()

    def _image_cb(self, msg):
        self.images[self._stamp_ns(msg.header)] = msg
        while len(self.images) > 30:
            self.images.pop(next(iter(self.images)))
        self._drain_managed()

    def _inference_cb(self, msg):
        item = json.loads(msg.data)
        if item['valid']:
            self._inferred_stamps.add(int(item['stamp']))
            self.registry.frames_valid = len(self._inferred_stamps)
        self.inference[int(item['stamp'])] = item
        self._drain_managed()

    def _capture_result_cb(self, msg):
        item = json.loads(msg.data)
        if not item['accepted'] and item['request_id'] not in self.finished:
            if item['phase'] == 'revisit':
                self._retry(item['anomaly_id'], 'move_back', item['reason'])
            self._finish_request(item, 'rejected', item['reason'])

    def _managed_status(self, msg):
        if msg.data in ('COVERAGE_DONE', 'REVISIT_LEG_DONE'):
            self.coverage_finished = True
            self.leg_available = True
        elif msg.data == 'REVISIT_ACTIVE':
            self.leg_available = False
            if self.registry.active:
                self.registry.anomalies[self.registry.active].status = 'REVISITING'
        self._publish_work()

    def _planning_failed(self, msg):
        goal = json.loads(msg.data)['goal']
        if self.registry.active and self.active_goal and math.dist(goal, self.active_goal) < .01:
            key = self.registry.active
            self._retry(key, 'recenter', 'no safe route to confirmation pose')
            self.leg_available = True
            self._publish_work()

    def _execution_failed(self, msg):
        item = json.loads(msg.data)
        if item['anomaly_id'] == self.registry.active:
            self._retry(item['anomaly_id'], 'move_back', item['reason'])
            # The follower's REVISIT_LEG_DONE event releases the next leg.
            self._publish_work()

    def _managed_detections(self, msg):
        self.pending[self._stamp_ns(msg.header)] = (msg, time.monotonic())
        self._drain_managed()

    def _drain_managed(self):
        for stamp, (msg, received) in list(self.pending.items()):
            context = self.contexts.get(stamp)
            inference = self.inference.get(stamp)
            if context is None or inference is None or stamp not in self.images:
                if time.monotonic()-received < 10:
                    continue
                self.get_logger().error('[TRACKING] Missing capture context/result/image; no negative confirmation inferred')
                if context:
                    if context['phase'] == 'revisit':
                        self._retry(context['anomaly_id'], 'recenter', 'missing capture metadata')
                    self._finish_request(context, 'rejected', 'missing capture metadata')
                self.pending.pop(stamp)
                continue
            self.pending.pop(stamp)
            if context['request_id'] in self.finished:
                continue
            if not inference['valid']:
                if context['phase'] == 'revisit':
                    self._retry(context['anomaly_id'], 'move_back', inference['reason'])
                self._finish_request(context, 'rejected', inference['reason'])
                continue
            rejected_before = self.registry.rejected_observations
            observations = self._observations(msg)
            rejected = self.registry.rejected_observations-rejected_before
            image = self.bridge.imgmsg_to_cv2(self.images[stamp], desired_encoding='bgr8')
            self.registry.raw_detections += max(inference.get('raw_boxes',0),len(msg.detections))
            if context['phase'] == 'revisit':
                self._confirm(context, observations, msg, image, rejected)
            else:
                for observation in observations:
                    a, merged = self.registry.observe(observation['class_name'], observation['target'],
                        observation['confidence'], stamp/1e9, observation['normal'])
                    self.get_logger().info(f'[TRACKING] {"Detection matched with" if merged else "New anomaly"} {a.id}; observations={a.observations}; status={a.status}')
                    if a.initial_image is None:
                        a.initial_image = self._save_image(a.id, 'initial', image, observations)
                # Invalid boxes are tracking rejections, not failed camera poses.
                # Preserve their count/evidence without retrying the whole facade
                # exposure forever or converting them into negative confirmations.
                if rejected:
                    self.get_logger().warning(f'[TRACKING] {rejected} observations rejected; '
                        'capture/inference completed, no anomaly verdict inferred for these boxes')
                self._finish_request(context, 'processed')
            self.processed_pub.publish(String(data=str(stamp)))
            self.contexts.pop(stamp, None)
            self.inference.pop(stamp, None)
            self.images.pop(stamp, None)
        self._publish_work()

    def _observations(self, msg):
        observations = []
        image = self.images.get(self._stamp_ns(msg.header))
        if (self.camera_info is None or image is None
                or (image.width, image.height) != (self.camera_info.width, self.camera_info.height)):
            self.registry.rejected_observations += len(msg.detections)
            self.get_logger().warning('[LOCALIZATION] RGB resolution does not match camera calibration')
            return observations
        for det in msg.detections:
            results = [(get_detection_score(r), get_detection_class(r)) for r in det.results]
            results = [(score, name) for score, name in results if score is not None and score >= self.confidence_threshold]
            if not results or self.camera_info is None:
                self.registry.rejected_observations += 1
                continue
            confidence, name = max(results)
            center = getattr(det.bbox.center, 'position', det.bbox.center)
            u, v, w, h = center.x, center.y, det.bbox.size_x, det.bbox.size_y
            iw, ih = self.camera_info.width, self.camera_info.height
            if (not all(math.isfinite(a) for a in (u,v,w,h)) or w <= 0 or h <= 0
                or u-w/2 < 0 or v-h/2 < 0 or u+w/2 > iw or v+h/2 > ih
                or w*h/(iw*ih) > self.max_bbox_area_ratio):
                self.registry.rejected_observations += 1
                continue
            depth = self._sample_depth_at(u, v, msg.header)
            result = self.camera_to_map_frame(*self.unproject_2d_to_3d(u,v,depth), msg.header) if depth else None
            if result is None:
                self.registry.rejected_observations += 1
                continue
            target, origin = result
            try:
                transform = self.tf_buffer.lookup_transform('odom', msg.header.frame_id, Time.from_msg(msg.header.stamp))
                q = transform.transform.rotation
                depth_msg = min(self.depth_frames, key=lambda d: abs(self._stamp_ns(d.header)-self._stamp_ns(msg.header)))
                array = self.bridge.imgmsg_to_cv2(depth_msg, desired_encoding='passthrough').astype(float)
                if depth_msg.encoding == '16UC1':
                    array /= 1000.
                normal = surface_normal(array,u,v,(self.fx,self.fy,self.cx,self.cy),
                                        (q.x,q.y,q.z,q.w),target,origin)
            except Exception as exc:
                self.get_logger().warning(f'[LOCALIZATION] Invalid surface: {exc}')
                normal = None
            if normal is None:
                self.registry.rejected_observations += 1
                self.get_logger().warning('[LOCALIZATION] Facade normal not observable; candidate not scheduled')
                continue
            observations.append(dict(class_name=name, confidence=confidence, target=target.tolist(),
                                     normal=normal.tolist(), bbox=(u,v,w,h)))
            self.get_logger().info(f'[LOCALIZATION] World position={tuple(target)} facade_normal={tuple(normal)}')
        return observations

    def _target_visible(self, a, header):
        try:
            t = self.tf_buffer.lookup_transform('odom', header.frame_id, Time.from_msg(header.stamp))
            q, p = t.transform.rotation, t.transform.translation
            # Optical TF frame: project the optical vector directly (the former
            # FLU projection rejected correctly framed targets).
            optical = rotate(np.asarray(a.world_position)-[p.x,p.y,p.z], (-q.x,-q.y,-q.z,q.w))
            pixel = project_optical(optical, (self.fx,self.fy,self.cx,self.cy))
            if pixel is None:
                return False
            u, v, expected = pixel
            iw, ih = self.camera_info.width, self.camera_info.height
            if not .2*iw <= u <= .8*iw or not .2*ih <= v <= .8*ih:
                return False
            depth = self._sample_depth_at(u,v,header)
            return depth is not None and abs(depth-expected) <= max(.4, expected*.15)
        except Exception:
            return False

    def _confirm(self, context, observations, msg, image, rejected=0):
        key = context['anomaly_id']
        a = self.registry.anomalies[key]
        if self._stamp_ns(msg.header)/1e9 <= a.last_seen:
            self._retry(key, 'recenter', 'confirmation exposure is not newer than initial observations')
            self._finish_request(context, 'retry', 'stale confirmation')
            return
        if not self._target_visible(a, msg.header):
            self._retry(key, 'recenter', 'target not central/visible at exposure')
            self._finish_request(context, 'retry', 'recenter')
            return
        matching = [o for o in observations if o['class_name'] == a.class_name
                    and math.dist(o['target'], a.world_position) <= self.registry.radius]
        match = max(matching, key=lambda o:o['confidence'], default=None)
        if match is None and (rejected or (not observations and msg.detections)):
            self._retry(key, 'recenter', 'detections could not be localized; not a valid negative')
            self._finish_request(context, 'retry', 'localization unavailable')
            return
        action = confirmation_view(match['bbox'],self.camera_info.width,self.camera_info.height) if match else 'accept'
        if action != 'accept':
            if action == 'recenter' and match:
                self.view_targets[key] = match['target']
            self._retry(key, action, 'confirmation framing')
            self._finish_request(context, 'retry', action)
            return
        a.revisit_image = self._save_image(key, 'revisit', image, observations)
        if match:
            self.registry.record_confirmation(key, match['target'], match['confidence'], self._stamp_ns(msg.header)/1e9)
        else:
            a.observations += 1
            a.last_seen = self._stamp_ns(msg.header)/1e9
        self.registry.resolve(key, valid=True, confidence=match['confidence'] if match else None)
        # Revisit images can also discover a different defect. Keep that work
        # instead of silently discarding every box except the requested target.
        for observation in observations:
            if observation is match:
                continue
            other, _ = self.registry.observe(observation['class_name'], observation['target'],
                observation['confidence'], self._stamp_ns(msg.header)/1e9, observation['normal'])
            if other.initial_image is None:
                other.initial_image = self._save_image(other.id, 'initial', image, observations)
        self.get_logger().info(f'[TRACKING] {key} {a.status}; confirmation_confidence={a.confirmation_confidence}')
        self._finish_request(context, 'confirmed' if match else 'false_positive')

    def _save_image(self, key, kind, image, observations):
        folder = self.artifacts/key
        folder.mkdir(parents=True, exist_ok=True)
        path = folder/f'{kind}.jpg'
        if not cv2.imwrite(str(path), image):
            raise OSError(f'Cannot save {path}')
        annotated = image.copy()
        for o in observations:
            u,v,w,h = o['bbox']
            cv2.rectangle(annotated,(int(u-w/2),int(v-h/2)),(int(u+w/2),int(v+h/2)),(0,255,0),2)
            cv2.putText(annotated,f'{o["class_name"]} {o["confidence"]:.2f}',(max(0,int(u-w/2)),max(15,int(v-h/2))),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,255,0),1)
        cv2.imwrite(str(folder/f'{kind}_annotated.jpg'), annotated)
        return str(path)

    def _retry(self, key, action, reason):
        distance = self.revisit_distances.get(key, float(self.get_parameter('revisit_target_distance').value))
        minimum = float(self.get_parameter('min_wall_distance').value)
        if action == 'move_back':
            distance += .5
        elif action == 'approach':
            distance = max(minimum, distance-.25)
        distance = min(distance,float(self.get_parameter('revisit_max_distance').value))
        self.revisit_distances[key] = distance
        a = self.registry.resolve(key, valid=False, reason=reason)
        self.get_logger().warning(f'[REVISIT] {key} {action}; state={a.status}; reason={reason}')

    def _finish_request(self, context, outcome, reason=''):
        key = context['request_id']
        self.finished.add(key)
        self.requests.discard(key)
        self._publish_work()
        self.complete_pub.publish(String(data=json.dumps(dict(request_id=key, outcome=outcome, reason=reason))))

    def _publish_work(self):
        if not getattr(self, 'managed', False):
            return
        self.registry.pending_captures = len(self.requests)
        report = self.registry.report()
        work = dict(self.registry.work(), initial_finished=self.coverage_finished, pending_captures=len(self.requests))
        self.work_pub.publish(String(data=json.dumps(work)))
        serialized = json.dumps(report, sort_keys=True)
        if serialized != self._saved_report:
            self.registry.save(self.artifacts)
            self._saved_report = serialized

    def _revisit_refusal(self, target):
        if not self.nav_config or not getattr(self, 'facade_boxes', None):
            return None
        from apartment_surfaces import revisit_scope_refusal
        zones = None
        if self.scope_units:
            try:
                zones = (json.loads(self.scope_plan.read_text()).get('apartment_surfaces') or {}).get('zones', [])
            except (OSError, ValueError):
                return 'secteur ciblé indisponible (plan de couverture illisible)'
        return revisit_scope_refusal(list(target), self.facade_boxes, zones, self.scope_units)

    def _managed_tick(self):
        self._drain_managed()
        if not self.coverage_finished or not self.leg_available or self.registry.active:
            return
        a = self.registry.schedule(self.vehicle_position)
        if a is None:
            return
        distance = self.revisit_distances.get(a.id, float(self.get_parameter('revisit_target_distance').value))
        distance = min(distance,float(self.get_parameter('revisit_max_distance').value))
        view_target = self.view_targets.get(a.id, a.world_position)
        refusal = self._revisit_refusal(view_target)
        if refusal:
            self.registry.refuse(a.id, refusal)
            self.get_logger().warning(f'[TRACKING] {a.id} not revisited: {refusal}')
            self._publish_work()
            return
        goal, yaw = revisit_pose(view_target, a.normal, distance, float(self.get_parameter('min_wall_distance').value))
        view = dict(angle_deg=0., camera_distance_m=distance, height_offset_m=0.)
        if self.nav_config:
            # Phase 10: frontal view first, then oblique/lateral, farther and
            # higher/lower views. Every candidate passes the unchanged
            # waypoint validation WITHOUT automatic correction, so the view
            # that is checked (clearance, line of sight) is the one flown.
            from safety.validation import validate_waypoint
            def validate(point):
                result = validate_waypoint(*point,self.nav_config,self.obstacles,target=view_target,allow_correction=False)
                return result.point is not None, result.reason
            candidates = revisit_candidates(view_target, a.normal, distance,
                float(self.get_parameter('min_wall_distance').value),
                float(self.get_parameter('revisit_max_distance').value))
            frontal = goal
            goal, yaw, view, tried, reasons = first_safe_revisit(candidates, validate)
            if goal is None:
                # Previous behaviour kept as last resort: frontal goal with the
                # validator's own local correction (same checks, same margins).
                result = validate_waypoint(*frontal,self.nav_config,self.obstacles,target=view_target)
                if result.point is not None:
                    goal = result.point
                    yaw = math.atan2(view_target[1]-goal[1],view_target[0]-goal[0])
                    view = dict(angle_deg=0., camera_distance_m=distance, height_offset_m=0., corrected=True)
            if goal is None:
                summary = ', '.join(f'{k}×{v}' for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]))
                refusal = (f'aucun point de vue sûr parmi {tried} positions (face, obliques ±50°, '
                           f'distances jusqu’à {candidates[-1][2]["camera_distance_m"]:.1f} m, hauteur ±0,6 m) : {summary}'
                           if candidates else 'aucune position candidate')
                self.registry.refuse(a.id, refusal)
                self.get_logger().warning(f'[TRACKING] {a.id} not revisited: {refusal}')
                self._publish_work()
                return
            if view['angle_deg'] or view['height_offset_m'] or view['camera_distance_m'] != distance:
                self.get_logger().info(f'[REVISIT] {a.id}: alternative safe view {view} (candidate {tried}/{len(candidates)})')
        self.active_goal = goal
        self.leg_available = False
        self.revisit_context_pub.publish(String(data=json.dumps(dict(anomaly_id=a.id, goal=goal,target=view_target,view=view))))
        pair = PoseArray()
        pair.header.frame_id = 'odom'
        pair.header.stamp = self.get_clock().now().to_msg()
        pose, target = Pose(), Pose()
        pose.position.x,pose.position.y,pose.position.z = goal
        pose.orientation.z,pose.orientation.w = math.sin(yaw/2),math.cos(yaw/2)
        target.position.x,target.position.y,target.position.z = map(float,view_target)
        target.orientation.w = 1.
        pair.poses = [pose,target]
        self.pairs_pub.publish(pair)
        self.get_logger().info(f'[REVISIT] Moving toward {a.id}; camera distance={distance:.2f} m; goal={goal}')
        self._publish_work()
