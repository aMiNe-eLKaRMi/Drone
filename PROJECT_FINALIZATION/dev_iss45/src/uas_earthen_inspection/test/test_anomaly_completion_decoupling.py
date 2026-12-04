from uas_earthen_inspection.anomaly_tracking import AnomalyRegistry


def test_terminal_unresolved_yolo_candidate_does_not_block_completion():
    registry = AnomalyRegistry(max_attempts=1)
    anomaly, _ = registry.observe('crack', (2.0, 0.0, 5.0), 0.8, 1.0)
    registry.schedule((0.0, 0.0, 5.0))
    registry.resolve(anomaly.id, valid=False, reason='no_confirmation')
    registry.navigation = dict(initial_finished=True, pending_waypoints=0,
                               failed_waypoints=[], pending_revisit_legs=0)

    report = registry.report()
    assert report['unresolved'] == 1
    assert report['inspection_work_complete'] is True


def test_failed_capture_remains_a_navigation_blocker_even_with_unresolved_yolo():
    from pathlib import Path
    import sys
    root = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(root / 'scripts' / 'navigation'))
    from safety.work_status import navigation_failure_reason

    assert navigation_failure_reason([], {'unresolved': 1}) is None
    assert navigation_failure_reason([{'waypoint': 'WP_0012'}], {'unresolved': 1}) == \
        'work_blocked_after_retries: failed_waypoints=1'


def test_out_of_scope_candidate_is_terminal_without_flight():
    from uas_earthen_inspection.anomaly_tracking import AnomalyRegistry
    r = AnomalyRegistry()
    a, _ = r.observe('abscission', [0., 0., 2.7], .8, 1.)
    assert r.schedule((0., 0., 0.)) is a
    r.refuse(a.id, 'candidat hors façade')
    assert a.status == 'UNRESOLVED' and r.active is None
    assert r.work()['pending_revisits'] == 0 and r.schedule((0., 0., 0.)) is None
    assert a.history[-1]['event'] == 'OUT_OF_SCOPE'
