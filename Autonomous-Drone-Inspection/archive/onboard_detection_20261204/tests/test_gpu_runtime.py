"""Archived with gpu_runtime.py (onboard YOLO removed on 4 Dec. 2026). Not collected."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from gpu_runtime import require_rtx


def test_cuda_and_rtx_are_mandatory():
    torch = SimpleNamespace(cuda=Mock())
    torch.cuda.is_available.return_value = True
    torch.cuda.get_device_name.return_value = 'NVIDIA GeForce RTX 4060 Laptop GPU'
    assert 'RTX 4060' in require_rtx(torch)
    torch.cuda.set_device.assert_called_with(0)
    with pytest.raises(RuntimeError): require_rtx(torch, 'cpu')
    torch.cuda.get_device_name.return_value = 'Another GPU'
    with pytest.raises(RuntimeError): require_rtx(torch)
    torch.cuda.is_available.return_value = False
    with pytest.raises(RuntimeError): require_rtx(torch)


