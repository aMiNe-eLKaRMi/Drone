"""Every node installed with install(PROGRAMS) must be executable.

With colcon --symlink-install the libexec entry is a symlink to the source
file: without the executable bit, ros2 launch reports the node as missing
(regression seen on 4 Dec. 2026 with capture_validation_node.py).
"""
import os
import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]


def test_installed_programs_are_executable_python_scripts():
    cmake = (PACKAGE / 'CMakeLists.txt').read_text()
    block = re.search(r'install\(PROGRAMS(.*?)DESTINATION', cmake, re.S)
    assert block, 'install(PROGRAMS ...) block not found'
    programs = [line.strip() for line in block.group(1).splitlines() if line.strip()]
    assert any(p.endswith('capture_validation_node.py') for p in programs)
    for program in programs:
        path = PACKAGE / program
        assert path.is_file(), program
        assert os.access(path, os.X_OK), f'{program} is not executable (chmod 755)'
        assert path.read_text().startswith('#!/usr/bin/env python3'), program
