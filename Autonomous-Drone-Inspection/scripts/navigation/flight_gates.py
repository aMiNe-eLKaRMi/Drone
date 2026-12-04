"""Physical launch gate; crossing the requested height alone is insufficient."""
import math


def settled_launch(pose,target,speed,velocity_age,armed,mode):
    if pose is None or not armed or mode!='OFFBOARD':
        return False
    p=pose.pose.position
    return (math.dist((p.x,p.y,p.z),target)<.3 and math.isfinite(speed) and
            speed<.25 and 0<=velocity_age<2.)


def home_landing(pose,config):
    """Measure against the real world H, removing the odom translation once."""
    home=config['drone_home']
    p=pose.pose.position
    world=[v-d for v,d in zip((p.x,p.y,p.z),config['world_to_odom'])]
    horizontal=math.dist(world[:2],home['pad_center_world_m'][:2])
    # x500 base_link is .24 m above model origin; skids are .227 m below it.
    expected_z=home['collision_surface_world_z']-(.24-home['skid_offset_m'])
    vertical=abs(world[2]-expected_z)
    status='outside_H' if horizontal>=.5 else ('above_H' if vertical>.15 else 'landed_on_H')
    return dict(status=status,horizontal_error_m=horizontal,vertical_error_m=vertical,
                position_world=world,pad_center_world_m=home['pad_center_world_m'])


def physical_landing_settled(metrics,speed,velocity_age):
    return metrics.get('vertical_error_m',math.inf)<=.15 and speed<.25 and 0<=velocity_age<2.


def physical_contact_settled(speed,velocity_age):
    """Fresh, low-motion evidence after contact/disarm, independent of the H.

    This is only for finalizing a failed landing away from H.  It must not be
    used to authorize disarming: that path continues to use
    ``physical_landing_settled`` and its home-height check.
    """
    return math.isfinite(speed) and speed<.25 and math.isfinite(velocity_age) and 0<=velocity_age<2.


class HomeApproach:
    """Centred OFFBOARD descent; AUTO.LAND receives only the last 35 cm.

    NavigationGuard independently checks the complete H corridor against the
    loaded collision volumes. This class never authorizes a fence exemption.
    """
    def __init__(self, home, contact_z, now):
        self.home=tuple(home)
        self.contact_z=contact_z
        self.handoff_z=contact_z+.35
        self.phase='centering'
        self.started=self.previous=now
        self.stable_since=None
        self.target=self.home
        self.failure=None

    def update(self,position,velocity,now,pose_age,velocity_age,armed,mode):
        gap=now-self.previous
        dt=min(.1,max(0.,gap));self.previous=now
        if gap>.25 or gap<0:
            self.stable_since=None
        if (not all(math.isfinite(v) for v in (*position,*velocity,now,pose_age,velocity_age)) or
                not 0<=pose_age<.5 or not 0<=velocity_age<.5):
            self.failure='home_approach_stale_or_invalid_telemetry'
        elif now-self.started>180.:
            self.failure='home_approach_timeout'
        if self.failure:
            return 'failed'
        if not armed or mode!='OFFBOARD':
            self.stable_since=None
            return 'hold'
        horizontal=math.dist(position[:2],self.home[:2])
        centred=horizontal<.1 and math.hypot(*velocity[:2])<.08
        if self.phase=='handoff':
            return 'auto_land'
        if self.phase=='centering':
            # Below the approach height is the direction of the descent: with
            # PX4 GPS-height drift the vehicle can hold ~0.3 m low for minutes
            # (run 021557: centred 4.7 cm, never within 0.15 m vertically,
            # 180 s timeout). Accept it while clearly above the AUTO.LAND
            # handoff; horizontal centring and speed limits are unchanged.
            vertical_ok=(abs(position[2]-self.home[2])<.15 or
                         self.handoff_z+.30<=position[2]<=self.home[2]+.15)
            stable=centred and vertical_ok and abs(velocity[2])<.1
            self.stable_since=(now if self.stable_since is None else self.stable_since) if stable else None
            if self.stable_since is not None and now-self.stable_since>=2.:
                self.phase='descending';self.stable_since=None
                self.target=(*self.home[:2],position[2])
        elif self.phase=='descending':
            # Descend at the configured rate while centred. Never raise the
            # target to follow an upward position excursion: that made the
            # descent chase vertical drift and could carry the vehicle above
            # the checked home-cylinder ceiling. If centring is lost, hold the
            # last safe target until the vehicle is centred again.
            z=max(self.handoff_z,self.target[2]-.2*dt) if centred else self.target[2]
            self.target=(*self.home[:2],z)
            stable=centred and abs(position[2]-self.handoff_z)<.08 and abs(velocity[2])<.1
            self.stable_since=(now if self.stable_since is None else self.stable_since) if stable else None
            if self.stable_since is not None and now-self.stable_since>=2.:
                self.phase='handoff'
                return 'auto_land'
        return 'hold'


