from scripts.analysis.validate_inspection_run import (
    sortie_coverage_verified,
    video_export_valid,
)


def test_complete_sortie_is_valid_when_it_covers_only_part_of_a_building():
    anomalies={
        'navigation':{
            'inspection_waypoints_generated':10,
            'inspection_waypoints_completed':10,
            'inspection_waypoints_failed':0,
            'pending_waypoints':0,
            # This is a campaign-wide building count, not a sortie target.
            'buildings_inspected':3,
        },
        'frames_valid':10,
        'pending_revisits':0,
        'pending_confirmations':0,
        'pending_captures':0,
        'unresolved':0,
    }
    plan={'waypoints':[{} for _ in range(10)],'buildings_planned':1}
    assert sortie_coverage_verified(anomalies,plan)
    # Runs recorded before 4 Dec. 2026 name the counter frames_valid_for_yolo.
    legacy=dict(anomalies); legacy['frames_valid_for_yolo']=legacy.pop('frames_valid')
    assert sortie_coverage_verified(legacy,plan)


def test_invalid_or_missing_capture_keeps_sortie_coverage_unverified():
    anomalies={
        'navigation':{
            'inspection_waypoints_generated':2,
            'inspection_waypoints_completed':1,
            'inspection_waypoints_failed':0,
            'pending_waypoints':1,
        },
        'frames_valid_for_yolo':1,
    }
    assert not sortie_coverage_verified(anomalies,{'waypoints':[{},{}]})


def test_csv_only_export_is_valid_without_an_mp4_but_raw_video_is_not():
    assert video_export_valid({},raw_video_requested=False)
    assert not video_export_valid({},raw_video_requested=True)
    assert not video_export_valid({'inspection.mp4':{'valid':False}},raw_video_requested=False)
