"""Fail explicitly instead of silently changing YOLO's inference backend."""
def require_rtx(torch, device='cuda:0', expected='RTX 4060'):
    available = bool(torch.cuda.is_available())
    print(f'[GPU] CUDA available: {available}', flush=True)
    if device != 'cuda:0':
        raise RuntimeError(f'YOLO requires device=cuda:0; received {device}')
    if not available:
        raise RuntimeError('CUDA unavailable: check Docker NVIDIA device reservation, driver and CUDA PyTorch build')
    name = torch.cuda.get_device_name(0)
    print(f'[GPU] Device: {name}', flush=True)
    if expected.lower() not in name.lower():
        raise RuntimeError(f'Expected {expected}, received {name}; check NVIDIA_GPU_ID')
    torch.cuda.set_device(0)
    print('[YOLO] Device: cuda:0', flush=True)
    return name
