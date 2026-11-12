#!/usr/bin/env python3
"""Copy only ULogs named by this run, in the known PX4 startup working dirs."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys


def archive(run, build_root=Path('/home/uas/PX4-Autopilot/build/px4_sitl_default')):
    run=Path(run);build_root=Path(build_root)
    text=(run/'px4_gz.log').read_text(errors='replace')
    names=re.findall(r'\./log/(\d{4}-\d{2}-\d{2}/[\w]+\.ulg)',text)
    if not names:
        raise ValueError('No ULog name in this run log; not guessing a historical file')
    out=run/'px4';out.mkdir(exist_ok=True)
    records=[]
    for name in dict.fromkeys(names):
        # PX4's default rcS chdirs to rootfs; an explicit -s can keep build cwd.
        candidates=[root/name for root in (build_root/'rootfs/log',build_root/'log') if (root/name).is_file()]
        if len(candidates)!=1:
            raise ValueError(f'Expected one exact run ULog {name}, found {candidates}')
        source=candidates[0];target=out/source.name
        shutil.copyfile(source,target)
        records.append(dict(source=str(source),copy=str(target),bytes=target.stat().st_size,
                            sha256=hashlib.sha256(target.read_bytes()).hexdigest()))
    return records


if __name__=='__main__':
    for record in archive(sys.argv[1]):
        print(json.dumps(record))
