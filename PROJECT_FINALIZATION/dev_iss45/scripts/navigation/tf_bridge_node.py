#!/usr/bin/env python3
"""
tf_bridge_node.py
Minimal TF bridge for the PX4/Gazebo inspection stack (no URDF required).

Problem it solves:
    The Gazebo depth bridge publishes /points with the sensor SDF frame name
    ('x500_depth_0/rgbd_camera_link/rgbd_camera'). No robot_state_publisher /
    URDF exists in this stack, so nobody publishes odom->base_link or any
    camera-frame transform. octomap_server's message filter therefore drops
    every cloud ("queue is full") and A* plans against an empty obstacle set.

What it publishes:
    odom -> base_link                                dynamic, from MAVROS pose
    base_link -> depth_camera                        static, SDF joint offset

    `depth_camera` is the SDF/body-axis camera link. `sensor_frame` is the
    optical frame named by CameraInfo and used by depth_image_to_points:
    x right, y down, z forward. Its fixed rotation converts those optical
    axes into base_link (x forward, y left, z up).

Timing note:
    Gazebo publishes /clock and all ROS nodes consume it through use_sim_time.
    Dynamic transforms therefore use this node's simulation clock directly.
"""

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from geometry_msgs.msg import PoseStamped, TransformStamped, TwistStamped
import math
from copy import deepcopy
from sensor_msgs.msg import PointCloud2
from tf2_msgs.msg import TFMessage
from tf2_ros import TransformBroadcaster, StaticTransformBroadcaster
from safety.config import node_config
from frame_sync import FrameSynchronizer,FrameUnavailable,stamp,finite_pose
from mavros_msgs.msg import State
import time


# Rotation of camera optical coordinates into the vehicle body convention.
# optical +x (right) -> body -y; optical +y (down) -> body -z;
# optical +z (forward) -> body +x.
OPTICAL_TO_BODY_QUATERNION = (-0.5, 0.5, -0.5, 0.5)


