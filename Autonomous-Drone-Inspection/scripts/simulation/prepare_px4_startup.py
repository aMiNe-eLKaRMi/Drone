#!/usr/bin/env python3
"""Generate a run-owned PX4 startup; never edit the cached firmware startup.

Height reference is reboot-required, so select it after airframe defaults and
before the single EKF2 start. No gain, arming check or flight limit is changed.
"""
import argparse
from pathlib import Path
import re


def _replace_broken_timeout_scaling(text):
    """Avoid PX4's rcS dependency on `bc`, which is absent in the SITL image."""
    pattern = re.compile(
        r'(?ms)^# Adapt timeout parameters if simulation runs faster or slower than realtime\.\n'
        r'if \[ -n "\$PX4_SIM_SPEED_FACTOR" \]; then\n.*?^fi\n'
    )
    matches = list(pattern.finditer(text))
    if not matches:
        return text
    if len(matches) != 1:
        raise ValueError('Expected exactly one PX4 simulation-timeout block; refusing to guess')
    replacement = '''# Adapt timeout parameters if simulation runs faster or slower than realtime.
if [ -n "$PX4_SIM_SPEED_FACTOR" ]; then
	COM_DL_LOSS_T_LONGER=$(python3 -c 'import sys; print(f"{float(sys.argv[1]) * 10:g}")' "$PX4_SIM_SPEED_FACTOR") || exit 1
	COM_RC_LOSS_T_LONGER=$(python3 -c 'import sys; print(f"{float(sys.argv[1]) * 0.5:g}")' "$PX4_SIM_SPEED_FACTOR") || exit 1
	COM_OF_LOSS_T_LONGER=$(python3 -c 'import sys; print(f"{float(sys.argv[1]) * 0.5:g}")' "$PX4_SIM_SPEED_FACTOR") || exit 1
	COM_OBC_LOSS_T_LONGER=$(python3 -c 'import sys; print(f"{float(sys.argv[1]) * 5:g}")' "$PX4_SIM_SPEED_FACTOR") || exit 1
	param set COM_DL_LOSS_T "$COM_DL_LOSS_T_LONGER"
	param set COM_RC_LOSS_T "$COM_RC_LOSS_T_LONGER"
	param set COM_OF_LOSS_T "$COM_OF_LOSS_T_LONGER"
	param set COM_OBC_LOSS_T "$COM_OBC_LOSS_T_LONGER"
fi
'''
    return text[:matches[0].start()] + replacement + text[matches[0].end():]


def prepare(source, output, height_reference=None, baro_noise=None,
            sim_bat_drain_s=None, sim_bat_min_pct=None, external_vision=None):
    text=_replace_broken_timeout_scaling(Path(source).read_text())
    if height_reference is not None and height_reference not in (0,1):
        raise ValueError('Supported height references: 0=barometric, 1=GPS')
    if baro_noise is not None and (height_reference!=0 or not .01<=baro_noise<=15.):
        raise ValueError('Barometric noise experiment requires barometric reference and EKF2_BARO_NOISE in [0.01, 15]')
    if sim_bat_drain_s is not None and sim_bat_drain_s <= 0:
        raise ValueError('SIM_BAT_DRAIN must be positive')
    if sim_bat_min_pct is not None and not 0 <= sim_bat_min_pct < 100:
        raise ValueError('SIM_BAT_MIN_PCT must be in [0, 100)')
    if sim_bat_drain_s is not None or sim_bat_min_pct is not None:
        marker='\tbattery_simulator start'
        if text.count(marker)!=1:
            raise ValueError('Expected one battery simulator startup marker; refusing to guess insertion point')
        settings='\t# Run-local SITL battery model, applied before the simulator module starts.\n'
        if sim_bat_drain_s is not None:
            settings+=f'\tparam set SIM_BAT_DRAIN {sim_bat_drain_s:.6g}\n'
        if sim_bat_min_pct is not None:
            settings+=f'\tparam set SIM_BAT_MIN_PCT {sim_bat_min_pct:.6g}\n'
        text=text.replace(marker,settings+marker)
    if height_reference is not None:
        marker='\tekf2 start &'
        if text.count(marker)!=1:
            raise ValueError('Expected one EKF2 startup marker; refusing to guess insertion point')
        settings='\t# Run-local height estimator experiment, selected BEFORE EKF initialization.\n'
        settings+=f'\tparam set EKF2_HGT_REF {height_reference}\n'
        if baro_noise is not None:settings+=f'\tparam set EKF2_BARO_NOISE {baro_noise:.6g}\n'
        text=text.replace(marker,settings+marker)
    if external_vision is not None:
        # Phase 3 profile 3 only: EKF2 external-vision fusion, set before EKF2 starts.
        ctrl, delay, mode, evp, evv = external_vision
        if not (0 <= ctrl <= 15 and not ctrl & 8 and 0 <= delay <= 300 and mode in (0, 1)
                and .01 <= evp and .01 <= evv):
            raise ValueError('External vision: ctrl in [0,7] (no yaw), delay 0-300 ms, noise mode 0/1, noises >= 0.01')
        marker='\tekf2 start &'
        if text.count(marker)!=1:
            raise ValueError('Expected one EKF2 startup marker; refusing to guess insertion point')
        settings=('\t# Run-local external vision (RTAB-Map VO) fusion, experimental profile 3.\n'
                  f'\tparam set EKF2_DELAY_MAX 500\n\tparam set EKF2_EV_CTRL {ctrl}\n\tparam set EKF2_EV_DELAY {delay:.6g}\n'
                  f'\tparam set EKF2_EV_NOISE_MD {mode}\n\tparam set EKF2_EVP_NOISE {evp:.6g}\n'
                  f'\tparam set EKF2_EVV_NOISE {evv:.6g}\n')
        text=text.replace(marker,settings+marker)
    if not any((height_reference is not None, sim_bat_drain_s is not None,
                sim_bat_min_pct is not None, external_vision is not None)):
        raise ValueError('At least one run-local PX4 setting is required')
    Path(output).write_text(text)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path)
    p.add_argument('--source',type=Path,default=Path('/home/uas/PX4-Autopilot/build/px4_sitl_default/rootfs/etc/init.d-posix/rcS'))
    p.add_argument('--height-reference',type=int)
    p.add_argument('--baro-noise',type=float)
    p.add_argument('--sim-bat-drain-s',type=float)
    p.add_argument('--sim-bat-min-pct',type=float)
    p.add_argument('--ev-ctrl',type=int)
    p.add_argument('--ev-delay-ms',type=float,default=60.)
    p.add_argument('--ev-noise-mode',type=int,default=1)
    p.add_argument('--evp-noise',type=float,default=.15)
    p.add_argument('--evv-noise',type=float,default=.15)
    a=p.parse_args()
    ev=None if a.ev_ctrl is None else (a.ev_ctrl,a.ev_delay_ms,a.ev_noise_mode,a.evp_noise,a.evv_noise)
    prepare(a.source,a.output,a.height_reference,a.baro_noise,a.sim_bat_drain_s,a.sim_bat_min_pct,ev)
