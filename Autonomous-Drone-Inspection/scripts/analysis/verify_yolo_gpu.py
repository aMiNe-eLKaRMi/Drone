#!/usr/bin/env python3
"""Run inside uas_sim with its ROS environment sourced; holds CUDA for monitoring."""
import argparse
import json
import os
import time
from pathlib import Path

import cv2
import torch
from uas_earthen_inspection.detection_node import YOLOv11Detector

parser = argparse.ArgumentParser()
parser.add_argument('--image', required=True)
parser.add_argument('--weights', default='models/yolo/yolo_earthen_v11.pt')
parser.add_argument('--seconds', type=float, default=20)
args = parser.parse_args()
assert torch.cuda.is_available(), 'CUDA unavailable'
name = torch.cuda.get_device_name(0)
assert 'RTX 4060' in name, f'Unexpected GPU: {name}'
print(json.dumps({'pid': os.getpid(), 'torch': torch.__version__, 'cuda': torch.version.cuda,
                  'available': torch.cuda.is_available(), 'count': torch.cuda.device_count(),
                  'device': 'cuda:0', 'name': name,
                  'properties': str(torch.cuda.get_device_properties(0))}), flush=True)
image = cv2.imread(str(Path(args.image)))
assert image is not None, args.image
model = YOLOv11Detector(args.weights, device='cuda:0', gpu_name='RTX 4060')
assert model.model is not None, 'YOLO load failed'
# Call the same backend as the ROS node; check actual model and result devices too.
detections = model.detect(image)
assert next(model.model.model.parameters()).device == torch.device('cuda:0')
result = model.model.predict(image, device='cuda:0', verbose=False)[0]
assert result.boxes.data.device.type == 'cuda'
print(json.dumps({'model_device': str(model.model.device), 'result_device': str(result.boxes.data.device),
                  'detections': detections, 'allocated_bytes': torch.cuda.memory_allocated(0),
                  'status': 'inference_passed'}), flush=True)
end = time.monotonic() + args.seconds
iterations = 0
while time.monotonic() < end:
    model.model.predict(image, device='cuda:0', verbose=False)
    iterations += 1
torch.cuda.synchronize()
print(json.dumps({'status': 'passed', 'iterations': iterations}), flush=True)
