"""Acquisition-time pairing and a synchronized ENU transform per control tick.

No clock offset is inferred from receipt: that would hide transport delay.
Gazebo and PX4 stamps must already share lockstep simulation time. Unknown
resets invalidate the armed epoch; small, measured origin drift is followed
only through synchronized physical/PX4 pose pairs. Abrupt changes fail closed.
"""
from collections import deque
from copy import deepcopy
import math
import threading
from safety.obstacle_freshness import SIM_CLOCK_FUTURE_SKEW_S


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
    def __init__(self, max_age=.5, max_skew=SIM_CLOCK_FUTURE_SKEW_S, receipt_timeout=2., position_yaw=None,
                 max_interpolation_gap=.20):
        self.max_age, self.max_skew, self.receipt_timeout = max_age,max_skew,receipt_timeout
        # Pose streams nominally publish at 50 Hz. GUI Saada runs measured
        # 104–180 ms physical brackets, with the common interpolation instant
        # at most 152 ms from its support samples. Bound that support at 200 ms;
        # max_skew/max_age remain the separate clock/freshness gates.
        self.max_interpolation_gap = max_interpolation_gap
        self.samples = {name:deque(maxlen=150) for name in ('physical','px4')}
        self.lock = threading.RLock()
        self.reference = None
        self.epoch_reference = None
        self.pair = None
        self.armed = False
        self.epoch = 0
        self.invalid = None
        self.rejections = {}
        self.reset_id = None
        self.position_yaw = position_yaw
        self.heading_correction = None
        self.last_reset = None
        self.calibration = deque(maxlen=160)
        self.ground_latched = False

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
                transform=self.reference,epoch_reference=self.epoch_reference,
                heading_correction_rad=self.heading_correction,
                reset_counter=self.reset_id,last_reset=self.last_reset,armed=self.armed,epoch=self.epoch,
                buffers={name:dict(count=len(values),
                    latest_acquisition_s=stamp(values[-1][0]) if values else None,
                    latest_acquisition_age_s=sim_now-stamp(values[-1][0]) if values else None,
                    latest_receipt_age_s=received_now-values[-1][1] if values else None)
                    for name,values in self.samples.items()})

    def set_armed(self, armed):
        with self.lock:
            if self.armed and not armed:
                self.reference = self.pair = None
                self.epoch_reference = None
                self.invalid = None
                self.ground_latched = False
                self.calibration.clear()
                self.epoch += 1
                for values in self.samples.values():
                    values.clear()
            self.armed = armed

    def estimator_reset(self, reset_id, retain_fixed_reference=False, evidence=None):
        """An explicit reset notification may never silently move the reference."""
        with self.lock:
            if self.reset_id is not None and reset_id != self.reset_id:
                if self.armed and not retain_fixed_reference:
                    detail=(evidence or {}).get('decision_reason','unverified_reset')
                    self.invalid = 'estimator_reset_during_armed_epoch:'+detail
                elif self.armed and evidence and evidence.get('decision')=='heading_reset':
                    if self.heading_correction is None or self.reference is None:
                        self.invalid='estimator_reset_without_initialized_frame'
                    else:
                        self.heading_correction = math.remainder(
                            self.heading_correction+evidence['heading_delta_enu_rad'],2*math.pi)
                elif not self.armed:
                    self.reference = self.pair = None
                    self.calibration.clear()
                    self.ground_latched = False
                    self.epoch += 1
            self.reset_id = reset_id
            self.last_reset = deepcopy(evidence)

    @staticmethod
    def transform(physical, local, angle=None):
        angle = math.remainder(heading(local)-heading(physical),2*math.pi) if angle is None else angle
        c,s = math.cos(angle),math.sin(angle)
        p,e = xyz(physical),xyz(local)
        return (e[0]-c*p[0]+s*p[1],e[1]-s*p[0]-c*p[1],e[2]-p[2],angle)

    @staticmethod
    def _slerp(a, b, fraction):
        dot=sum(x*y for x,y in zip(a,b))
        if dot < 0.:
            b=tuple(-v for v in b);dot=-dot
        dot=max(-1.,min(1.,dot))
        if dot > .9995:
            q=tuple(x+fraction*(y-x) for x,y in zip(a,b))
            n=math.sqrt(sum(v*v for v in q))
            return tuple(v/n for v in q)
        angle=math.acos(dot);den=math.sin(angle)
        u=math.sin((1.-fraction)*angle)/den;v=math.sin(fraction*angle)/den
        return tuple(u*x+v*y for x,y in zip(a,b))

    def _interpolate(self, values, target, name):
        before=max((v for v in values if stamp(v[0])<=target),key=lambda v:stamp(v[0]),default=None)
        after=min((v for v in values if stamp(v[0])>=target),key=lambda v:stamp(v[0]),default=None)
        if before is None or after is None:
            sample_stamps=[stamp(v[0]) for v in values]
            sample_range=(f'[{min(sample_stamps):.6f},{max(sample_stamps):.6f}]'
                          if sample_stamps else 'empty')
            raise FrameUnavailable(
                f'{name}:no_acquisition_interpolation_bracket:target={target:.6f},'
                f'samples={len(sample_stamps)},range={sample_range}')
        t0,t1=stamp(before[0]),stamp(after[0]);dt=t1-t0
        # Bound the distance from the requested common instant to its support
        # samples. Bounding the whole bracket instead rejects a valid instant
        # near one endpoint (for example a 152 ms bracket with the target 16 ms
        # from the newest sample), despite each measurement being within the
        # measured 150 ms support window.
        support=max(abs(target-t0),abs(t1-target))
        if support > self.max_interpolation_gap:
            receipt_gap=after[1]-before[1]
            raise FrameUnavailable(
                f'{name}:acquisition_support_too_wide:dt={dt:.6f}s,support={support:.6f}s,'
                f'acquisition=[{t0:.6f},{t1:.6f}],target={target:.6f},'
                f'receipt_gap={receipt_gap:.6f}s')
        if dt > 0 and math.dist(xyz(before[0]),xyz(after[0]))/dt > 10.:
            raise FrameUnavailable(name+':acquisition_discontinuity')
        msg=deepcopy(before[0])
        fraction=0. if dt==0 else (target-t0)/dt
        p0,p1=before[0].pose.position,after[0].pose.position
        p=msg.pose.position
        p.x=p0.x+fraction*(p1.x-p0.x)
        p.y=p0.y+fraction*(p1.y-p0.y)
        p.z=p0.z+fraction*(p1.z-p0.z)
        q0,q1=before[0].pose.orientation,after[0].pose.orientation
        q=self._slerp((q0.x,q0.y,q0.z,q0.w),(q1.x,q1.y,q1.z,q1.w),fraction)
        msg.pose.orientation.x,msg.pose.orientation.y,msg.pose.orientation.z,msg.pose.orientation.w=q
        msg.header.stamp.sec=int(target)
        msg.header.stamp.nanosec=round((target-int(target))*1e9)
        return (msg,min(before[1],after[1]),(t0,t1))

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
            # Interpolate both feeds to the latest common acquisition instant.
            # Merely choosing nearby messages leaves motion*skew in the frame offset.
            target=min(stamp(candidates['physical'][-1][0]),stamp(candidates['px4'][-1][0]))
            p=self._interpolate(candidates['physical'],target,'physical')
            e=self._interpolate(candidates['px4'],target,'px4')
            observed = self.transform(p[0],e[0],self.position_yaw)
            observed_heading = math.remainder(heading(e[0])-heading(p[0]),2*math.pi)
            previous=self.reference
            translation_step=math.dist(observed[:3],previous[:3]) if previous is not None else 0.
            heading_step=(abs(math.remainder(observed_heading-self.heading_correction,2*math.pi))
                          if self.heading_correction is not None else 0.)
            if self.reference is None:
                if self.armed:
                    raise FrameUnavailable('armed_without_synchronized_reference')
                self.reference = observed
                self.heading_correction = observed_heading
            elif not self.armed and not self.ground_latched:
                self.reference = observed
                self.heading_correction = observed_heading
            else:
                # .75 m / .35 rad remain hard discontinuity limits per aligned
                # observation. Gradual estimator drift is a changing coordinate
                # origin, so re-evaluate the rigid map from this synchronized pair.
                if translation_step > .75 or heading_step > .35:
                    self.invalid = 'frame_discontinuity_or_drift:translation=%.6f yaw=%.6f' % (translation_step,heading_step)
                    raise FrameUnavailable(self.invalid)
                self.reference = observed
                self.heading_correction = observed_heading
            self.pair = (p,e)
            acquired=target
            if not self.armed and (not self.calibration or acquired>self.calibration[-1][0]):
                self.calibration.append((acquired,xyz(p[0]),observed,observed_heading))
            if self.epoch_reference is None:
                self.epoch_reference=self.reference
            info = dict(source_clock='gazebo_sim_px4_lockstep', epoch=self.epoch,
                transform=self.reference,epoch_reference=self.epoch_reference,
                observed_transform=observed,translation_step_m=translation_step,
                heading_step_rad=heading_step,reset_counter=self.reset_id,
                heading_correction_rad=self.heading_correction,last_reset=self.last_reset,
                physical_acquisition_s=stamp(p[0]),px4_acquisition_s=stamp(e[0]),
                physical_source_bracket_s=p[2],px4_source_bracket_s=e[2],
                raw_latest_acquisition_skew_s=abs(stamp(candidates['physical'][-1][0])-
                                                   stamp(candidates['px4'][-1][0])),
                physical_receipt_monotonic_s=p[1],px4_receipt_monotonic_s=e[1],
                physical_age_s=sim_now-stamp(p[0]),px4_age_s=sim_now-stamp(e[0]),
                pair_skew_s=abs(stamp(p[0])-stamp(e[0])),
                physical_position=xyz(p[0]),px4_position=xyz(e[0]),
                physical_yaw=heading(p[0]),px4_yaw=heading(e[0]),rejections=dict(self.rejections))
            return self.reference,info


    def ground_reference(self, sim_now, latch=False):
        """Six seconds of still physical position and bounded transform changes."""
        import statistics
        with self.lock:
            rows=[r for r in self.calibration if 0<=sim_now-r[0]<=8.]
            result=dict(event='ground_reference',ready=False,samples=len(rows))
            if not rows or sim_now-rows[-1][0]>.5 or rows[-1][0]-rows[0][0]<6.:
                result['reason']='insufficient_fresh_stable_window'
                return result
            def span(index):
                return math.sqrt(sum((max(r[index][i] for r in rows)-min(r[index][i] for r in rows))**2 for i in range(3)))
            physical_span=span(1);translation_span=span(2)
            heading_span=max(abs(math.remainder(r[3]-rows[0][3],2*math.pi)) for r in rows)
            ready=physical_span<=.03 and translation_span<=.75 and heading_span<=.03
            result.update(ready=ready,physical_span_m=physical_span,translation_span_m=translation_span,
                heading_span_rad=heading_span,window_s=rows[-1][0]-rows[0][0],
                reason='stable' if ready else 'moving_or_unsettled_estimate')
            if ready and latch:
                self.reference=tuple(statistics.median(r[2][i] for r in rows) for i in range(4))
                self.epoch_reference=self.reference
                self.heading_correction=math.remainder(rows[0][3]+statistics.median(
                    math.remainder(r[3]-rows[0][3],2*math.pi) for r in rows),2*math.pi)
                self.ground_latched=True
                result['transform']=self.reference
            return result


