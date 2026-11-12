#!/usr/bin/env python3
"""Run after sourcing the installed ROS workspace inside the simulation container."""
import json
import torch
from uas_earthen_inspection.gpu_runtime import require_rtx

name = require_rtx(torch)
x = torch.ones((16,16), device='cuda:0')
y = x @ x
torch.cuda.synchronize()
assert y.device.type == 'cuda'
print(json.dumps(dict(cuda_available=True, device='cuda:0', name=name,
                      torch=torch.__version__, cuda=torch.version.cuda, tensor_device=str(y.device))))
