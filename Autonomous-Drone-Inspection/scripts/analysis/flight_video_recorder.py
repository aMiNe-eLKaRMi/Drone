#!/usr/bin/env python3
"""Lightweight inspection flight video, encoded while flying.

The raw RGB stream is deliberately not written to the bag (UAS_RECORD_RAW_CAMERA=0:
~11 MB/s, it loaded WSL during flights), so no MP4 could ever be exported. This
node keeps only a downscaled copy (default 640x360, camera rate) and pipes it
to ffmpeg/libx264 at low priority. The file is a fragmented MP4 while
recording (still readable after an interruption) and is remuxed with
``+faststart`` on SIGINT. ``video_status.json`` always states the truth:
recording, finalizing, available (with frames/duration checked by ffprobe)
or failed with its cause. A video is never announced without a checked file.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time


def write_status(status_path, **fields):
    # Positional-only target: a status field is legitimately named "path"
    # (29 Nov run 154313 crashed here after encoding 2,874 frames).
    fields['updated_at'] = time.time()
    tmp = Path(str(status_path)+'.tmp')
    tmp.write_text(json.dumps(fields, indent=2)+'\n')
    tmp.replace(status_path)


def probe(path):
    """(frames, duration_s) of a finished MP4, decoded by ffprobe."""
    out = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
                          '-show_entries', 'stream=nb_read_frames:format=duration', '-of', 'json', str(path)],
                         capture_output=True, text=True, timeout=120)
    if out.returncode:
        raise RuntimeError('ffprobe: '+out.stderr.strip()[:300])
    data = json.loads(out.stdout)
    frames = int((data.get('streams') or [{}])[0].get('nb_read_frames') or 0)
    duration = float((data.get('format') or {}).get('duration') or 0.)
    return frames, duration


def finalize(part, final, status, frames_written, started, reason=None):
    write_status(status, state='finalizing', frames_written=frames_written, started_at=started)
    try:
        if not part.exists() or part.stat().st_size == 0 or frames_written == 0:
            raise RuntimeError(reason or 'aucune image caméra reçue pendant le vol')
        remux = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(part), '-c', 'copy',
                                '-movflags', '+faststart', str(final)], capture_output=True, text=True, timeout=600)
        if remux.returncode:
            raise RuntimeError('remux MP4 échoué : '+remux.stderr.strip()[:300])
        frames, duration = probe(final)
        if frames <= 0 or duration <= 0:
            raise RuntimeError(f'fichier vidéo vide (images={frames}, durée={duration:.2f}s)')
        part.unlink(missing_ok=True)
        write_status(status, state='available', path=final.name, frames=frames, duration_s=round(duration, 2),
                     size_bytes=final.stat().st_size, started_at=started, interrupted=bool(reason), note=reason)
        return 0
    except Exception as exc:
        write_status(status, state='failed', reason=str(exc)[:500], frames_written=frames_written,
                     started_at=started, partial=part.name if part.exists() else None)
        return 1


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--status', type=Path, required=True)
    p.add_argument('--topic', default='/camera/color/image_raw')
    p.add_argument('--width', type=int, default=640)
    p.add_argument('--fps', type=float, default=4.)
    a = p.parse_args()
    try:
        os.nice(10)   # never compete with PX4/MAVROS
    except OSError:
        pass
    part = a.output.with_suffix('.part.mp4')
    started = time.time()
    write_status(a.status, state='recording', started_at=started, frames_written=0)

    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image
    import numpy as np
    import cv2

    rclpy.init()
    node = rclpy.create_node('flight_video_recorder')
    state = dict(proc=None, size=None, frames=0, error=None)
    lock = threading.Lock()

    def start(width, height):
        h = int(round(a.width*height/width/2))*2
        state['size'] = (a.width, h)
        state['proc'] = subprocess.Popen(
            ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{a.width}x{h}',
             '-r', str(a.fps), '-i', '-', '-c:v', 'libx264', '-preset', 'ultrafast', '-tune', 'zerolatency',
             '-pix_fmt', 'yuv420p', '-g', str(max(1, int(a.fps*2))),
             '-movflags', '+frag_keyframe+empty_moov+default_base_moof', str(part)],
            stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def on_image(msg):
        with lock:
            if state['error']:
                return
            try:
                if msg.encoding not in ('rgb8', 'bgr8'):
                    raise RuntimeError(f'encodage caméra non pris en charge : {msg.encoding}')
                frame = np.frombuffer(msg.data, np.uint8).reshape(msg.height, msg.step)[:, :msg.width*3]
                frame = frame.reshape(msg.height, msg.width, 3)
                if msg.encoding == 'rgb8':
                    frame = frame[:, :, ::-1]
                if state['proc'] is None:
                    start(msg.width, msg.height)
                small = cv2.resize(frame, state['size'], interpolation=cv2.INTER_AREA)
                state['proc'].stdin.write(np.ascontiguousarray(small).tobytes())
                state['frames'] += 1
                if state['frames'] % 40 == 0:
                    write_status(a.status, state='recording', started_at=started, frames_written=state['frames'])
            except Exception as exc:
                state['error'] = f'{type(exc).__name__}: {exc}'

    node.create_subscription(Image, a.topic, on_image, qos_profile_sensor_data)
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    while not stop.is_set() and rclpy.ok():
        rclpy.spin_once(node, timeout_sec=.2)
    with lock:
        proc = state['proc']
        if proc:
            try:
                proc.stdin.close()
                proc.wait(timeout=120)
            except Exception as exc:
                state['error'] = state['error'] or f'arrêt ffmpeg : {exc}'
            if proc.returncode not in (0, None) and not state['error']:
                state['error'] = 'ffmpeg : '+proc.stderr.read().decode(errors='replace')[:300]
    node.destroy_node()
    rclpy.try_shutdown()
    sys.exit(finalize(part, a.output, a.status, state['frames'], started, state['error']))


if __name__ == '__main__':
    main()
