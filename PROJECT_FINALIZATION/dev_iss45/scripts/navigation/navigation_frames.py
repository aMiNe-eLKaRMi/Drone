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


def gazebo_navigation_pose(transform, world_to_odom):
    """Map a Gazebo acquisition directly into navigation odom without retiming."""
    from geometry_msgs.msg import PoseStamped
    result=PoseStamped()
    result.header.stamp=deepcopy(transform.header.stamp)
    result.header.frame_id='odom'
    p=transform.transform.translation
    result.pose.position.x=p.x+world_to_odom[0]
    result.pose.position.y=p.y+world_to_odom[1]
    result.pose.position.z=p.z+world_to_odom[2]
    result.pose.orientation=deepcopy(transform.transform.rotation)
    return result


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
    """Convert every physical command with the latest synchronized pose pair.

    Both positions are interpolated to one acquisition instant. Thus vehicle
    motion cancels from p_PX4 - R*p_navigation; changes in the estimator's local
    origin are followed without mistaking vehicle motion for frame drift.
    Abrupt changes, stale data and unclassified resets still fail closed.
    """
    def __init__(self,publisher,node):
        from frame_sync import FrameSynchronizer
        self.publisher,self.node = publisher,node
        self._last_observation = {}
        config=getattr(node,'environment_config',None) or {}
        self.sync = FrameSynchronizer(position_yaw=0.,receipt_timeout=config
            .get('navigation',{}).get('pose_timeout',2.))

    def observe(self, name, message):
        from frame_sync import stamp
        received=time.monotonic();sim_now=self.node._sim_seconds()
        acquisition=stamp(message)
        previous=self._last_observation.get(name)
        callback_gap=None if previous is None else received-previous[0]
        acquisition_gap=None if previous is None else acquisition-previous[1]
        self._last_observation[name]=(received,acquisition)
        accepted = self.sync.add(name,message,sim_now,received)
        if callback_gap is not None and callback_gap > .10:
            self.node.get_logger().warning(
                '[FRAME_INPUT_GAP] stream=%s callback_gap=%.3fs acquisition_gap=%.3fs '
                'acquisition=%.6f sim_now=%.6f age=%.3fs accepted=%s' %
                (name,callback_gap,acquisition_gap,acquisition,sim_now,
                 sim_now-acquisition,accepted),throttle_duration_sec=1.)
        if not accepted:
            import json
            info=dict(event='pose_rejected',source=name,acquisition_s=acquisition,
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
            physical_target=desired
            approach=getattr(node,'_home_approach',None)
            if approach is not None and approach.phase in ('centering','descending'):
                sample=getattr(node,'_velocity_sample',None)
                if sample is None:
                    velocity=getattr(node,'_physical_velocity',(float('inf'),)*3)
                    velocity_received=getattr(node,'_velocity_received',0.)
                else:
                    velocity,velocity_received=sample()
                # Take the age timestamp after reading the sample. A concurrent
                # ROS velocity callback can otherwise update its receipt time
                # after `now` above and make a fresh sample appear future-dated.
                velocity_age=time.monotonic()-velocity_received
                if velocity_age < 0 or velocity_age > .2 or not all(math.isfinite(v) for v in velocity):
                    raise FrameUnavailable(
                        'home_velocity_stale_or_invalid:age=%.3fs phase=%s finite=%s' %
                        (velocity_age,approach.phase,all(math.isfinite(v) for v in velocity)))
                trim=tuple(max(-.05,min(.05,-.5*v)) for v in velocity)
                physical_target=deepcopy(desired)
                physical_target.pose.position.x += trim[0]
                physical_target.pose.position.y += trim[1]
                physical_target.pose.position.z += trim[2]
            command = apply_transform(physical_target,transform,info['heading_correction_rad'])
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
        recovery_active = bool(node.guard and getattr(getattr(node.guard,'recovery',None),'active',False))
        info.update(event='setpoint_conversion',publication_sim_s=sim_now,
            publication_monotonic_s=now,target=position(desired),target_yaw=yaw(desired.pose.orientation),
            target_frame='odom',px4_target=position(command),px4_yaw=yaw(command.pose.orientation),
            px4_frame='map',mode=node.state.mode,armed=node.state.armed,
            frame_mode='synchronized_dynamic_epoch',recovery_frame='synchronized_dynamic_epoch' if recovery_active else None,
            home_feedback=getattr(getattr(node,'_home_approach',None),'phase',None))
        node._last_navigation_command = info
        node._frame_diagnostics_pub.publish(node._frame_diagnostics_type(data=json.dumps(info)))
        self.publisher.publish(command)
        node.get_logger().info('[COMMAND] '+json.dumps(info),throttle_duration_sec=2.)
