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
    def __init__(self,publisher,node):
        self.publisher,self.node = publisher,node
        self.previous_time = None
        self.frame_reference = None
        self.frame_drift = [0.,0.,0.]

    def publish(self,desired):
        node,now = self.node,time.monotonic()
        if node.pose is None or node._local_pose is None:
            return
        if now-node._local_pose_received > 2.:
            if node.state.armed:
                node.guard.fail('PX4 estimator pose stale: cannot convert physical-world setpoint')
            return
        values = (*position(desired),*position(node.pose),*position(node._local_pose))
        if not all(math.isfinite(v) for v in values):
            node.guard.fail('Nonfinite pose during physical-to-PX4 frame conversion')
            return
        simulated = node._sim_seconds() if hasattr(node,'_sim_seconds') else now
        dt = min(.1,max(0.,simulated-self.previous_time)) if self.previous_time is not None else 0.
        self.previous_time = simulated
        # Acquire the rigid frame transform at rest, then retain it while armed.
        # Recomputing estimated-physical every cycle cancels PX4 position
        # feedback: estimator motion on the pad moves the target upwards too.
        # In flight, compensate only the measured discrepancy at bounded slew.
        if self.frame_reference is None or not node.state.armed:
            self.frame_reference = (deepcopy(node.pose),deepcopy(node._local_pose))
        physical_reference,estimated_reference = self.frame_reference
        # A frozen transform alone leaves physical altitude biased when the
        # EKF drifts (Saada logs: trim saturated at +0.5 m). Track the MEASURED
        # frame discrepancy with a bounded slew, not a bounded error integral.
        # Never adapt while on the launch pad: the original fast target chase
        # occurred there. A step/reset cannot instantly move the command.
        # Do not adapt the frame transform while takeoff is still trying to
        # settle. The previous altitude-based gate started slewing the target
        # during ascent, so PX4's target moved as the vehicle approached it.
        # Rebase only after the takeoff gate has confirmed a stable pose.
        airborne = not getattr(node,'taking_off',True)
        if node.state.armed and airborne:
            current_reference = local_setpoint(physical_reference,node.pose,node._local_pose)
            observed = [a-b for a,b in zip(position(current_reference),position(estimated_reference))]
            for i,value in enumerate(observed):
                self.frame_drift[i] += max(-.1*dt,min(.1*dt,value-self.frame_drift[i]))
        elif not node.state.armed:
            self.frame_drift = [0.,0.,0.]
        recovery_active = bool(node.guard and
                               getattr(getattr(node.guard,'recovery',None),'active',False))
        live_transform = recovery_active or not getattr(node,'taking_off',True)
        frame_yaw = math.remainder(yaw(estimated_reference.pose.orientation)-
                                   yaw(physical_reference.pose.orientation),2*math.pi)
        if live_transform:
            # Mission and geofence positions are physical odom coordinates.
            # A lagging bounded correction made PX4 settle near its local
            # setpoint while the vehicle remained far from its physical goal
            # (Saada 2026-11-08: 0.09 m local error vs 0.68 m odom error).
            # Rebase airborne targets on the paired current odom/PX4 poses so
            # the command preserves the physical target displacement. Keep
            # bounded slew during takeoff to avoid following estimator resets.
            command = local_setpoint(desired,node.pose,node._local_pose,angle_delta=frame_yaw)
        else:
            command = local_setpoint(desired,physical_reference,estimated_reference)
            for axis,drift in zip('xyz',self.frame_drift):
                setattr(command.pose.position,axis,getattr(command.pose.position,axis)+drift)
        approach=getattr(node,'_home_approach',None)
        if approach is not None and approach.phase in ('centering','descending'):
            # Keep the physical H fixed throughout descent. A slowly slewed
            # translation lagged by >0.4 m during the recorded return. At H,
            # use the measured ENU transform and physical velocity braking;
            # the launch adapter and all en-route collision checks are retained.
            velocity=getattr(node,'_physical_velocity',(float('inf'),)*3)
            if now-node._local_pose_received>=.5 or now-node._velocity_received>=.5 or not all(math.isfinite(v) for v in velocity):
                node.guard.fail('home_approach_velocity_stale_or_invalid')
                return
            brake=tuple(max(-.05,min(.05,-.5*v)) for v in velocity)
            command=local_setpoint(desired,node.pose,node._local_pose,brake,angle_delta=frame_yaw)
        # Expose both sides of the conversion in recovery diagnostics.
        node._last_navigation_command = dict(target=position(desired),target_frame=desired.header.frame_id,
            px4_target=position(command),px4_frame=command.header.frame_id,
            frame_drift=tuple(self.frame_drift),home_feedback=approach.phase if approach else None,
            frame_mode='live_physical_to_px4' if live_transform else 'takeoff_bounded_slew',
            recovery_frame='live_physical_to_px4' if recovery_active else None)
        self.publisher.publish(command)
        node.get_logger().info(f'[COMMAND] odom_target={tuple(round(v,3) for v in position(desired))} '
            f'odom_yaw={yaw(desired.pose.orientation):.4f} '
            f'px4_enu_target={tuple(round(v,3) for v in position(command))} '
            f'px4_enu_yaw={yaw(command.pose.orientation):.4f}',throttle_duration_sec=2.)
        delta = tuple(round(a-b,3) for a,b in zip(position(estimated_reference),position(physical_reference)))
        node.get_logger().info(f'[FRAME] locked inspection ENU -> PX4 local ENU offset={delta} '
                               f'yaw_delta_deg={math.degrees(math.remainder(yaw(estimated_reference.pose.orientation)-yaw(physical_reference.pose.orientation),2*math.pi)):.2f} '
                               f'measured_drift_correction={tuple(round(v,3) for v in self.frame_drift)}',throttle_duration_sec=10.)
