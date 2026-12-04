#!/usr/bin/env python3
"""Sample host/WSL, Docker and NVIDIA load without changing resource limits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import signal
import subprocess
import time


def command(args):
    process = None
    try:
        # docker exec may leave its in-container child behind when only the
        # client process is killed on timeout. Put the whole command tree in
        # a process group so timeout cleanup also reaches that child.
        process = subprocess.Popen(args, text=True, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, start_new_session=True)
        stdout, stderr = process.communicate(timeout=8)
        return dict(returncode=process.returncode, stdout=stdout.strip(),
                    stderr=stderr.strip())
    except subprocess.TimeoutExpired as exc:
        if process is not None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            stdout, stderr = process.communicate()
        else:
            stdout, stderr = exc.stdout or '', exc.stderr or ''
        return dict(error=str(exc), stdout=stdout.strip(), stderr=stderr.strip())
    except OSError as exc:
        return dict(error=str(exc))


def build_commands(container):
    """Build lightweight probes; simulation time is sampled by its ROS node."""
    return dict(
        gpu=['nvidia-smi','--query-gpu=name,memory.total,memory.used,utilization.gpu,utilization.memory,temperature.gpu','--format=csv,noheader,nounits'],
        docker=['docker','stats','--no-stream','--format','{{json .}}',container],
        docker_all=['docker','stats','--no-stream','--format','{{json .}}'],
        host_processes=['ps','-eo','pid,ppid,pcpu,pmem,rss,comm','--sort=-pcpu'],
        host_memory_processes=['ps','-eo','pid,ppid,pcpu,pmem,rss,comm','--sort=-rss'],
        processes=['docker','exec',container,'bash','-c',
                   'ps -eo pid,ppid,pcpu,pmem,rss,comm --sort=-pcpu | head -25'],
        memory_processes=['docker','exec',container,'bash','-c',
                          'ps -eo pid,ppid,pcpu,pmem,rss,comm --sort=-rss | head -25'])


def io_snapshot():
    """Who does I/O between two samples (29 Nov run 151623: an I/O stall of
    unknown origin preceded the PX4 telemetry freeze). One VM kernel serves
    WSL and Docker Desktop, so /proc/diskstats covers every virtual disk."""
    disks = {}
    for line in Path('/proc/diskstats').read_text().splitlines():
        f = line.split()
        if len(f) > 13 and f[2].startswith(('sd', 'vd', 'nvme')) and not f[2][-1].isdigit():
            disks[f[2]] = (int(f[5]), int(f[9]), int(f[12]))   # sectors read, written, ms doing io
    vm = {}
    for line in Path('/proc/vmstat').read_text().splitlines():
        key, value = line.split()
        if key in ('pswpin', 'pswpout', 'pgmajfault', 'pgsteal_kswapd', 'pgsteal_direct'):
            vm[key] = int(value)
    procs = {}
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            values = dict(l.split(': ') for l in (entry/'io').read_text().splitlines())
            procs[entry.name] = (int(values['read_bytes']), int(values['write_bytes']),
                                 (entry/'comm').read_text().strip())
        except (OSError, ValueError, KeyError):
            pass
    return dict(disks=disks, vmstat=vm, procs=procs)


def io_delta(previous, current, seconds):
    if not previous or seconds <= 0:
        return None
    disks = {d: dict(read_mb_s=round((v[0]-previous['disks'][d][0])*512/1e6/seconds, 2),
                     write_mb_s=round((v[1]-previous['disks'][d][1])*512/1e6/seconds, 2),
                     busy_pct=round((v[2]-previous['disks'][d][2])/10/seconds, 1))
             for d, v in current['disks'].items() if d in previous['disks']}
    vm = {k: v-previous['vmstat'].get(k, v) for k, v in current['vmstat'].items()}
    top = []
    for pid, (r, w, name) in current['procs'].items():
        old = previous['procs'].get(pid)
        if old:
            rate = (r-old[0]+w-old[1])/1e6/seconds
            if rate > .05:
                top.append(dict(pid=int(pid), comm=name, read_mb_s=round((r-old[0])/1e6/seconds, 2),
                                write_mb_s=round((w-old[1])/1e6/seconds, 2)))
    top.sort(key=lambda x: -(x['read_mb_s']+x['write_mb_s']))
    return dict(disks=disks, vmstat_delta=vm, top_process_io=top[:8])


def host_snapshot():
    memory = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key, value = line.split(':', 1)
        if key in ('MemTotal','MemAvailable','SwapTotal','SwapFree'):
            memory[key+'_kib'] = int(value.split()[0])
    return dict(cpu_visible=os.cpu_count(), load_average=os.getloadavg(), memory=memory,
                cpu_times=Path('/proc/stat').read_text().splitlines()[0],
                cpu_quota=Path('/sys/fs/cgroup/cpu.max').read_text().strip(),
                memory_limit=Path('/sys/fs/cgroup/memory.max').read_text().strip(),
                pressure={name:Path('/proc/pressure/'+name).read_text().strip()
                          for name in ('cpu','memory','io')})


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
    # Do not poll Gazebo's transport CLI from this sampler. In headless SITL,
    # `gz topic -e -n 1` can wait forever; timing out the docker client used
    # to orphan a multi-threaded gz-transport-topic process every interval.
    # monitor_simulation_time.py already samples /clock and reports achieved RTF.
    commands = build_commands(args.container)
    with args.output.open('a', encoding='utf-8', buffering=1) as stream, ThreadPoolExecutor(max_workers=6) as pool:
        discovery = None
        state = {}
        while True:
            started = time.monotonic()
            if discovery is None or discovery.get('returncode') != 0:
                discovery = command(['docker','exec',args.container,'bash','-c',
                    'printf "CPU quota: "; cat /sys/fs/cgroup/cpu.max; '
                    'printf "Memory limit: "; cat /sys/fs/cgroup/memory.max; '
                    'df -T /home/uas/rosbags /home/uas/inspection'])
            pending = {key: pool.submit(command, value) for key, value in commands.items()}
            sample = dict(time_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
                          wall_ns=time.time_ns(), monotonic_ns=time.monotonic_ns(),
                          host=host_snapshot())
            sample['container_limits_and_filesystem'] = discovery
            try:
                current, before = io_snapshot(), dict(state.get('io') or {})
                sample['io'] = io_delta(before.get('data'), current, time.monotonic()-before.get('t', 0))
                state['io'] = dict(data=current, t=time.monotonic())
            except Exception as exc:
                sample['io'] = dict(error=type(exc).__name__)
            for key, future in pending.items():
                result = future.result()
                if key == 'host_processes' and result.get('returncode') == 0:
                    result['stdout'] = '\n'.join(result['stdout'].splitlines()[:26])
                sample[key] = result
            stream.write(json.dumps(sample)+'\n')
            if args.once:
                break
            time.sleep(max(0, args.interval-(time.monotonic()-started)))


if __name__ == '__main__':
    main()
