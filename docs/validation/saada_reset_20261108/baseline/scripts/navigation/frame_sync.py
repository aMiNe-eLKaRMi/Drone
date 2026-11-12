"""Acquisition-time pairing and a rigid ENU frame fixed for each armed epoch.

No clock offset is inferred from receipt: that would hide transport delay.
Gazebo and PX4 stamps must already share lockstep simulation time. Unknown
resets invalidate the armed epoch; landing is safer than guessing a rebase.
"""
from collections import deque
from copy import deepcopy
import math
import threading


def stamp(msg):
    return msg.header.stamp.sec + msg.header.stamp.nanosec*1e-9


def xyz(msg):
    return tuple(getattr(msg.pose.position, axis) for axis in 'xyz')


def heading(msg):
    q = msg.pose.orientation
    return math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))


def finite_pose(msg):
    q = msg.pose.orientation
    values = (*xyz(msg),q.x,q.y,q.z,q.w)
    return all(math.isfinite(v) for v in values) and abs(sum(v*v for v in values[3:])-1.) < .01


class FrameUnavailable(ValueError):
    pass


class FrameSynchronizer:
    def __init__(self, max_age=.5, max_skew=.1, receipt_timeout=2.):
        self.max_age, self.max_skew, self.receipt_timeout = max_age,max_skew,receipt_timeout
        self.samples = {name:deque(maxlen=150) for name in ('physical','px4')}
        self.lock = threading.RLock()
        self.reference = None
        self.pair = None
        self.armed = False
        self.epoch = 0
        self.invalid = None
        self.rejections = {}
        self.reset_id = None

    def reject(self, reason):
        self.rejections[reason] = self.rejections.get(reason,0)+1
        return False

    def add(self, name, msg, sim_now, received):
        with self.lock:
            s = stamp(msg)
            if not finite_pose(msg):
                return self.reject(name+':nonfinite_or_invalid_quaternion')
            if s <= 0:
                return self.reject(name+':missing_acquisition_time')
            if sim_now-s > self.max_age or s-sim_now > self.max_skew:
                return self.reject(name+':acquisition_age_out_of_bounds')
            if self.samples[name] and s <= stamp(self.samples[name][-1][0]):
                return self.reject(name+':out_of_order_acquisition')
            self.samples[name].append((deepcopy(msg),received))
            return True

    def diagnostics(self, sim_now, received_now):
        with self.lock:
            return dict(sim_now=sim_now,received_monotonic_s=received_now,
                invalid=self.invalid,rejections=dict(self.rejections),
                buffers={name:dict(count=len(values),
                    latest_acquisition_s=stamp(values[-1][0]) if values else None,
                    latest_acquisition_age_s=sim_now-stamp(values[-1][0]) if values else None,
                    latest_receipt_age_s=received_now-values[-1][1] if values else None)
                    for name,values in self.samples.items()})

    def set_armed(self, armed):
        with self.lock:
            if self.armed and not armed:
                self.reference = self.pair = None
                self.invalid = None
                self.epoch += 1
                for values in self.samples.values():
                    values.clear()
            self.armed = armed

    def estimator_reset(self, reset_id, retain_fixed_reference=False):
        """An explicit reset notification may never silently move the reference."""
        with self.lock:
            if self.reset_id is not None and reset_id != self.reset_id:
                if self.armed and not retain_fixed_reference:
                    self.invalid = 'estimator_reset_during_armed_epoch'
                elif not self.armed:
                    self.reference = self.pair = None
                    self.epoch += 1
            self.reset_id = reset_id

    @staticmethod
    def transform(physical, local):
        angle = math.remainder(heading(local)-heading(physical),2*math.pi)
        c,s = math.cos(angle),math.sin(angle)
        p,e = xyz(physical),xyz(local)
        return (e[0]-c*p[0]+s*p[1],e[1]-s*p[0]-c*p[1],e[2]-p[2],angle)

    def current(self, sim_now, received_now):
        with self.lock:
            if self.invalid:
                raise FrameUnavailable(self.invalid)
            candidates = {}
            for name,values in self.samples.items():
                candidates[name] = [v for v in values
                    if -self.max_skew <= sim_now-stamp(v[0]) <= self.max_age
                    and 0 <= received_now-v[1] <= self.receipt_timeout]
                if not candidates[name]:
                    raise FrameUnavailable(name+':no_fresh_acquisition')
            # Prefer the newest usable pair, then the smallest acquisition skew.
            pairs = [(p,e) for p in candidates['physical'] for e in candidates['px4']
                     if abs(stamp(p[0])-stamp(e[0])) <= self.max_skew]
            if not pairs:
                raise FrameUnavailable('no_acquisition_pair_within_skew')
            p,e = max(pairs,key=lambda v:(min(stamp(v[0][0]),stamp(v[1][0])),
                                         -abs(stamp(v[0][0])-stamp(v[1][0]))))
            observed = self.transform(p[0],e[0])
            if self.reference is None:
                if self.armed:
                    raise FrameUnavailable('armed_without_synchronized_reference')
                self.reference = observed
            elif not self.armed:
                self.reference = observed
            else:
                residual = math.dist(observed[:3], self.reference[:3])
                angle_error = abs(math.remainder(observed[3]-self.reference[3],2*math.pi))
                # Validity check, never a correction or a relaxation of flight limits.
                if residual > .75 or angle_error > .35:
                    self.invalid = 'frame_discontinuity_or_drift:translation=%.6f yaw=%.6f' % (residual,angle_error)
                    raise FrameUnavailable(self.invalid)
            self.pair = (p,e)
            info = dict(source_clock='gazebo_sim_px4_lockstep', epoch=self.epoch,
                transform=self.reference, observed_transform=observed,reset_counter=self.reset_id,
                physical_acquisition_s=stamp(p[0]),px4_acquisition_s=stamp(e[0]),
                physical_receipt_monotonic_s=p[1],px4_receipt_monotonic_s=e[1],
                physical_age_s=sim_now-stamp(p[0]),px4_age_s=sim_now-stamp(e[0]),
                pair_skew_s=abs(stamp(p[0])-stamp(e[0])),
                physical_position=xyz(p[0]),px4_position=xyz(e[0]),
                physical_yaw=heading(p[0]),px4_yaw=heading(e[0]),rejections=dict(self.rejections))
            return self.reference,info


