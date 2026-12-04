"""Inspection ledger and scheduling policy, independent of ROS and detector backend."""
from dataclasses import dataclass, field, asdict
import math
import json
from pathlib import Path

TERMINAL = {'CONFIRMED', 'INSPECTED', 'FALSE_POSITIVE', 'UNRESOLVED'}


@dataclass
class Anomaly:
    id: str
    class_name: str
    world_position: list
    first_seen: float
    last_seen: float
    confidence: float
    observations: int = 1
    status: str = 'CANDIDATE'
    initial_confidence: float | None = None
    confirmation_confidence: float | None = None
    attempts: int = 0
    initial_image: str | None = None
    revisit_image: str | None = None
    normal: list = field(default_factory=list)
    history: list = field(default_factory=list)

    def __post_init__(self):
        if self.initial_confidence is None:
            self.initial_confidence = self.confidence


class AnomalyRegistry:
    def __init__(self, duplicate_radius=.75, max_attempts=3):
        if duplicate_radius <= 0 or max_attempts < 1:
            raise ValueError('Invalid tracking limits')
        self.radius, self.max_attempts = duplicate_radius, max_attempts
        self.anomalies = {}
        self.raw_detections = self.merged_observations = 0
        self.rejected_observations = 0
        self.active = None
        self.navigation = {}
        self.pending_captures = 0
        self.frames_captured = self.frames_valid_for_yolo = 0

    def match(self, class_name, position, excluded=(), normal=()):
        candidates = [a for a in self.anomalies.values() if a.class_name == class_name
                      and a.id not in excluded and math.dist(a.world_position, position) <= self.radius
                      and (not normal or not a.normal or sum(x*y for x,y in zip(normal, a.normal)) >= .8)]
        return min(candidates, key=lambda a: math.dist(a.world_position, position), default=None)

    def observe(self, class_name, position, confidence, stamp, normal=(), excluded=()):
        if (not class_name or len(position) != 3 or not 0 <= confidence <= 1
                or not all(math.isfinite(v) for v in (*position, confidence, stamp))):
            raise ValueError('Invalid observation')
        anomaly = self.match(class_name, position, excluded, normal)
        merged = anomaly is not None
        if merged:
            self.merged_observations += 1
            anomaly.observations += 1
            anomaly.last_seen = stamp
            # Retain the first surface anchor: repeated noisy depth must not
            # walk the matching radius along a facade and merge distinct cracks.
            anomaly.confidence = max(anomaly.confidence, confidence)
        else:
            key = f'ANOM_{len(self.anomalies)+1:03d}'
            anomaly = Anomaly(key, class_name, list(position), stamp, stamp, confidence, normal=list(normal))
            self.anomalies[key] = anomaly
        anomaly.history.append(dict(stamp=stamp, confidence=confidence, position=list(position)))
        return anomaly, merged

    def record_confirmation(self, key, position, confidence, stamp):
        """Attach a dedicated exposure to its requested target, never a neighbour."""
        a = self.anomalies[key]
        if (self.active != key or a.status not in ('SCHEDULED_FOR_REVISIT','QUEUED_FOR_REVISIT','REVISITING')
                or stamp <= a.last_seen or len(position) != 3
                or not all(math.isfinite(v) for v in (*position, confidence, stamp))
                or not 0 <= confidence <= 1 or math.dist(position, a.world_position) > self.radius):
            raise ValueError('Confirmation does not match the active target')
        self.merged_observations += 1
        a.observations += 1
        a.last_seen = stamp
        a.confidence = max(a.confidence, confidence)
        a.history.append(dict(stamp=stamp, confidence=confidence, position=list(position), phase='revisit'))

    def schedule(self, position):
        candidates = [a for a in self.anomalies.values() if a.status == 'CANDIDATE']
        if self.active or not candidates:
            return None
        # Confidence first, with a bounded travel penalty; deterministic ties.
        a = max(candidates, key=lambda a: (a.confidence-.01*math.dist(position, a.world_position), a.id))
        a.status = 'QUEUED_FOR_REVISIT'
        a.attempts += 1
        self.active = a.id
        return a

    def resolve(self, key, *, valid, confidence=None, reason=''):
        a = self.anomalies[key]
        if a.status in TERMINAL:
            return a
        if not valid:
            a.status = 'CANDIDATE' if a.attempts < self.max_attempts else 'UNRESOLVED'
        elif confidence is None:
            a.status = 'FALSE_POSITIVE'
        else:
            a.status = 'CONFIRMED'
            a.confirmation_confidence = confidence
        a.history.append(dict(event=a.status, reason=reason))
        self.active = None
        return a

    def refuse(self, key, reason):
        """Terminal outcome without flying: the candidate is out of scope."""
        a = self.anomalies[key]
        a.status = 'UNRESOLVED'
        a.history.append(dict(event='OUT_OF_SCOPE', reason=reason))
        if self.active == key:
            self.active = None
        return a

    def work(self):
        return dict(pending_revisits=sum(a.status == 'CANDIDATE' for a in self.anomalies.values()),
                    pending_confirmations=sum(a.status in ('SCHEDULED_FOR_REVISIT','QUEUED_FOR_REVISIT','REVISITING') for a in self.anomalies.values()),
                    unresolved=sum(a.status == 'UNRESOLVED' for a in self.anomalies.values()))

    def report(self):
        complete = (mission_ready(self.navigation.get('initial_finished', False),
                    self.navigation.get('pending_waypoints', 0), self.work()['pending_revisits'],
                    self.work()['pending_confirmations'], self.pending_captures)
                    # UNRESOLVED is a terminal anomaly-review outcome. Keep
                    # it visible in the report, but do not make a fully
                    # photographed inspection incomplete because YOLO could
                    # not confirm a candidate.
                    and not self.navigation.get('failed_waypoints')
                    and not self.navigation.get('pending_revisit_legs', 0))
        return dict(navigation=self.navigation, mission_status=self.navigation.get('status', 'STARTING'),
                    inspection_work_complete=bool(complete),
                    pending_captures=self.pending_captures, frames_captured=self.frames_captured,
                    frames_valid_for_yolo=self.frames_valid_for_yolo, candidate_anomalies=len(self.anomalies),
                    revisits_completed=sum(a.status in ('CONFIRMED','INSPECTED','FALSE_POSITIVE') for a in self.anomalies.values()),
                    raw_detections=self.raw_detections, merged_observations=self.merged_observations,
                    rejected_observations=self.rejected_observations,
                    false_positives=sum(a.status == 'FALSE_POSITIVE' for a in self.anomalies.values()),
                    unique_confirmed_anomalies=sum(a.status in ('CONFIRMED', 'INSPECTED') for a in self.anomalies.values()),
                    **self.work(), anomalies=[asdict(a) for a in self.anomalies.values()])

    def save(self, directory):
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        report = self.report()
        temporary = path/'inspection_report.json.tmp'
        temporary.write_text(json.dumps(report, indent=2)+'\n')
        temporary.replace(path/'inspection_report.json')
        summary = {k:v for k,v in self.navigation.items() if k != 'failed_waypoints'}
        summary.update({k:v for k,v in report.items() if k not in ('navigation','anomalies')})
        summary['mission_status'] = self.navigation.get('status','STARTING').removeprefix('MISSION_')
        (path/'mission_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        lines = ['# Inspection report', '', '## Mission summary', '']
        for key,value in self.navigation.items():
            if key not in ('failed_waypoints',):
                lines.append(f'{key}: {value}')
        lines += [f'frames_captured: {self.frames_captured}',f'frames_valid_for_yolo: {self.frames_valid_for_yolo}',
                  f'candidate_anomalies: {len(self.anomalies)}',f'revisits_completed: {report["revisits_completed"]}', '',
                  'Raw detections (after NMS at diagnostic confidence floor, before confidence/tracking filters): '+str(self.raw_detections),
                 f'Merged observations: {self.merged_observations}', f'False positives: {report["false_positives"]}',
                 f'Unique confirmed anomalies: {report["unique_confirmed_anomalies"]}', '']
        for a in self.anomalies.values():
            folder = path/a.id
            folder.mkdir(exist_ok=True)
            (folder/'detection.json').write_text(json.dumps(asdict(a), indent=2)+'\n')
            if a.status in ('CONFIRMED', 'INSPECTED'):
                lines.extend([f'## {a.id}', f'Class: {a.class_name}; status: {a.status}',
                              f'Initial confidence: {a.initial_confidence}; confirmation: {a.confirmation_confidence}',
                              f'Observations: {a.observations}; world position: {a.world_position}',
                              f'Initial image: {a.initial_image}; revisit image: {a.revisit_image}', ''])
        (path/'inspection_report.md').write_text('\n'.join(lines))


def mission_ready(initial_finished, pending_waypoints, pending_revisits, pending_confirmations, pending_captures=0):
    return initial_finished and all(v == 0 for v in (pending_waypoints, pending_revisits, pending_confirmations, pending_captures))


def battery_action(percent, critical=10., return_home=15.):
    if not 0 < critical < return_home <= 100:
        raise ValueError('Battery thresholds must satisfy 0 < critical < return_home <= 100')
    if percent is None or not math.isfinite(percent) or not 0 <= percent <= 100:
        return 'UNKNOWN'
    return 'LAND' if percent <= critical else 'RTL' if percent <= return_home else 'CONTINUE'
