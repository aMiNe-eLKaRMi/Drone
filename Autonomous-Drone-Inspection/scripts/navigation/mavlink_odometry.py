"""MAVLink 2 ODOMETRY (331) carrying only a body-frame velocity.

The simulation image has no mavros_extras, hence no MAVROS `odometry` plugin:
nothing ever subscribed to /uas1/odometry/out (3 Dec 2026, ULog: no
vehicle_visual_odometry). The frame is encoded here and sent through the
MAVROS router topic /uas1/mavlink_sink, which forwards it to PX4.

Velocity only (pose NaN): no frame alignment is needed, so a tracking reset
of the visual odometry can never move the EKF2 position or height.
"""
import math
import struct

MSGID, LENGTH, CRC_EXTRA = 331, 233, 91
MAV_FRAME_LOCAL_FRD, MAV_FRAME_BODY_FRD = 20, 12
MAV_ESTIMATOR_TYPE_VISION = 2
SYSTEM_ID, COMPONENT_ID = 1, 197  # MAV_COMP_ID_VISUAL_INERTIAL_ODOMETRY
MAGIC_V2 = 0xFD


def x25(data, crc=0xFFFF):
    for byte in data:
        tmp = (byte ^ (crc & 0xFF)) & 0xFF
        tmp = (tmp ^ (tmp << 4)) & 0xFF
        crc = ((crc >> 8) ^ (tmp << 8) ^ (tmp << 3) ^ (tmp >> 4)) & 0xFFFF
    return crc


def payload(time_usec, velocity_flu, variance, reset_counter):
    """``velocity_flu``: ROS body frame (x forward, y left, z up), m/s."""
    if not all(math.isfinite(v) for v in (*velocity_flu, variance)) or variance <= 0:
        raise ValueError('Finite velocity and positive variance required')
    vx, vy, vz = velocity_flu
    nan = math.nan
    covariance = [0.]*21
    covariance[0] = covariance[6] = covariance[11] = variance
    return struct.pack('<Q3f4f3f3f21f21f4Bb', time_usec, nan, nan, nan, nan, nan, nan, nan,
                       vx, -vy, -vz, nan, nan, nan, *([nan]*21), *covariance,
                       MAV_FRAME_LOCAL_FRD, MAV_FRAME_BODY_FRD, reset_counter & 0xFF,
                       MAV_ESTIMATOR_TYPE_VISION, 100)


def frame(body, seq):
    """Fields of a mavros_msgs/Mavlink message for ``body``."""
    header = struct.pack('<BBBBBB', len(body), 0, 0, seq & 0xFF, SYSTEM_ID, COMPONENT_ID)
    crc = x25(header + MSGID.to_bytes(3, 'little') + body + bytes([CRC_EXTRA]))
    padded = body + b'\0'*(-len(body) % 8)
    return dict(framing_status=1, magic=MAGIC_V2, len=len(body), incompat_flags=0, compat_flags=0,
                seq=seq & 0xFF, sysid=SYSTEM_ID, compid=COMPONENT_ID, msgid=MSGID, checksum=crc,
                payload64=list(struct.unpack(f'<{len(padded)//8}Q', padded)))