def apply_transform(desired, transform, heading_correction=None):
    result = deepcopy(desired)
    tx,ty,tz,angle = transform
    c,s = math.cos(angle),math.sin(angle)
    x,y,z = xyz(desired)
    result.header.frame_id = 'map'
    result.pose.position.x = c*x-s*y+tx
    result.pose.position.y = s*x+c*y+ty
    result.pose.position.z = z+tz
    a = heading(desired)+(angle if heading_correction is None else heading_correction)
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

    def observe(self, message, received_monotonic=None, received_sim=None):
        import struct
        counter=mavlink_odometry_reset(message)
        if counter is None:
            return None
        b=b''.join(int(v).to_bytes(8,'little') for v in message.payload64)[:message.len]
        acquired=struct.unpack_from('<Q',b)[0]*1e-6
        p=struct.unpack_from('<3f',b,8)
        q=struct.unpack_from('<4f',b,20)
        velocity=struct.unpack_from('<3f',b,36)
        rates=struct.unpack_from('<3f',b,48)
        current=(acquired,counter,p,q,velocity,b[228],b[229],rates,received_monotonic,received_sim)
        old=self.previous
        if acquired<=0 or not all(math.isfinite(v) for v in (*p,*q,*velocity,*rates)) or not .99<=sum(v*v for v in q)<=1.01:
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
        # Predict continuous body motion, then extract only the announced yaw correction.
        rate=tuple((a+b)/2 for a,b in zip(old[7],rates))
        predicted=integrate_quaternion(old[3],rate,dt)
        heading_delta_ned=math.remainder(quaternion_yaw(q)-quaternion_yaw(predicted),2*math.pi)
        tilt_step=math.dist(quaternion_tilt(q),quaternion_tilt(predicted))
        # A run on 2026-11-20 recorded all MAVLink ODOMETRY packets at 28–72 ms
        # intervals, but the navigation callback only observed the reset before
        # and after a 208 ms executor gap (likely queue starvation under image
        # load). The reset packet itself was fresh by 12 ms; counter advanced
        # once, position residual was 28.5 mm, heading change 9.1 mrad, and all
        # frame/tilt/velocity checks passed. Allow up to 250 ms between observed
        # samples so this measured callback gap can be evaluated by continuity,
        # while stale reset age, large pose jumps, counter jumps, tilt and heading
        # still fail closed.
        heading_correction=abs(heading_delta_ned)
        # PX4 ULogs prove heading-only resets (heading counter +1, XY/Z counters
        # unchanged) with small yaw corrections. On 2026-11-21, the reset
        # packet followed a 368 ms ODOMETRY observation gap during takeoff:
        # PX4 showed no XY/Z reset, while vertical acceleration left a 47.1 mm
        # constant-velocity extrapolation residual. Permit only this bounded
        # single-counter/small-heading case; larger jumps still fail closed.
        counter_delta=(counter-old[1])%256
        small_heading_reset=counter_delta==1 and .005<=heading_correction<=.02
        interval_limit=.4 if small_heading_reset else .25
        position_limit=.05 if small_heading_reset else .025
        # MAVLink ODOMETRY.reset_counter aggregates several independent PX4
        # reset counters. A simultaneous XY and VXY reset can therefore
        # advance it by two even when the physical position/yaw frame did not
        # move. Use the measured pose continuity checks below to decide whether
        # the frame remains usable; larger/ambiguous counter jumps still fail.
        checks=dict(ordered_interval=0<dt<=interval_limit,bounded_counter_advance=1<=counter_delta<=2,
            ned_frames=current[5:7]==old[5:7]==(1,1),position_continuity=position_jump<=position_limit,
            velocity_continuity=velocity_jump<=.1,tilt_continuity=tilt_step<=.01,
            bounded_heading_reset=abs(heading_delta_ned)<=.35)
        # The ODOMETRY reset_counter does not identify which estimate changed.
        # Velocity can change normally during takeoff between two 30–40 ms
        # samples. A velocity-only discontinuity cannot move the position/yaw
        # transform, so retain the fixed frame when timestamp, counter, NED
        # frames, position, tilt and heading remain continuous. Keep the failed
        # velocity check in diagnostics; actual frame jumps still fail closed.
        frame_checks={key:value for key,value in checks.items() if key!='velocity_continuity'}
        usable=all(frame_checks.values())
        if usable and counter_delta==2 and not checks['velocity_continuity']:
            decision_reason='combined_xy_velocity_counter_advance_without_frame_discontinuity'
        elif usable and not checks['velocity_continuity']:
            decision_reason='velocity_change_without_frame_discontinuity'
        else:
            decision_reason='announced_heading_alignment' if usable else ','.join(k for k,v in checks.items() if not v)
        return counter,usable,dict(event='estimator_reset',source='MAVLink_ODOMETRY',
            acquisition_s=acquired,previous_acquisition_s=old[0],counter=counter,previous_counter=old[1],
            previous_receipt_monotonic_s=old[8],previous_receipt_sim_s=old[9],
            receipt_monotonic_s=received_monotonic,receipt_sim_s=received_sim,interval_s=dt,
            angular_velocity_before_body=old[7],angular_velocity_after_body=rates,
            position_before_ned=old[2],position_after_ned=p,quaternion_before_wxyz=old[3],
            quaternion_after_wxyz=q,velocity_before_ned=old[4],velocity_after_ned=velocity,
            position_step_after_velocity_m=position_jump,velocity_step_mps=velocity_jump,
            position_continuity_limit_m=position_limit,observation_interval_limit_s=interval_limit,
            attitude_step_rad=attitude_jump,heading_delta_enu_rad=-heading_delta_ned,
            tilt_step_rad=tilt_step,counter_delta=counter_delta,checks=checks,retain_fixed_reference=usable,
            decision='heading_reset' if usable else 'fallback',
            decision_reason=decision_reason)


def quaternion_yaw(q):
    w,x,y,z=q
    return math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))


def quaternion_tilt(q):
    w,x,y,z=q
    return (math.atan2(2*(w*x+y*z),1-2*(x*x+y*y)),math.asin(max(-1.,min(1.,2*(w*y-z*x)))))


def integrate_quaternion(q, rate, dt):
    length=math.sqrt(sum(v*v for v in rate))
    if length<1e-12:return q
    w,x,y,z=q;angle=length*dt/2
    a=math.cos(angle);b,c,d=(v/length*math.sin(angle) for v in rate)
    return (w*a-x*b-y*c-z*d,w*b+x*a+y*d-z*c,w*c-x*d+y*a+z*b,w*d+x*c-y*b+z*a)
