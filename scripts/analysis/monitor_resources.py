#!/usr/bin/env python3
"""Sample host/WSL, Docker and NVIDIA load without changing resource limits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import time


def command(args):
    try:
        p = subprocess.run(args, text=True, capture_output=True, timeout=8)
        return dict(returncode=p.returncode, stdout=p.stdout.strip(), stderr=p.stderr.strip())
    except (OSError, subprocess.TimeoutExpired) as exc:
        return dict(error=str(exc))


def host_snapshot():
    memory = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key, value = line.split(':', 1)
        if key in ('MemTotal','MemAvailable','SwapTotal','SwapFree'):
            memory[key+'_kib'] = int(value.split()[0])
    return dict(cpu_visible=os.cpu_count(), load_average=os.getloadavg(), memory=memory,
                cpu_times=Path('/proc/stat').read_text().splitlines()[0],
                cpu_quota=Path('/sys/fs/cgroup/cpu.max').read_text().strip(),
                memory_limit=Path('/sys/fs/cgroup/memory.max').read_text().strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--container', default='uas_sim')
    parser.add_argument('--interval', type=float, default=10)
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    if args.interval < 1:
        parser.error('interval must be >= 1 second')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    commands = dict(
        gpu=['nvidia-smi','--query-gpu=name,memory.total,memory.used,utilization.gpu,utilization.memory,temperature.gpu','--format=csv,noheader,nounits'],
        docker=['docker','stats','--no-stream','--format','{{json .}}',args.container],
        processes=['docker','exec',args.container,'bash','-c',
                   'ps -eo pid,ppid,pcpu,pmem,rss,comm --sort=-pcpu | head -25'])
    commands['simulation_stats'] = ['docker','exec',args.container,'gz','topic','-e','-n','1',
        '--json-output','-t','/world/custom_inspection_runtime/stats']
    with args.output.open('a', encoding='utf-8', buffering=1) as stream, ThreadPoolExecutor(max_workers=4) as pool:
        discovery = None
        while True:
            started = time.monotonic()
            if discovery is None or discovery.get('returncode') != 0:
                discovery = command(['docker','exec',args.container,'bash','-c',
                    'printf "CPU quota: "; cat /sys/fs/cgroup/cpu.max; '
                    'printf "Memory limit: "; cat /sys/fs/cgroup/memory.max; '
                    'df -T /home/uas/rosbags /home/uas/inspection'])
            pending = {key: pool.submit(command, value) for key, value in commands.items()}
            sample = dict(time_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()), host=host_snapshot())
            sample['container_limits_and_filesystem'] = discovery
            sample.update({key: future.result() for key, future in pending.items()})
            stream.write(json.dumps(sample)+'\n')
            if args.once:
                break
            time.sleep(max(0, args.interval-(time.monotonic()-started)))


if __name__ == '__main__':
    main()
