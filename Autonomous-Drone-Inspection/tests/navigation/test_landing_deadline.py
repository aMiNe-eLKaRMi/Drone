"""ISS-72: the landing deadline must hold even when native code never returns."""
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_kernel_alarm_ends_a_process_blocked_in_native_code():
    code = ("import signal,ctypes;signal.signal(signal.SIGALRM,signal.SIG_DFL);signal.alarm(1);"
            "libc=ctypes.PyDLL(None);\nwhile True: libc.usleep(100000)")
    result = subprocess.run([sys.executable, '-c', code], timeout=10)
    assert result.returncode == -signal.SIGALRM


def test_landing_uses_the_kernel_alarm_and_a_udp_only_profile():
    source = (ROOT/'scripts/navigation/land_and_wait.py').read_text()
    assert 'signal.signal(signal.SIGALRM, signal.SIG_DFL)' in source
    launcher = (ROOT/'scripts/run_full_inspection.sh').read_text()
    line = next(x for x in launcher.splitlines() if 'land_and_wait.py --timeout 120' in x)
    assert 'fastdds_udp_only.xml' in line and 'timeout -k 10 160' in line
    profile = (ROOT/'docker/fastdds_udp_only.xml').read_text()
    assert 'UDPv4' in profile and '<type>SHM' not in profile
