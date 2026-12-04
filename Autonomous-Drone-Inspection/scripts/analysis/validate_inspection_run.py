#!/usr/bin/env python3
"""Inspect completed ROS SQLite recordings, logs and every exported MP4 frame."""
import argparse
import csv
import json
import sqlite3
from pathlib import Path
import cv2
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


def synthetic_revisits_passed(anomalies):
    """TEST_* labels are injected hypotheses, never model accuracy metrics."""
    items = anomalies.get('anomalies', [])
    positive = [a for a in items if a['class_name'] == 'TEST_CONFIRMED']
    negative = [a for a in items if a['class_name'] == 'TEST_FALSE_POSITIVE']
    if len(positive) != 1 or len(negative) != 1:
        return False
    a,b = positive[0], negative[0]
    return bool(a['status'] == 'CONFIRMED' and b['status'] == 'FALSE_POSITIVE'
        and a['observations'] >= 3 and a['attempts'] >= 1 and b['attempts'] >= 1
        and anomalies['merged_observations'] >= 2 and anomalies['raw_detections'] >= 4
        and a['initial_image'] != a['revisit_image']
        and all(path and Path(path).is_file() for path in
                (a['initial_image'], a['revisit_image'], b['initial_image'], b['revisit_image'])))


def sortie_coverage_verified(anomalies, plan):
    """Check the executed sortie's capture set, not whole-building campaign state."""
    navigation=anomalies.get('navigation',{})
    expected=len(plan.get('waypoints',[]))
    return bool(expected>0
        and navigation.get('inspection_waypoints_generated')==expected
        and navigation.get('inspection_waypoints_completed')==expected
        and navigation.get('inspection_waypoints_failed')==0
        and not navigation.get('pending_waypoints')
        and not anomalies.get('pending_revisits')
        and not anomalies.get('pending_confirmations')
        and not anomalies.get('pending_captures')
        and not anomalies.get('unresolved')
        and anomalies.get('frames_valid', anomalies.get('frames_valid_for_yolo', 0))>=expected)


def video_export_valid(videos, raw_video_requested):
    """No MP4 is expected when the disk-saving recorder profile omits raw RGB."""
    return (bool(videos) if raw_video_requested else True) and all(
        video.get('valid') is True for video in videos.values())


def validate(run):
    report = {'run': run.name, 'topics': {}, 'statuses': [], 'videos': {}, 'critical_errors': []}
    for database in sorted((run/'bag').glob('*.db3')):
        connection = sqlite3.connect(f'file:{database}?mode=ro', uri=True)
        for topic_id, name, kind in connection.execute('SELECT id,name,type FROM topics'):
            count = connection.execute('SELECT count(*) FROM messages WHERE topic_id=?', (topic_id,)).fetchone()[0]
            report['topics'][name] = report['topics'].get(name, 0)+count
            if name in ('/path_follower/status', '/uas1/state', '/uas1/extended_state'):
                values = connection.execute('SELECT data FROM messages WHERE topic_id=? ORDER BY timestamp', (topic_id,))
                last = None
                for (data,) in values:
                    message = deserialize_message(data, get_message(kind))
                    if name == '/path_follower/status':
                        if message.data != last:
                            report['statuses'].append(message.data)
                        last = message.data
                    elif name == '/uas1/state':
                        report['final_state'] = dict(armed=message.armed, mode=message.mode, connected=message.connected)
                    else:
                        report['final_landed_state'] = message.landed_state
        connection.close()
    # perception.log since 4 Dec. 2026 (capture validation, no onboard model);
    # yolo.log in older runs.
    perception = 'perception.log' if (run/'perception.log').exists() else 'yolo.log'
    for name in ('navigation.log', perception):
        content = (run/name).read_text(errors='replace') if (run/name).exists() else ''
        active = content.split('user interrupted with ctrl-c')[0]
        report['critical_errors'] += [line for line in active.splitlines() if any(x in line for x in ('Traceback', 'AttributeError', 'process has died', '[REVISIT] Planning failed', 'Flight envelope violated'))]
        if name == perception:
            report['accepted_detections'] = content.count('[REVISIT] Detection accepted')
            report['rejected_detections'] = content.count('[REVISIT] Rejected:')
        else:
            report['revisit_targets_reached'] = content.count('[REVISIT] Target reached')
            report['mission_complete_log'] = '[MISSION] Mission complete' in active
    for video in sorted((run/'analysis').glob('*.mp4')):
        capture = cv2.VideoCapture(str(video))
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = capture.get(cv2.CAP_PROP_FPS)
        frames, previews = 0, []
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if frames in {int(total*fraction) for fraction in (.2, .4, .6, .8)}:
                previews.append(cv2.resize(frame, (480, 360)))
            frames += 1
        capture.release()
        report['videos'][video.name] = dict(frames=total, decoded=frames, fps=fps,
            duration_s=frames/fps if fps else None, valid=frames > 0 and frames == total)
        if len(previews) == 4:
            cv2.imwrite(str(run/'analysis'/f'{video.stem}_review.jpg'), cv2.vconcat([cv2.hconcat(previews[:2]), cv2.hconcat(previews[2:])]))
    anomaly_report = run/'anomalies/inspection_report.json'
    if anomaly_report.exists():
        report['anomalies'] = json.loads(anomaly_report.read_text())
        a = report['anomalies']
        report['inspection_work_complete'] = a.get('inspection_work_complete', False)
        plan_path = run/'coverage_plan.json'
        if plan_path.exists():
            plan = json.loads(plan_path.read_text())
            report['coverage_verified'] = sortie_coverage_verified(a,plan)

        summary = dict(a.get('navigation',{}))
        summary.update({k:v for k,v in a.items() if k not in ('navigation','anomalies')})
        summary['mission_status'] = summary.get('mission_status','STARTING').removeprefix('MISSION_')
        battery = run/'analysis/battery.csv'
        if battery.exists():
            with battery.open() as stream:
                values = [100*float(row['percentage']) for row in csv.DictReader(stream)]
            if values:
                summary['battery_min'] = min(values)
        (run/'mission_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    report['landed_and_disarmed'] = (report.get('final_landed_state') == 1 and report.get('final_state', {}).get('armed') is False)
    try:
        recorder_profile=json.loads((run/'recorder_profile.json').read_text())
        raw_video_requested=recorder_profile.get('record_raw_camera',True) is True
    except (OSError,json.JSONDecodeError):
        raw_video_requested=True
    report['video_export_valid']=video_export_valid(report['videos'],raw_video_requested)
    if (run/'synthetic_test.txt').exists():
        report['synthetic_test_passed'] = synthetic_revisits_passed(report.get('anomalies', {}))
    target = run/'validation.json'
    target.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))
    if (report.get('coverage_verified') is False or report.get('synthetic_test_passed') is False or report.get('inspection_work_complete') is False or report['critical_errors'] or not report['landed_and_disarmed']
            or not report.get('mission_complete_log') or not report['video_export_valid']):
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    validate(parser.parse_args().run)
