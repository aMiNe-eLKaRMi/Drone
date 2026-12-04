"""Pure NumPy helpers for projecting ROS depth pixels into optical-frame xyz."""
import numpy as np


PIXEL_STRIDE = 4


def depth_array_from_image(msg):
    """Return a strided view in meters while respecting row padding/endian."""
    if msg.encoding == '32FC1':
        dtype = np.dtype('>f4' if msg.is_bigendian else '<f4')
        scale = 1.0
    elif msg.encoding in ('16UC1', 'mono16'):
        dtype = np.dtype('>u2' if msg.is_bigendian else '<u2')
        scale = 0.001
    else:
        raise ValueError(f'unsupported depth encoding: {msg.encoding}')
    itemsize = dtype.itemsize
    if msg.step < msg.width * itemsize or len(msg.data) < msg.step * msg.height:
        raise ValueError('depth image data is shorter than width/height/step')
    raw = np.ndarray((msg.height, msg.width), dtype=dtype,
                     buffer=msg.data, strides=(msg.step, itemsize))
    return raw.astype(np.float32, copy=False) * scale


def project_depth(depth_m, fx, fy, cx, cy, stride=PIXEL_STRIDE):
    """Project a regular pixel grid to optical-frame xyz, marking invalids NaN."""
    if stride < 1 or not np.isfinite([fx, fy, cx, cy]).all() or fx <= 0 or fy <= 0:
        raise ValueError('invalid stride or camera intrinsics')
    depth_m = np.asarray(depth_m, dtype=np.float32)
    if depth_m.ndim != 2:
        raise ValueError('depth image must be a 2D array')
    sampled = depth_m[::stride, ::stride]
    rows = np.arange(0, depth_m.shape[0], stride, dtype=np.float32)
    cols = np.arange(0, depth_m.shape[1], stride, dtype=np.float32)
    z = sampled.copy()
    valid = np.isfinite(z) & (z > 0.0)
    x = ((cols[None, :] - cx) / fx) * z
    y = ((rows[:, None] - cy) / fy) * z
    x[~valid] = np.nan
    y[~valid] = np.nan
    z[~valid] = np.nan
    return np.stack((x, y, z), axis=-1).astype(np.float32, copy=False)


def xyz_to_bytes(xyz):
    """Encode float xyz tuples as the standard 12-byte PointCloud2 layout."""
    return np.ascontiguousarray(xyz, dtype=np.float32).reshape(-1, 3).tobytes()
