"""Explicit Gazebo ENU -> PX4 local ENU setpoint adapter for SITL.

The inspection world is fixed. PX4's estimator can reset/drift its local
origin; that must not move the map or falsely report physical camera motion.
"""
from copy import deepcopy
import math
import time
import threading


def yaw(q):
    return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))


def position(msg):
    return tuple(getattr(msg.pose.position,a) for a in 'xyz')


class SetpointKeepalive:
    """Repeat a recent validated command without rerunning navigation work.

    Wall-time expiry prevents the heartbeat from hiding a stalled controller.
    This wraps the raw MAVROS publisher, after physical/local frame conversion.
    """
    def __init__(self,publisher,node):
        self.publisher,self.node=publisher,node
        self.latest=None
        self.sent_at=0.
        self.lock=threading.Lock()

    def publish(self,command):
        with self.lock:
            self.latest=deepcopy(command)
            self.sent_at=time.monotonic()
            self.publisher.publish(command)

    def repeat(self):
        node=self.node
        if (node.landing or not node.state.armed or node.state.mode!='OFFBOARD' or
                (node.guard and node.guard.fallback_mode)):
            return
        if node.guard and getattr(getattr(node.guard,'recovery',None),'active',False):
            return
        now=time.monotonic()
        if now-node._local_pose_received>.2:
            return
        if node.guard and (node.guard.pose_time is None or now-node.guard.pose_time>.2):
            return
        with self.lock:
            if self.latest is None or not 0<=now-self.sent_at<=.2:
                return
            command=deepcopy(self.latest)
            command.header.stamp=node.get_clock().now().to_msg()
            self.publisher.publish(command)


def local_setpoint(desired, physical, estimated, trim=(0.,0.,0.), angle_delta=None):
    """Both position frames are ENU; align translation and physical heading."""
    result = deepcopy(desired)
    result.header.frame_id = 'map'
    angle = (math.remainder(yaw(estimated.pose.orientation)-yaw(physical.pose.orientation),2*math.pi)
             if angle_delta is None else math.remainder(angle_delta,2*math.pi))
    c, s = math.cos(angle), math.sin(angle)
    dx, dy, dz = (d-p+b for d,p,b in zip(position(desired),position(physical),trim))
    # The TF bridge already rotates odom into map. Apply that same rigid
    # transform to XY, not just to yaw; otherwise a yaw reset turns a lateral
    # error into a command along a different physical axis (orbiting).
    result.pose.position.x = estimated.pose.position.x+c*dx-s*dy
    result.pose.position.y = estimated.pose.position.y+s*dx+c*dy
    result.pose.position.z = estimated.pose.position.z+dz
    heading = yaw(desired.pose.orientation)+angle
    result.pose.orientation.x = result.pose.orientation.y = 0.
    result.pose.orientation.z,result.pose.orientation.w = math.sin(heading/2),math.cos(heading/2)
    return result


class NavigationSetpointPublisher:
    """One rigid transform for all mission/recovery/return commands per arm.

    Motion never updates this transform. A missing acquisition pair or an
    unannounced reset invokes the existing fallback, without attempting return
    through an invalid position frame.
    """
    def __init__(self,publisher,node):
        from frame_sync import FrameSynchronizer
        self.publisher,self.node = publisher,node
        self.sync = FrameSynchronizer(receipt_timeout=(node.environment_config or {})
            .get('navigation',{}).get('pose_timeout',2.))

    def observe(self, name, message):
        from frame_sync import stamp
        received=time.monotonic();sim_now=self.node._sim_seconds()
        accepted = self.sync.add(name,message,sim_now,received)
        if not accepted:
            import json
            info=dict(event='pose_rejected',source=name,acquisition_s=stamp(message),
                receipt_monotonic_s=received,receipt_sim_s=sim_now,
                acquisition_age_s=sim_now-stamp(message),rejections=dict(self.sync.rejections))
            self.node._frame_diagnostics_pub.publish(self.node._frame_diagnostics_type(data=json.dumps(info)))
            self.node.get_logger().warning('[FRAME_REJECT] '+str(self.sync.rejections),
                                           throttle_duration_sec=2.)
        return accepted

    def publish(self,desired):
        import json
        from frame_sync import FrameUnavailable,apply_transform,finite_pose
        node = self.node
        now = time.monotonic()
        sim_now = node._sim_seconds()
        try:
            if desired.header.frame_id != 'odom' or not finite_pose(desired):
                raise FrameUnavailable('invalid_physical_setpoint')
            transform, info = self.sync.current(sim_now,now)
            command = apply_transform(desired,transform)
        except FrameUnavailable as exc:
            reason = 'frame_sync_invalid: '+str(exc)
            node._frame_sync_invalid = reason
            diagnostic=self.sync.diagnostics(sim_now,now)
            diagnostic.update(event='frame_invalid',reason=reason,mode=node.state.mode,armed=node.state.armed)
            node._frame_diagnostics_pub.publish(node._frame_diagnostics_type(data=json.dumps(diagnostic)))
            node.get_logger().error('[FRAME_INVALID] '+reason,throttle_duration_sec=2.)
            if node.state.armed and node.guard and not node.guard.fallback_mode:
                node.guard.fail(reason,allow_return=False)
            return
        node._frame_sync_invalid = None
        command.header.stamp = node.get_clock().now().to_msg()
        recovery_active = bool(node.guard and getattr(node.guard.recovery,'active',False))
        info.update(event='setpoint_conversion',publication_sim_s=sim_now,
            publication_monotonic_s=now,target=position(desired),target_yaw=yaw(desired.pose.orientation),
            target_frame='odom',px4_target=position(command),px4_yaw=yaw(command.pose.orientation),
            px4_frame='map',mode=node.state.mode,armed=node.state.armed,
            frame_mode='synchronized_fixed_epoch',recovery_frame='synchronized_fixed_epoch' if recovery_active else None,
            home_feedback=getattr(getattr(node,'_home_approach',None),'phase',None))
        node._last_navigation_command = info
        node._frame_diagnostics_pub.publish(node._frame_diagnostics_type(data=json.dumps(info)))
        self.publisher.publish(command)
        node.get_logger().info('[COMMAND] '+json.dumps(info),throttle_duration_sec=2.)
