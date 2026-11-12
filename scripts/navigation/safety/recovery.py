"""Latched recovery state machine with confirmation and monotonic deadline."""
import math
from .geofence import Geofence


def vertical_recovery(position, target, config, obstacles):
    """Escape a low-altitude clearance breach by climbing vertically only.

    Exempt only the virtual floor along the escape, never occupied volumes.
    Re-anchor XY each callback so descent/drift cannot turn this into a traverse.
    """
    fence=Geofence(config['geofence'])
    if (position[2] < fence.safe_low[2] and target[2] > position[2] and
            all(a<=v<=b for v,a,b in zip(position[:2],fence.safe_low[:2],fence.safe_high[:2]))):
        climb=(position[0],position[1],target[2])
        if (fence.contains(climb,safe=True) and obstacles.point_free(climb) and
                not any(box.intersects(position,climb) for box in obstacles.boxes) and
                obstacles.segment_free(position,climb,ground_exempt=True)):
            return climb
    return None


def recovery_route(position,target,config,obstacles):
    """Find an interior connector, then use the existing bounded A*."""
    from .trajectory import route
    from .validation import alternatives
    fence=Geofence(config['geofence'])
    if fence.contains(position,safe=True):
        return route(position,target,config,obstacles)
    for index,connector in enumerate(alternatives(target,config)):
        if index>=config['navigation']['max_replan_attempts']:
            break
        if not fence.contains(connector,safe=True) or not obstacles.segment_free(position,connector):
            continue
        remainder=route(connector,target,config,obstacles)
        if remainder:
            return [connector,*remainder]
    return None


class Recovery:
    def __init__(self, config):
        self.config = config
        self.fence = Geofence(config['geofence'])
        self.active = False
        self.started = None
        self.confirmed_since = None
        self.target = None

    def update(self, position, now):
        if not all(math.isfinite(v) for v in position):
            return 'failed'
        if not self.active and not self.fence.contains(position, safe=True):
            if not self.config['emergency']['boundary_recovery']:
                return 'failed'
            self.active, self.started = True, now
            # Aim inside the zone: tracking error can keep a command exactly
            # on its face outside forever, until the recovery deadline expires.
            inset = max(.25, self.config['navigation'].get('tracking_margin',0.)+.15)
            self.target = tuple(max(lo+min(inset, (hi-lo)/4),
                                    min(v, hi-min(inset, (hi-lo)/4)))
                                for v, lo, hi in zip(position, self.fence.safe_low, self.fence.safe_high))
        if not self.active:
            return 'normal'
        if now - self.started >= self.config['emergency']['recovery_timeout']:
            return 'failed'
        # Crossing the boundary by millimetres is not a stable recovery. The
        # controller must reach the interior before the saved route resumes.
        inset = min(.15, self.config['navigation'].get('tracking_margin', 0.)/2)
        interior = all(lo+inset <= v <= hi-inset for v,lo,hi in
                       zip(position, self.fence.safe_low, self.fence.safe_high))
        if interior:
            if self.confirmed_since is None:
                self.confirmed_since = now
            if now-self.confirmed_since >= self.config['emergency']['confirmation_time']:
                self.active = False
                self.confirmed_since = None
                self.target = None
                return 'resumed'
        else:
            self.confirmed_since = None
        return 'recovering'

    def command(self, position):
        # Position mode: bounded lead distance limits the return demand. PX4's
        # velocity limits are reduced separately by the ROS adapter.
        if self.target is None:
            return None
        distance = math.dist(position, self.target)
        lead = self.config['navigation']['recovery_speed'] * .5
        ratio = min(1., lead/max(distance, 1e-9))
        return tuple(a+(b-a)*ratio for a, b in zip(position, self.target))
