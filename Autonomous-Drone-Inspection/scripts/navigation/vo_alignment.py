"""Visual-odometry alignment and gating for EKF2 fusion (Phase 3, profile 3).

RTAB-Map's rgbd_odometry reports the body pose in its own frame `vo_odom`,
whose origin is the body pose when odometry started. PX4 EKF2 fuses external
vision in its local frame. This module aligns the two ONCE, from estimator
data only (EKF2 pose and VO pose at the same instant, vehicle still), with a
yaw-only rotation plus translation, then maps every later VO pose into the
local frame. Gazebo ground truth is never an input.

Gating (a rejected sample is simply not sent; EKF2 then times out vision and
keeps GNSS/baro/IMU, which is the safe fallback):
* RTAB-Map "lost" (covariance >= LOST_COVARIANCE, or identity reset);
* stale sample (older than MAX_AGE_S when processed);
* jump larger than MAX_STEP_M between consecutive accepted samples at the
  current rate (tracking glitch);
* gap longer than MAX_GAP_S since the last accepted sample (realign);
* not aligned yet.
After a loss, alignment is redone against the CURRENT EKF2 pose once tracking
has been stable for REALIGN_STABLE_SAMPLES samples (RTAB-Map resets its frame
after a loss).
"""
import math
from collections import deque
from dataclasses import dataclass, field

LOST_COVARIANCE = 9999.0
MAX_AGE_S = 0.5
MAX_SPEED_MPS = 15.0          # far above the inspection speed; only glitches exceed it
MIN_STEP_ALLOWANCE_M = 0.3
REALIGN_STABLE_SAMPLES = 10
MAX_GAP_S = 1.0               # longer gap without an accepted sample = loss (realign)


def yaw_of(q):
    x, y, z, w = q
    return math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))


def quat_yaw(yaw):
    return (0.0, 0.0, math.sin(yaw / 2), math.cos(yaw / 2))


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def rotate_z(vector, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    x, y, z = vector
    return (c * x - s * y, s * x + c * y, z)


class EkfHistory:
    """EKF2 poses by acquisition time.

    3 Dec 2026 flight (222337): visual odometry arrives ~0.3 s after its
    images, so comparing it with the LATEST EKF2 pose (0.2 s tolerance) never
    matched and the alignment never happened (0 accepted samples). Pair it
    with the EKF2 pose of the same instant instead.
    """

    def __init__(self, horizon_s=2.0):
        self.horizon = horizon_s
        self.items = deque()

    def add(self, stamp, position, orientation):
        if self.items and stamp <= self.items[-1][0]:
            return
        self.items.append((stamp, position, orientation))
        while stamp - self.items[0][0] > self.horizon:
            self.items.popleft()

    def at(self, stamp, tolerance_s=0.05):
        best = min(self.items, key=lambda i: abs(i[0] - stamp), default=None)
        if best is None or abs(best[0] - stamp) > tolerance_s:
            return None
        return best[1], best[2]

    def still(self, window_s=1.5, span_m=0.15):
        """EKF2 position span over the window (VO noise at 4 Hz is not a speed)."""
        if not self.items or self.items[-1][0] - self.items[0][0] < window_s:
            return False
        recent = [p for s, p, _ in self.items if self.items[-1][0] - s <= window_s]
        return all(max(p[i] for p in recent) - min(p[i] for p in recent) <= span_m for i in range(3))


@dataclass
class Alignment:
    yaw: float
    translation: tuple

    @classmethod
    def from_pair(cls, ekf_position, ekf_q, vo_position, vo_q):
        """Local = R(yaw) * vo + t, with yaw = yaw_ekf - yaw_vo."""
        yaw = math.remainder(yaw_of(ekf_q) - yaw_of(vo_q), 2 * math.pi)
        rotated = rotate_z(vo_position, yaw)
        return cls(yaw, tuple(e - r for e, r in zip(ekf_position, rotated)))

    def position(self, vo_position):
        rotated = rotate_z(vo_position, self.yaw)
        return tuple(r + t for r, t in zip(rotated, self.translation))

    def orientation(self, vo_q):
        return quat_mul(quat_yaw(self.yaw), vo_q)

    def velocity(self, vo_velocity_world):
        return rotate_z(vo_velocity_world, self.yaw)


@dataclass
class Gate:
    alignment: Alignment | None = None
    last_position: tuple | None = None
    last_stamp: float | None = None
    stable: int = 0
    lost: bool = True
    counts: dict = field(default_factory=lambda: dict(accepted=0, lost=0, stale=0, jump=0, gap=0,
                                                       unaligned=0, realigned=0))

    def offer(self, stamp, now, vo_position, vo_q, covariance_xx, ekf_pose=None, vehicle_still=False):
        """Return the local-frame pose to publish, or None with the reason counted.

        ``ekf_pose`` = (position, quaternion) of EKF2 at ``stamp`` (needed to
        (re)align); ``vehicle_still`` allows the very first alignment only when
        the vehicle is not moving.
        """
        if covariance_xx >= LOST_COVARIANCE or (vo_q == (0.0, 0.0, 0.0, 0.0)):
            self.counts['lost'] += 1
            self.lost, self.stable, self.last_position = True, 0, None
            return None
        if now - stamp > MAX_AGE_S:
            self.counts['stale'] += 1
            return None
        if not self.lost and self.last_stamp is not None and stamp - self.last_stamp > MAX_GAP_S:
            # A long gap makes any jump plausible: never trust it, realign.
            self.counts['gap'] += 1
            self.lost, self.stable, self.last_position = True, 0, None
        if self.lost:
            self.stable += 1
            first = self.alignment is None
            ready = self.stable >= REALIGN_STABLE_SAMPLES and ekf_pose is not None and (vehicle_still or not first)
            if not ready:
                self.counts['unaligned'] += 1
                return None
            self.alignment = Alignment.from_pair(ekf_pose[0], ekf_pose[1], vo_position, vo_q)
            self.lost = False
            self.last_position, self.last_stamp = None, None
            if not first:
                self.counts['realigned'] += 1
        local = self.alignment.position(vo_position)
        if self.last_position is not None and self.last_stamp is not None:
            dt = max(1e-3, stamp - self.last_stamp)
            if math.dist(local, self.last_position) > max(MIN_STEP_ALLOWANCE_M, MAX_SPEED_MPS * dt):
                self.counts['jump'] += 1
                # Treat as a loss: realign against EKF2 after stable tracking.
                self.lost, self.stable, self.last_position = True, 0, None
                return None
        self.last_position, self.last_stamp = local, stamp
        self.counts['accepted'] += 1
        return local, self.alignment.orientation(vo_q)