def apply_transform(desired, transform):
    result = deepcopy(desired)
    tx,ty,tz,angle = transform
    c,s = math.cos(angle),math.sin(angle)
    x,y,z = xyz(desired)
    result.header.frame_id = 'map'
    result.pose.position.x = c*x-s*y+tx
    result.pose.position.y = s*x+c*y+ty
    result.pose.position.z = z+tz
    a = heading(desired)+angle
    q = result.pose.orientation
    q.x = q.y = 0.
    q.z,q.w = math.sin(a/2),math.cos(a/2)
    return result


def mavlink_odometry_reset(message):
    """Read the reset extension from the installed common ODOMETRY layout.

    MIN_LENGTH=230, reset_counter offset=230. MAVLink2 trailing zero bytes may
    be omitted. Reject other senders and frames; no estimate jump is guessed.
    """
    if (message.msgid!=331 or message.framing_status!=1 or
            message.sysid!=1 or message.compid!=1 or message.len<230):
        return None
    payload=b''.join(int(v).to_bytes(8,'little') for v in message.payload64)[:message.len]
    if len(payload)<message.len:
        return None
    return payload[230] if len(payload)>230 else 0


class OdometryResetMonitor:
    """Classify explicit ODOMETRY resets without fitting a new transform.

    A small heading alignment with no origin/velocity jump can retain the
    fixed reference. Anything ambiguous fails closed. Bounds describe reset
    continuity, not flight clearance or capture acceptance.
    """
    def __init__(self):
        self.previous = None

    def observe(self, message):
        import struct
        counter=mavlink_odometry_reset(message)
        if counter is None:
            return None
        b=b''.join(int(v).to_bytes(8,'little') for v in message.payload64)[:message.len]
        acquired=struct.unpack_from('<Q',b)[0]*1e-6
        p=struct.unpack_from('<3f',b,8)
        q=struct.unpack_from('<4f',b,20)
        velocity=struct.unpack_from('<3f',b,36)
        current=(acquired,counter,p,q,velocity,b[228],b[229])
        old=self.previous
        if acquired<=0 or not all(math.isfinite(v) for v in (*p,*q,*velocity)):
            return None
        if old is not None and acquired<=old[0]:
            return None  # a delayed packet cannot undo a reset acknowledgement
        self.previous=current
        if old is None:
            return counter,False,dict(event='estimator_reset_baseline',acquisition_s=acquired,counter=counter)
        if counter==old[1]:
            return None
        dt=acquired-old[0]
        position_jump=math.dist(p,tuple(a+v*dt for a,v in zip(old[2],old[4])))
        velocity_jump=math.dist(velocity,old[4])
        dot=min(1.,abs(sum(a*b for a,b in zip(q,old[3]))))
        attitude_jump=2*math.acos(dot)
        benign=(0<dt<=.1 and (counter-old[1])%256==1 and
                current[5:]==old[5:]==(1,1) and position_jump<=.02 and
                velocity_jump<=.1 and attitude_jump<=.03)
        return counter,benign,dict(event='estimator_reset',acquisition_s=acquired,
            previous_acquisition_s=old[0],counter=counter,previous_counter=old[1],
            position_step_after_velocity_m=position_jump,velocity_step_mps=velocity_jump,
            attitude_step_rad=attitude_jump,retain_fixed_reference=benign)