def return_outcome(landing):
    if not landing:
        return dict(status='pending',reason=None)
    error=landing.get('horizontal_error_m')
    if error is not None and error>=.5:
        return dict(status='failed',reason='landing_outside_H',horizontal_error_m=error,horizontal_limit_m=.5)
    if landing.get('status')=='landed_on_H':
        return dict(status='returned',reason=None,horizontal_error_m=error,horizontal_limit_m=.5)
    return dict(status='failed',reason=landing.get('reason','landing_unconfirmed'),horizontal_error_m=error)


def home_corridor_safe(position,approach,config,obstacles):
    """Only H's checked landing cylinder may cross the virtual flight floor."""
    from safety.geofence import Geofence
    fence=Geofence(config['geofence'])
    low=(*approach.home[:2],approach.handoff_z)
    # The landing pad is intentionally a collision body. At touchdown the
    # vehicle origin is at the configured contact height, so its final segment
    # to the handoff point can intersect that thin support slab. Exempt only
    # the named H support at its configured surface and only inside H's XY
    # footprint; all other static and dynamic obstacle checks remain active.
    pad=config.get('drone_home') or {}
    offset=config.get('world_to_odom',(0.,0.,0.))
    surface_z=pad.get('collision_surface_world_z')
    if surface_z is not None and len(offset)>=3:
        expected_surface=float(surface_z)+float(offset[2])
        contact_z=expected_surface-(.24-float(pad.get('skid_offset_m',.227)))
        def h_support(box):
            name=getattr(box,'name','')
            size=[b-a for a,b in zip(box.low,box.high)]
            contains_home=all(a-.01<=v<=b+.01 for v,a,b in zip(approach.home[:2],box.low[:2],box.high[:2]))
            center_matches_h=all(abs((a+b)/2.-v)<=.02
                for a,b,v in zip(box.low[:2],box.high[:2],approach.home[:2]))
            # The Saada GLB's H contact plate is exported as a generic
            # box_#### collision, not Drone_Pad_H. Recognize only a tiny
            # slab centred exactly on the surveyed H and at its measured
            # contact surface. Every other box remains collision-blocking.
            named_support=name.startswith('Drone_Pad_H')
            surveyed_support=(center_matches_h and size[0]<=.20 and size[1]<=.10)
            return ((named_support or surveyed_support) and contains_home and
                abs(box.high[2]-expected_surface)<=.02 and
                box.low[2]<=contact_z+.02 and size[2]<=.05 and
                abs(position[2]-contact_z)<=.05)
        intersects_forbidden=any(b.intersects(position,low) and not h_support(b)
                                 for b in obstacles.boxes)
    else:
        intersects_forbidden=any(b.intersects(position,low) for b in obstacles.boxes)
    return (math.dist(position[:2],approach.home[:2])<.4 and
        approach.contact_z-.05<=position[2]<=min(approach.home[2]+.3,fence.safe_high[2]) and
        all(a<=v<=b for v,a,b in zip(position[:2],fence.safe_low[:2],fence.safe_high[:2])) and
        obstacles.segment_free(position,low,ground_exempt=True) and
        not intersects_forbidden)


SENSOR_LANDING_FRESH_S=2.
SENSOR_LANDING_HORIZONTAL_M=.5
# Height of the EKF2 estimate after landing relative to its estimate on the H
# before takeoff. Measured on two sensor flights (30 Nov 2026), both truly on
# the H (ground truth 0.020 m and 0.071 m from centre): -0.13 m and -0.50..-0.71 m.
# The check exists to catch PX4 reporting ON_GROUND while the estimator still
# sees the vehicle ABOVE the pad (false land detection in a hover): that is a
# POSITIVE offset, kept strict at +0.5 m. A NEGATIVE offset cannot be a hover;
# only a gross estimator failure beyond the largest in-flight vertical error
# measured (1.36 m, 1.28 m) is refused.
SENSOR_LANDING_GROUND_HEIGHT_M=.5
SENSOR_LANDING_BELOW_GROUND_M=1.5


