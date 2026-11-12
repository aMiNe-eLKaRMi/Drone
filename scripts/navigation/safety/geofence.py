"""Inclusive physical bounds and inset flight bounds in metres (ENU)."""
import math


def command_geofence(config):
    """Reserve tracking error inside the physical/recovery safety envelope."""
    bounds = dict(config['geofence'])
    bounds['safety_margin'] += config['navigation'].get('tracking_margin', 0.)
    return Geofence(bounds)


class Geofence:
    def __init__(self, config):
        self.low = tuple(float(config['min_' + a]) for a in 'xyz')
        self.high = tuple(float(config['max_' + a]) for a in 'xyz')
        self.margin = float(config['safety_margin'])
        if (not all(math.isfinite(v) for v in (*self.low, *self.high, self.margin))
                or self.margin < 0 or any(b - a <= 2 * self.margin for a, b in zip(self.low, self.high))):
            raise ValueError('Invalid geofence or empty inset safety zone')
        self.safe_low = tuple(v + self.margin for v in self.low)
        self.safe_high = tuple(v - self.margin for v in self.high)

    def contains(self, point, safe=False):
        lo, hi = (self.safe_low, self.safe_high) if safe else (self.low, self.high)
        return len(point) == 3 and all(math.isfinite(v) and a <= v <= b for v, a, b in zip(point, lo, hi))

    def clamp(self, point):
        if len(point) != 3 or not all(math.isfinite(v) for v in point):
            raise ValueError('Nonfinite waypoint')
        return tuple(max(a, min(v, b)) for v, a, b in zip(point, self.safe_low, self.safe_high))
