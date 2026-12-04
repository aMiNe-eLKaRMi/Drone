#!/usr/bin/env python3
"""Save actual topic inventory and concurrent ros2 topic hz measurements."""
import concurrent.futures
import subprocess

TOPICS = ['/uas1/imu/data', '/uas1/global_position/global', '/uas1/battery', '/uas1/extended_state']


def measure(topic):
    try:
        result = subprocess.run(['timeout', '-s', 'INT', '10', 'ros2', 'topic', 'hz', topic, '--window', '30'],
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return topic, result.stdout
    except OSError as exc:
        return topic, str(exc)


if __name__ == '__main__':
    subprocess.run(['ros2', 'topic', 'list', '-t'], check=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(TOPICS)) as pool:
        for topic, output in pool.map(measure, TOPICS):
            print(f'\n{topic}\n{output}', flush=True)
