"""Gating of RTAB-Map visual velocity before EKF2 fusion (no ROS, no truth)."""
import math
from dataclasses import dataclass, field

LOST_COVARIANCE = 9999.0
MAX_AGE_S = 0.5
MAX_SPEED_MPS = 6.0      # inspection flies at 1-1.5 m/s; beyond is a tracking glitch
MAX_STEP_MPS = 2.0       # between consecutive accepted samples
WARMUP_SAMPLES = 2       # after a loss the first velocity spans the reset itself
MAX_GAP_S = 1.0
VARIANCE_FLOOR = 0.01    # (0.1 m/s)^2
# ponytail: constant floor; tune it from EKF2 innovations if fusion is promoted.


@dataclass
class VelocityGate:
    last_stamp: float | None = None
    last_velocity: tuple | None = None
    good: int = 0
    counts: dict = field(default_factory=lambda: dict(
        accepted=0, lost=0, stale=0, warmup=0, speed=0, jump=0, gap=0, order=0))

    def _drop(self, reason, restart=True):
        self.counts[reason] += 1
        if restart:
            self.good, self.last_velocity = 0, None

    def offer(self, stamp, now, velocity, pose_covariance, twist_covariance):
        """Variance to send with ``velocity``, or None (reason counted)."""
        if (not all(math.isfinite(v) for v in (*velocity, pose_covariance, twist_covariance))
                or pose_covariance >= LOST_COVARIANCE or twist_covariance >= LOST_COVARIANCE):
            return self._drop('lost')
        if self.last_stamp is not None and stamp <= self.last_stamp:
            return self._drop('order', restart=False)
        if now - stamp > MAX_AGE_S:
            return self._drop('stale', restart=False)
        gap = self.last_stamp is not None and stamp - self.last_stamp > MAX_GAP_S
        self.last_stamp = stamp
        if gap:
            return self._drop('gap')
        if math.dist(velocity, (0., 0., 0.)) > MAX_SPEED_MPS:
            return self._drop('speed')
        if self.last_velocity is not None and math.dist(velocity, self.last_velocity) > MAX_STEP_MPS:
            return self._drop('jump')
        self.good, self.last_velocity = self.good + 1, velocity
        if self.good <= WARMUP_SAMPLES:
            return self._drop('warmup', restart=False)
        self.counts['accepted'] += 1
        return max(VARIANCE_FLOOR, twist_covariance)