# EKF2 velocity on the ground (4 sensor landings, true speed 0): horizontal
# <= 0.081 m/s, vertical (barometric drift) up to 0.20 m/s and growing.
SENSOR_SETTLED_HORIZONTAL_MPS=.25
SENSOR_SETTLED_VERTICAL_MPS=.5


def sensor_contact_settled(velocity,velocity_age):
    """Fresh estimate without motion over the ground. The vertical bound only
    excludes a real climb/descent; PX4's land detector also checks it."""
    if velocity is None or len(velocity)!=3 or not all(math.isfinite(v) for v in velocity):
        return False
    return (math.isfinite(velocity_age) and 0<=velocity_age<2. and
            math.hypot(velocity[0],velocity[1])<SENSOR_SETTLED_HORIZONTAL_MPS and
            abs(velocity[2])<SENSOR_SETTLED_VERTICAL_MPS)


def sensor_height_consistent(height):
    return -SENSOR_LANDING_BELOW_GROUND_M<=height<=SENSOR_LANDING_GROUND_HEIGHT_M


def sensor_home_landing(position,ground_reference,landed_on_ground,landed_age,armed,state_age,
                        pose_age,speed,velocity_age,velocity=None):
    """Landing verdict for the sensor-only profile (no ground truth).

    The stable profile compares the pose with the world height of the H. With
    EKF2 that frame comparison is invalid, so this gate requires independent
    PX4 evidence instead: land detector ON_GROUND and confirmed disarm (both
    fresh), a fresh and settled estimate, an estimated height consistent with
    the height measured on the H before takeoff, and the horizontal distance
    to that pre-takeoff point. Disarm alone is never a landing.
    """
    def unconfirmed(reason,**extra):
        return dict(status='unconfirmed',reason=reason,source='sensor_profile',**extra)
    if ground_reference is None:
        return unconfirmed('sensor_ground_reference_missing')
    if not landed_on_ground or landed_age is None or not 0<=landed_age<SENSOR_LANDING_FRESH_S:
        return unconfirmed('px4_landed_state_not_on_ground_or_stale')
    if armed or state_age is None or not 0<=state_age<SENSOR_LANDING_FRESH_S:
        return unconfirmed('disarm_not_confirmed')
    if position is None or pose_age is None or not 0<=pose_age<SENSOR_LANDING_FRESH_S:
        return unconfirmed('sensor_pose_stale_or_unavailable')
    settled=(sensor_contact_settled(velocity,velocity_age) if velocity is not None
             else physical_contact_settled(speed,velocity_age))
    if not settled:
        return unconfirmed('sensor_motion_not_settled')
    horizontal=math.dist(position[:2],ground_reference[:2])
    height=position[2]-ground_reference[2]
    evidence=dict(horizontal_error_m=horizontal,height_vs_ground_reference_m=height,source='sensor_profile',
                  ground_reference_odom=list(ground_reference),position_odom=list(position))
    if not sensor_height_consistent(height):
        return dict(status='unconfirmed',reason='sensor_height_inconsistent_with_px4_on_ground',**evidence)
    return dict(status='outside_H' if horizontal>=SENSOR_LANDING_HORIZONTAL_M else 'landed_on_H',**evidence)


def sensor_disarm_ready(position,ground_reference,landed_on_ground,landed_age,pose_age,speed,velocity_age,velocity=None):
    """Sensor-profile counterpart of physical_landing_settled for the disarm
    command: fresh PX4 ON_GROUND, fresh settled estimate, and an estimated
    height consistent with the pre-takeoff ground height on the H."""
    return (ground_reference is not None and position is not None and landed_on_ground and
            landed_age is not None and 0<=landed_age<SENSOR_LANDING_FRESH_S and
            pose_age is not None and 0<=pose_age<SENSOR_LANDING_FRESH_S and
            (sensor_contact_settled(velocity,velocity_age) if velocity is not None
             else physical_contact_settled(speed,velocity_age)) and
            sensor_height_consistent(position[2]-ground_reference[2]))