class TfBridge(Node):

    def __init__(self):
        super().__init__('tf_bridge')
        config = node_config(self)
        self.truth_navigation = bool(config and config['navigation'].get('ground_truth_navigation',False))
        # ISS-43 (30 Nov 2026): ground truth may drive the camera/base TF only
        # in the stable (ground-truth) profile. In the sensor profile the TF,
        # hence exposure poses, defect localisation and the OctoMap, follow
        # the PX4 EKF2 estimate like on a real vehicle; ground truth stays an
        # independent evaluation reference recorded in the bag.
        self.world_offset = tuple(config['world_to_odom']) if (config and self.truth_navigation) else None
        self._previous_truth = None
        self._truth_velocity = [0.]*6
        self._estimated_pose = None
        self.frame_sync = FrameSynchronizer(position_yaw=0.)
        self.create_subscription(State,'/uas1/state',lambda msg:self.frame_sync.set_armed(msg.armed),10)
        self.navigation_pose_pub = self.create_publisher(PoseStamped,'/navigation/vehicle_pose',10)
        self.navigation_velocity_pub = self.create_publisher(TwistStamped,'/navigation/vehicle_velocity',10)
        self.declare_parameter('model_name', 'x500_depth_0')
        self.declare_parameter('pose_topic', '/uas1/local_position/pose')
        self.declare_parameter('odom_frame', 'odom')
        self.declare_parameter('base_frame', 'base_link')
        self.declare_parameter('camera_frame', 'depth_camera')
        self.declare_parameter(
            'sensor_frame', 'x500_depth_0/rgbd_camera_link/rgbd_camera'
        )
        self.declare_parameter('cam_x', 0.12)
        self.declare_parameter('cam_y', 0.03)
        self.declare_parameter('cam_z', 0.242)
        # The RGB-D sensor is offset from rgbd_camera_link in model.sdf.
        self.declare_parameter('sensor_x', 0.13233)
        self.declare_parameter('sensor_y', 0.0)
        self.declare_parameter('sensor_z', 0.26078)

        self.tf_broadcaster = TransformBroadcaster(self)
        self.static_broadcaster = StaticTransformBroadcaster(self)

        # Publish the complete fixed chain as one latched TFMessage.
        base = self.get_parameter('base_frame').value
        camera_frame = self.get_parameter('camera_frame').value
        self.static_transforms = [
            self._make_static(base, camera_frame,
                              self.get_parameter('cam_x').value,
                              self.get_parameter('cam_y').value,
                              self.get_parameter('cam_z').value),
        ]
        sensor_frame = self.get_parameter('sensor_frame').value
        if sensor_frame and sensor_frame != camera_frame:
            self.static_transforms.append(
                self._make_static(
                    base,
                    sensor_frame,
                    self.get_parameter('sensor_x').value,
                    self.get_parameter('sensor_y').value,
                    self.get_parameter('sensor_z').value,
                    OPTICAL_TO_BODY_QUATERNION,
                )
            )
        # Alias MAVROS 'map' frame as 'odom' (navigation world frame) — the stack
        # treats them as identical. Publish identity so lookups on either succeed.
        if not self.truth_navigation:
            self.static_transforms.append(self._make_static('map', 'odom', 0, 0, 0))
        self.static_broadcaster.sendTransform(self.static_transforms)
        # Re-latch periodically as protection for late subscribers.
        self.create_timer(
            5.0, lambda: self.static_broadcaster.sendTransform(self.static_transforms)
        )

        qos_be = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(
            PoseStamped, self.get_parameter('pose_topic').value, self._pose_cb, qos_be
        )
        if self.world_offset is not None:
            self.create_subscription(TFMessage, '/gazebo/dynamic_pose', self._ground_truth_cb, qos_be)
            self.get_logger().info('[NAV] Camera mapping uses Gazebo ground truth + fixed world_to_odom; PX4 still controls flight')
        self.get_logger().info(
            f'TfBridge ready: {self.get_parameter("odom_frame").value}->{base} '
            f'(dynamic, sim-time aligned) + static chain to '
            f'{self.get_parameter("camera_frame").value}'
        )

    def _make_static(self, parent: str, child: str, x: float, y: float, z: float,
                     rotation=(0.0, 0.0, 0.0, 1.0)) -> TransformStamped:
        t = TransformStamped()
        t.header.frame_id = parent
        t.child_frame_id = child
        t.transform.translation.x = float(x)
        t.transform.translation.y = float(y)
        t.transform.translation.z = float(z)
        (t.transform.rotation.x, t.transform.rotation.y,
         t.transform.rotation.z, t.transform.rotation.w) = map(float, rotation)
        return t

    def _pose_cb(self, msg: PoseStamped):
        if self.truth_navigation:
            if not self.frame_sync.add('px4',msg,self.get_clock().now().nanoseconds/1e9,time.monotonic()):
                return
        self._estimated_pose = msg
        if self.world_offset is not None:
            return
        t = TransformStamped()
        t.header.stamp = msg.header.stamp
        t.header.frame_id = self.get_parameter('odom_frame').value
        t.child_frame_id = self.get_parameter('base_frame').value
        t.transform.translation.x = msg.pose.position.x
        t.transform.translation.y = msg.pose.position.y
        t.transform.translation.z = msg.pose.position.z
        t.transform.rotation = msg.pose.orientation
        self.tf_broadcaster.sendTransform(t)

    def _ground_truth_cb(self, msg: TFMessage):
        model = self.get_parameter('model_name').value
        for source in msg.transforms:
            if source.child_frame_id != model:
                continue
            t = TransformStamped()
            t.header.stamp = source.header.stamp
            # Acquisition must survive the native Pose_V bridge. Never stamp
            # a delayed measurement with the current receipt/publication time.
            if t.header.stamp.sec == 0 and t.header.stamp.nanosec == 0:
                self.get_logger().error('[FRAME_REJECT] Gazebo acquisition stamp absent',throttle_duration_sec=2.)
                return
            t.header.frame_id = self.get_parameter('odom_frame').value
            t.child_frame_id = self.get_parameter('base_frame').value
            q = source.transform.rotation
            # x500_base/model.sdf places base_link 0.24 m above the model
            # origin. Rotate that offset with the vehicle, including in flight.
            dz = (2*(q.x*q.z+q.w*q.y), 2*(q.y*q.z-q.w*q.x), 1-2*(q.x*q.x+q.y*q.y))
            p = source.transform.translation
            t.transform.translation.x = p.x+self.world_offset[0]+.24*dz[0]
            t.transform.translation.y = p.y+self.world_offset[1]+.24*dz[1]
            t.transform.translation.z = p.z+self.world_offset[2]+.24*dz[2]
            t.transform.rotation = q
            self.tf_broadcaster.sendTransform(t)
            if getattr(self,'truth_navigation',False) is True:
                physical = PoseStamped()
                physical.header = deepcopy(t.header)
                physical.pose.position.x,physical.pose.position.y,physical.pose.position.z = (
                    p.x+self.world_offset[0],p.y+self.world_offset[1],p.z+self.world_offset[2])
                physical.pose.orientation = deepcopy(q)
                if not self.frame_sync.add('physical',physical,self.get_clock().now().nanoseconds/1e9,time.monotonic()):
                    return
                self.navigation_pose_pub.publish(physical)
                ns = t.header.stamp.sec*10**9+t.header.stamp.nanosec
                if self._previous_truth:
                    previous_ns,previous = self._previous_truth
                    dt = (ns-previous_ns)/1e9
                    if 0 < dt <= 1.:
                        a,b = previous.pose.position,physical.pose.position
                        linear = [(getattr(b,k)-getattr(a,k))/dt for k in 'xyz']
                        old = previous.pose.orientation
                        # q_current * inverse(q_previous), shortest rotation.
                        v = [old.w*q.x-q.w*old.x-q.y*old.z+q.z*old.y,
                             old.w*q.y-q.w*old.y-q.z*old.x+q.x*old.z,
                             old.w*q.z-q.w*old.z-q.x*old.y+q.y*old.x]
                        w = q.w*old.w+q.x*old.x+q.y*old.y+q.z*old.z
                        if w < 0:
                            v,w = [-x for x in v],-w
                        norm = math.sqrt(sum(x*x for x in v))
                        angular = [x/norm*2*math.atan2(norm,w)/dt for x in v] if norm > 1e-9 else [0.,0.,0.]
                        self._truth_velocity = [.8*a+.2*b for a,b in zip(self._truth_velocity,linear+angular)]
                        velocity = TwistStamped()
                        velocity.header = deepcopy(t.header)
                        for vector,values in ((velocity.twist.linear,self._truth_velocity[:3]),
                                              (velocity.twist.angular,self._truth_velocity[3:])):
                            vector.x,vector.y,vector.z = values
                        self.navigation_velocity_pub.publish(velocity)
                self._previous_truth = (ns,physical)
                try:
                    transform, info = self.frame_sync.current(self.get_clock().now().nanoseconds/1e9,time.monotonic())
                except FrameUnavailable as exc:
                    self.get_logger().warning('[FRAME_TF_INVALID] '+str(exc),throttle_duration_sec=2.)
                else:
                    tx,ty,tz,angle = transform
                    edge = TransformStamped()
                    edge.header = deepcopy(t.header)
                    edge.header.frame_id,edge.child_frame_id = 'map','odom'
                    edge.transform.translation.x,edge.transform.translation.y,edge.transform.translation.z = tx,ty,tz
                    edge.transform.rotation.z,edge.transform.rotation.w = math.sin(angle/2),math.cos(angle/2)
                    self.tf_broadcaster.sendTransform(edge)
            break


def main():
    rclpy.init()
    node = TfBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
