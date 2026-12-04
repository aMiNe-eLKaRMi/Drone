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
            stable=centred and abs(position[2]-self.home[2])<.15 and abs(velocity[2])<.1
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
    return (math.dist(position[:2],approach.home[:2])<.4 and
        approach.contact_z-.05<=position[2]<=min(approach.home[2]+.3,fence.safe_high[2]) and
        all(a<=v<=b for v,a,b in zip(position[:2],fence.safe_low[:2],fence.safe_high[:2])) and
        obstacles.segment_free(position,low,ground_exempt=True) and
        not any(box.intersects(position,low) for box in obstacles.boxes))
