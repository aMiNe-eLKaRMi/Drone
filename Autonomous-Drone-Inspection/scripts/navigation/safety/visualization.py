"""ROS visualization adapter; policy modules do not depend on ROS."""
import itertools
from collections import deque
import threading
from geometry_msgs.msg import Point, PoseStamped
from nav_msgs.msg import Path
from visualization_msgs.msg import Marker, MarkerArray
from rclpy.qos import QoSProfile, DurabilityPolicy
from .geofence import Geofence


class NavigationVisuals:
    def __init__(self, node, config):
        self.node, self.config = node, config
        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.markers = node.create_publisher(MarkerArray, '/navigation/geofence', qos)
        self.planned = node.create_publisher(Path, '/navigation/validated_path', qos)
        self.flown = node.create_publisher(Path, '/navigation/actual_path', 10)
        self.trail = deque(maxlen=2000)
        self._trail_lock = threading.Lock()
        self._trail_dirty = False
        self._trail_poses = {}
        node.create_timer(1., self.publish_trail)
        node.create_timer(1., self.publish_fence)
        self.publish_fence()

    def publish_fence(self):
        fence = Geofence(self.config['geofence'])
        array = MarkerArray()
        for index, (lo, hi, color) in enumerate(((fence.low, fence.high, (1., .2, .1)),
                                                (fence.safe_low, fence.safe_high, (.2, 1., .2)))):
            marker = Marker()
            marker.header.frame_id = 'odom'
            marker.header.stamp = self.node.get_clock().now().to_msg()
            marker.ns, marker.id = 'geofence', index
            marker.type, marker.action = Marker.LINE_LIST, Marker.ADD
            marker.pose.orientation.w = 1.
            marker.scale.x = .08
            marker.color.r, marker.color.g, marker.color.b = color
            marker.color.a = 1.
            corners = list(itertools.product(*zip(lo, hi)))
            for i, a in enumerate(corners):
                for b in corners[i+1:]:
                    if sum(x != y for x, y in zip(a, b)) == 1:
                        marker.points.extend([Point(x=float(p[0]), y=float(p[1]), z=float(p[2])) for p in (a, b)])
            array.markers.append(marker)
        self.markers.publish(array)

    def path(self, points):
        msg = Path()
        msg.header.frame_id = 'odom'
        msg.header.stamp = self.node.get_clock().now().to_msg()
        for p in points:
            pose = PoseStamped()
            pose.header = msg.header
            pose.pose.position.x, pose.pose.position.y, pose.pose.position.z = map(float, p)
            pose.pose.orientation.w = 1.
            msg.poses.append(pose)
        return msg

    def trail_path(self, points):
        """Path of the trail, building each PoseStamped only once (ISS-64).

        Rebuilding up to 2000 nested messages twice a second held the GIL
        longer and longer as a flight progressed.
        """
        known = self._trail_poses
        msg = self.path([p for p in points if p not in known])
        known.update(zip([p for p in points if p not in known], msg.poses))
        self._trail_poses = {p: known[p] for p in points}
        for pose in msg.poses:
            pose.header = msg.header
        msg.poses = [self._trail_poses[p] for p in points]
        return msg

    def publish_plan(self, points):
        self.planned.publish(self.path(points))

    def observe(self, position):
        # Called from the telemetry callback: never serialize/publish a growing
        # Path here. Keep reception constant-time and draw at a bounded 2 Hz.
        with self._trail_lock:
            if not self.trail or sum((a-b)**2 for a, b in zip(position, self.trail[-1])) > .04:
                self.trail.append(position)
                self._trail_dirty = True

    def publish_trail(self):
        with self._trail_lock:
            if not self._trail_dirty:
                return
            points = list(self.trail)
            self._trail_dirty = False
        self.flown.publish(self.trail_path(points))
