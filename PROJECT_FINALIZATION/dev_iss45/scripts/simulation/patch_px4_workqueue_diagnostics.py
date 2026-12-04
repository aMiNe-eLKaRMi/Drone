#!/usr/bin/env python3
"""Add bounded sensor noise sampling and heartbeat diagnostics to PX4 SITL.

PX4-Autopilot lives in a persistent Docker volume rather than this repository.
This idempotent patch is applied there before the SITL binary is rebuilt. It
does not change flight limits, estimator settings, or sensor noise parameters.
"""
import argparse
import shutil
from pathlib import Path


MODULES = {
    "sensor_gps_sim": "src/modules/simulation/sensor_gps_sim/SensorGpsSim.cpp",
    "sensor_mag_sim": "src/modules/simulation/sensor_mag_sim/SensorMagSim.cpp",
    "sensor_baro_sim": "src/modules/simulation/sensor_baro_sim/SensorBaroSim.cpp",
    "battery_simulator": "src/modules/simulation/battery_simulator/BatterySimulator.cpp",
}

RNG_OLD = """\t\tdo {
\t\t\tfloat U1 = (float)rand() / (float)RAND_MAX;
\t\t\tfloat U2 = (float)rand() / (float)RAND_MAX;
\t\t\tV1 = 2.0f * U1 - 1.0f;
\t\t\tV2 = 2.0f * U2 - 1.0f;
\t\t\tS = V1 * V1 + V2 * V2;
\t\t} while (S >= 1.0f || fabsf(S) < 1e-8f);
"""
RNG_NEW = """\t\tbool accepted = false;
\t\tfor (int attempt = 0; attempt < 64; ++attempt) {
\t\t\tfloat U1 = (float)rand() / (float)RAND_MAX;
\t\t\tfloat U2 = (float)rand() / (float)RAND_MAX;
\t\t\tV1 = 2.0f * U1 - 1.0f;
\t\t\tV2 = 2.0f * U2 - 1.0f;
\t\t\tS = V1 * V1 + V2 * V2;
\t\t\tif (S < 1.0f && fabsf(S) >= 1e-8f) {
\t\t\t\taccepted = true;
\t\t\t\tbreak;
\t\t\t}
\t\t}

\t\tif (!accepted) {
\t\t\tPX4_WARN("[SIM_WORKQUEUE] Gaussian noise sample rejected after 64 attempts");
\t\t\treturn 0.f;
\t\t}
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--px4-root", type=Path, required=True)
    parser.add_argument("--backup-dir", type=Path)
    args = parser.parse_args()
    changed = []
    for module, relative in MODULES.items():
        path = args.px4_root / relative
        text = path.read_text()
        marker = f"[SIM_WORKQUEUE] begin module={module}"
        if marker in text:
            continue

        if args.backup_dir:
            backup = args.backup_dir / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)

        if module != "battery_simulator":
            if text.count(RNG_OLD) != 1:
                raise SystemExit(f"Unexpected RNG code in {path}; refusing to patch")
            text = text.replace(RNG_OLD, RNG_NEW, 1)

        begin = "\tperf_begin(_loop_perf);\n"
        end = "\tperf_end(_loop_perf);\n"
        if text.count(begin) != 1 or text.count(end) != 1:
            raise SystemExit(f"Unexpected work item structure in {path}; refusing to patch")
        text = text.replace(begin, begin + f"""\tstatic hrt_abstime last_begin_log = 0;
\tconst hrt_abstime begin_now = hrt_absolute_time();
\tif (begin_now - last_begin_log >= 5000000) {{
\t\tlast_begin_log = begin_now;
\t\tPX4_INFO("[SIM_WORKQUEUE] begin module={module}");
\t}}
""", 1)
        text = text.replace(end, f"""\tstatic hrt_abstime last_end_log = 0;
\tconst hrt_abstime end_now = hrt_absolute_time();
\tif (end_now - last_end_log >= 5000000) {{
\t\tlast_end_log = end_now;
\t\tPX4_INFO("[SIM_WORKQUEUE] end module={module}");
\t}}
{end}""", 1)
        path.write_text(text)
        changed.append(module)

    # gz_bridge waits only 10 000 x 1 ms for Gazebo's first clock after the
    # spawn. Spawning x500_depth initialises the GPU depth camera, which can
    # stall simulation steps longer than that ("timed out waiting for clock
    # message", 27 Nov runs 231953, 232149, 232333). Wait up to 120 s; PX4
    # still requires a real clock message before starting.
    bridge = args.px4_root / "src/modules/simulation/gz_bridge/GZBridge.cpp"
    text = bridge.read_text()
    old_wait, new_wait = "int sleep_count_limit = 10000;", "int sleep_count_limit = 120000;"
    if new_wait not in text:
        if text.count(old_wait) != 1:
            raise SystemExit(f"Unexpected gz_bridge clock wait in {bridge}; refusing to patch")
        if args.backup_dir:
            backup = args.backup_dir / "src/modules/simulation/gz_bridge/GZBridge.cpp"
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bridge, backup)
        bridge.write_text(text.replace(old_wait, new_wait, 1))
        changed.append("gz_bridge_clock_wait")

    print("PX4_WORKQUEUE_PATCH=applied:" + ",".join(changed) if changed else "PX4_WORKQUEUE_PATCH=already_applied")


if __name__ == "__main__":
    main()
