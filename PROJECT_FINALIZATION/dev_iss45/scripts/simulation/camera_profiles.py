#!/usr/bin/env python3
"""Configure the actual PX4 RGB-D model, leaving its extrinsics and mass intact."""
import argparse
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET


def settings(camera='inspection', quality='fluide'):
    if camera not in ('inspection', 'exploration', 'reference'):
        raise ValueError('camera must be inspection, exploration or reference')
    if quality not in ('fluide', 'qualite'):
        raise ValueError('quality must be fluide or qualite')
    # Keep full inspection-image resolution while limiting the RGB-D sensor
    # workload. A 4 Hz cloud still leaves a wide margin under the unchanged
    # 2.5 s freshness guard, and avoids saturating the WSL ROS/Gazebo pipeline
    # with 22 MB PointCloudPacked messages at 8 Hz.
    width, height, hz = (1280, 720, 4) if quality == 'fluide' else (1920, 1080, 5)
    hfov = math.radians(100 if camera == 'exploration' else 75)
    if camera == 'reference':
        width, height, hz, hfov = 640, 480, 10, 1.204
    focal = width / (2 * math.tan(hfov / 2))
    return dict(camera=camera, quality=quality, width=width, height=height,
                horizontal_fov=hfov, update_rate=hz, near=.1, far=19.1 if camera == 'reference' else 150.,
                depth_far=19.1, anti_aliasing=4,
                fx=focal, fy=focal, cx=width/2, cy=height/2,
                yolo_image_size=640 if quality == 'fluide' else 1280)


def configure(source, output, cfg):
    tree = ET.parse(source)
    sensor = tree.find(".//sensor[@name='rgbd_camera']")
    if sensor is None or sensor.get('type') != 'rgbd_camera':
        raise ValueError('Expected the synchronized x500_depth RGB-D sensor')
    def set_value(parent, path, value):
        for part in path.split('/'):
            child = parent.find(part)
            if child is None:
                child = ET.SubElement(parent, part)
            parent = child
        parent.text = str(value)
    for path, value in {
        'update_rate': cfg['update_rate'],
        'camera/horizontal_fov': cfg['horizontal_fov'],
        'camera/image/width': cfg['width'], 'camera/image/height': cfg['height'],
        'camera/clip/near': cfg['near'], 'camera/clip/far': cfg['far'],
        'camera/depth_camera/clip/near': cfg['near'],
        'camera/depth_camera/clip/far': cfg['depth_far'],
        'camera/anti_aliasing': cfg['anti_aliasing'],
    }.items():
        set_value(sensor, path, value)
    # Gazebo derives CameraInfo from this same RGB-D camera. Do not inject
    # hand-written intrinsics or rotate the sensor without updating ROS TF.
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tree.write(output, encoding='unicode')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--camera', choices=['inspection', 'exploration', 'reference'], default='inspection')
    p.add_argument('--quality', choices=['fluide', 'qualite'], default='fluide')
    p.add_argument('--source', type=Path)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    cfg = settings(a.camera, a.quality)
    if a.source or a.output:
        if not (a.source and a.output):
            p.error('--source and --output are required together')
        configure(a.source, a.output, cfg)
    print(json.dumps(cfg, indent=2))


if __name__ == '__main__':
    main()
