#!/usr/bin/env python3
"""Fail closed unless Ogre's active renderer is the one requested.

gpu (default): the requested NVIDIA RTX, never a software rasterizer.
software (explicit UAS_GZ_RENDERER=software, ISS-02 mitigation): llvmpipe,
never a GPU device, so a silent fallback either way stops before navigation.
"""
import argparse
import re
import sys
from pathlib import Path


ACTIVE_RENDERER = re.compile(r"(?:GL_RENDERER\s*=|Device Name:)\s*(.+)", re.IGNORECASE)


def active_renderers(log_text):
    """Return explicit GL renderer/device lines, ignoring EGL candidates."""
    return [match.group(1).strip() for line in log_text.splitlines()
            if (match := ACTIVE_RENDERER.search(line))]


def require_rtx_renderer(log_text, expected="RTX 4060"):
    renderers = active_renderers(log_text)
    if not renderers:
        raise RuntimeError("Ogre active GL renderer is not reported in ogre2.log")
    software = [name for name in renderers
                if any(token in name.lower() for token in ("llvmpipe", "softpipe", "software rasterizer"))]
    if software:
        raise RuntimeError("Gazebo camera renderer is software: " + "; ".join(software))
    matching = [name for name in renderers if expected.lower() in name.lower()]
    if not matching:
        raise RuntimeError(
            f"Gazebo camera renderer does not identify {expected}: " + "; ".join(renderers))
    return matching[-1]


SOFTWARE_TOKENS = ("llvmpipe", "softpipe", "software rasterizer")


def require_software_renderer(log_text):
    renderers = active_renderers(log_text)
    if not renderers:
        raise RuntimeError("Ogre active GL renderer is not reported in ogre2.log")
    hardware = [name for name in renderers if not any(t in name.lower() for t in SOFTWARE_TOKENS)]
    if hardware:
        raise RuntimeError("software rendering was requested but Gazebo uses: " + "; ".join(hardware))
    return renderers[-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--expected", default="RTX 4060")
    parser.add_argument("--mode", choices=("gpu", "software"), default="gpu")
    args = parser.parse_args()
    try:
        text = args.log.read_text(errors="replace")
        renderer = require_software_renderer(text) if args.mode == "software" else require_rtx_renderer(text, args.expected)
    except (OSError, RuntimeError) as exc:
        print(f"[GAZEBO_GPU_RENDERER] ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"[GAZEBO_GPU_RENDERER] ACTIVE ({args.mode}): {renderer}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
