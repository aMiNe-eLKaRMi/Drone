#!/usr/bin/env python3
"""Generate a run-owned PX4 startup; never edit the cached firmware startup.

Height reference is reboot-required, so select it after airframe defaults and
before the single EKF2 start. No gain, arming check or flight limit is changed.
"""
import argparse
from pathlib import Path


def prepare(source, output, height_reference, baro_noise=None):
    text=Path(source).read_text()
    marker='\tekf2 start &'
    if text.count(marker)!=1:
        raise ValueError('Expected one EKF2 startup marker; refusing to guess insertion point')
    if height_reference not in (0,1):
        raise ValueError('Supported height references: 0=barometric, 1=GPS')
    if baro_noise is not None and (height_reference!=0 or not .01<=baro_noise<=15.):
        raise ValueError('Barometric noise experiment requires barometric reference and EKF2_BARO_NOISE in [0.01, 15]')
    settings='\t# Run-local height estimator experiment, selected BEFORE EKF initialization.\n'
    settings+=f'\tparam set EKF2_HGT_REF {height_reference}\n'
    if baro_noise is not None:settings+=f'\tparam set EKF2_BARO_NOISE {baro_noise:.6g}\n'
    text=text.replace(marker,settings+marker)
    Path(output).write_text(text)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path)
    p.add_argument('--source',type=Path,default=Path('/home/uas/PX4-Autopilot/build/px4_sitl_default/rootfs/etc/init.d-posix/rcS'))
    p.add_argument('--height-reference',type=int,required=True)
    p.add_argument('--baro-noise',type=float)
    a=p.parse_args();prepare(a.source,a.output,a.height_reference,a.baro_noise)
