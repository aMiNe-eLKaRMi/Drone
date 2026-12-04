"""Battery reserve calculation using the planned return time and SITL model."""
import math


# Detour factor applied to the straight-line distance from the current pose
# to H when estimating the live return reserve. Measured checked returns were
# 1.14x (B12->H, 120.7 m for 106 m); 1.5x keeps a conservative margin.
LIVE_RETURN_DETOUR_FACTOR = 1.5


def live_return_reserve_s(position, home, speed_mps, planned_reserve_s=None):
    """Return reserve from the vehicle's current pose, never below the plan.

    The preflight reserve is computed from the sortie's last planned point.
    A sortie ended by the battery gate can be farther from H than that point.
    """
    import math as _m
    planned = float(planned_reserve_s) if planned_reserve_s is not None else 0.0
    speed = float(speed_mps)
    if position is None or not _m.isfinite(speed) or speed <= 0:
        return planned if planned_reserve_s is not None else None
    live = LIVE_RETURN_DETOUR_FACTOR*_m.dist(tuple(position), tuple(home))/speed + 20.0
    return max(planned, live, 45.0)


# Host memory reserve (MemAvailable + SwapFree) below which a sortie returns.
# The Gazebo server grows ~300-430 MB/min during a flight (measured 26-28
# Nov); late in long sorties the host exhausted swap and the starved pose
# streams forced AUTO.LAND away from H during the return (32.8 m, 25.2 m).
# 2.5 GB leaves ~7 min at that rate for a 2-3 min return.
HOST_MEMORY_RETURN_RESERVE_MB = 2500.0


def host_memory_headroom_mb(meminfo_text):
    """MemAvailable + SwapFree in MB from /proc/meminfo text, or None."""
    values = {}
    for line in meminfo_text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].rstrip(':') in ('MemAvailable', 'SwapFree'):
            try:
                values[parts[0].rstrip(':')] = float(parts[1]) / 1024.0
            except ValueError:
                return None
    if 'MemAvailable' not in values:
        return None
    return values['MemAvailable'] + values.get('SwapFree', 0.0)


def return_trigger_percent(nominal_percent, critical_percent, return_reserve_s,
                           simulated_drain_s, margin_s=0.0):
    """Return before the critical floor when the planned trip needs reserve.

    ``SIM_BAT_DRAIN`` is PX4's seconds from full to empty while armed.  The
    nominal threshold stays unchanged; this only raises it when the active
    sortie's collision-checked return reserve needs more charge.
    """
    nominal = float(nominal_percent)
    critical = float(critical_percent)
    if simulated_drain_s is None or return_reserve_s is None:
        if not math.isfinite(nominal) or not math.isfinite(critical) or not 0 < critical < nominal <= 100:
            raise ValueError('Invalid battery thresholds')
        return nominal
    values = (nominal, critical, float(return_reserve_s),
              float(simulated_drain_s), float(margin_s))
    if not all(math.isfinite(value) for value in values):
        raise ValueError('Battery reserve inputs must be finite')
    reserve, drain, margin = values[2:]
    if not 0 < critical < nominal <= 100 or reserve < 0 or drain <= 0 or margin < 0:
        raise ValueError('Invalid battery reserve inputs')
    reserve_threshold = critical + (reserve + margin) * 100.0 / drain
    return min(100.0, max(nominal, reserve_threshold))


# Physical RAM (MemAvailable alone) below which a sortie returns. Counting
# free swap as headroom hid the danger: on 29 Nov (run 154313) the kernel
# started swapping at ~3.4 GB available and direct reclaim at ~2.4 GB stalled
# the PX4 stream for 2 s, while available+swap was still ~5.7 GB. Gazebo grows
# ~330 MB/min, so 3.5 GB leaves the return time before swapping begins.
HOST_MEMORY_AVAILABLE_RETURN_MB = 3500.0


def host_memory_available_mb(meminfo_text):
    """MemAvailable in MB from /proc/meminfo text, or None."""
    for line in meminfo_text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == 'MemAvailable:':
            try:
                return float(parts[1]) / 1024.0
            except ValueError:
                return None
    return None
