import json
import math
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
import pytest
from uas_earthen_inspection.anomaly_tracking import AnomalyRegistry, mission_ready, battery_action
from uas_earthen_inspection.gpu_runtime import require_rtx
from uas_earthen_inspection.inspection_geometry import revisit_pose, surface_normal, confirmation_view
from uas_earthen_inspection.frame_validation import image_rejection_reason


def test_cuda_and_rtx_are_mandatory():
    torch = SimpleNamespace(cuda=Mock())
    torch.cuda.is_available.return_value = True
    torch.cuda.get_device_name.return_value = 'NVIDIA GeForce RTX 4060 Laptop GPU'
    assert 'RTX 4060' in require_rtx(torch)
    torch.cuda.set_device.assert_called_with(0)
    with pytest.raises(RuntimeError): require_rtx(torch, 'cpu')
    torch.cuda.get_device_name.return_value = 'Another GPU'
    with pytest.raises(RuntimeError): require_rtx(torch)
    torch.cuda.is_available.return_value = False
    with pytest.raises(RuntimeError): require_rtx(torch)


@pytest.mark.parametrize('terminal_status', ['CONFIRMED', 'INSPECTED'])
def test_candidates_merge_without_rescheduling_terminal_anomaly(tmp_path, terminal_status):
    r = AnomalyRegistry()
    a, merged = r.observe('crack', (4,0,5), .76, 1, (-1,0,0))
    assert not merged and a.status == 'CANDIDATE'
    b, merged = r.observe('crack',(4.1,0,5),.8,2)
    assert merged and a is b and a.observations == 2
    r.observe('crack',(4,2,5),.6,2,(-1,0,0))
    r.observe('erosion',(4,0,5),.7,2,(-1,0,0))
    assert len(r.anomalies) == 3
    assert r.schedule((0,0,5)).id == a.id
    r.resolve(a.id,valid=True,confidence=.93)
    a.status = terminal_status
    r.observe('crack',(4.1,0,5),.9,3)
    assert a.status == terminal_status and a.observations == 3
    assert r.schedule((0,0,5)).id != a.id
    r.save(tmp_path)
    report = json.loads((tmp_path/'inspection_report.json').read_text())
    assert report['unique_confirmed_anomalies'] == 1 and report['merged_observations'] == 2
    assert a.initial_confidence == .76 and a.confirmation_confidence == .93


def test_invalid_confirmation_is_retried_and_never_false_positive():
    r = AnomalyRegistry(max_attempts=2)
    a,_ = r.observe('crack',(4,0,5),.8,1,(-1,0,0))
    r.schedule((0,0,5)); r.resolve(a.id,valid=False,reason='blur')
    assert a.status == 'CANDIDATE' and r.work()['pending_revisits'] == 1
    r.schedule((0,0,5)); r.resolve(a.id,valid=False,reason='occluded')
    assert a.status == 'UNRESOLVED' and r.report()['false_positives'] == 0
    r.navigation = dict(initial_finished=True, pending_waypoints=0,
                         failed_waypoints=[], pending_revisit_legs=0)
    assert r.report()['inspection_work_complete']
    assert r.report()['unresolved'] == 1


def test_valid_negative_confirmation_is_false_positive():
    r = AnomalyRegistry(); a,_ = r.observe('crack',(4,0,5),.8,1,(-1,0,0))
    r.schedule((0,0,5));r.resolve(a.id,valid=True)
    assert a.status == 'FALSE_POSITIVE' and r.schedule((0,0,5)) is None
    assert r.report()['unique_confirmed_anomalies'] == 0


def test_tracking_anchor_cannot_walk_across_a_facade():
    r = AnomalyRegistry()
    r.observe('crack',(0,0,5),.8,1)
    r.observe('crack',(.6,0,5),.8,2)
    r.observe('crack',(1.2,0,5),.8,3)
    assert len(r.anomalies) == 2


@pytest.mark.parametrize('pending', [(1,0,0,0),(0,1,0,0),(0,0,1,0),(0,0,0,1)])
def test_mission_cannot_finish_with_pending_work(pending):
    assert not mission_ready(True,*pending)


def test_mission_completion_and_battery_priority():
    assert mission_ready(True,0,0,0,0)
    assert not mission_ready(False,0,0,0,0)
    assert battery_action(90) == 'CONTINUE'
    assert battery_action(60) == 'CONTINUE'
    assert battery_action(20) == 'CONTINUE'
    assert battery_action(15) == 'RTL'
    assert battery_action(10) == 'LAND'
    assert battery_action(0) == 'LAND'
    assert battery_action(float('nan')) == 'UNKNOWN'


def test_surface_normal_and_camera_standoff_with_yaw():
    depth = np.full((480,640),4.)
    # Optical TF frame (x right, y down, z forward) of a level camera looking
    # along world +x: z->+x, x->-y, y->-z, quaternion (x,y,z,w) = (-.5,.5,-.5,.5).
    normal = surface_normal(depth,320,240,(465.,465.,320.,240.),(-.5,.5,-.5,.5),(4,0,5),(0,0,5))
    assert normal == pytest.approx((-1,0,0))
    goal,yaw = revisit_pose((4,0,5),normal,2.5,2.5)
    assert goal[0] < 4 and 4-goal[0]-.13233 >= 2.5
    assert goal[2]+.50078 == pytest.approx(5)
    assert yaw == pytest.approx(0)
    target = (3,4,5); normal = np.array([-3.,-4.,0.])/5
    goal,yaw = revisit_pose(target,normal,3.,2.5)
    assert math.atan2(target[1]-goal[1],target[0]-goal[0]) == pytest.approx(yaw)
    assert np.dot(np.array(goal[:2])-target[:2],normal[:2]) >= 3.


def test_confirmation_recenter_approach_and_move_back():
    assert confirmation_view((320,240,80,80),640,480) == 'accept'
    assert confirmation_view((40,240,80,80),640,480) == 'recenter'
    assert confirmation_view((320,240,5,5),640,480) == 'approach'
    assert confirmation_view((320,240,620,450),640,480) == 'move_back'


def test_near_wall_uniform_blurred_and_clipped_views_rejected():
    image = np.random.default_rng(4).integers(10,240,(480,640,3),dtype=np.uint8)
    assert image_rejection_reason(image,np.full((480,640),1.)) == 'camera too close to surface'
    assert image_rejection_reason(image,np.full((480,640),4.)) is None
    assert image_rejection_reason(np.full_like(image,120),np.full((480,640),4.))
    assert image_rejection_reason(np.zeros_like(image),np.full((480,640),4.))


def test_optical_pixel_round_trip_lands_on_the_wall():
    """29 Nov 2026: rays were converted to FLU before the optical rotation
    (median error 9.5 m on 417 real cases). A wall point seen by a camera
    looking along +x must come back exactly."""
    from uas_earthen_inspection.inspection_geometry import pixel_ray_optical, project_optical, rotate
    q = (-.5, .5, -.5, .5)                     # optical frame looking along world +x
    origin = np.array([0., 0., 5.]); wall = np.array([4., 1.2, 5.7]); K = (834.06, 834.06, 640., 360.)
    optical = rotate(wall-origin, (-q[0], -q[1], -q[2], q[3]))
    u, v, depth = project_optical(optical, K)
    assert u < 640 and v < 360                  # world +y is camera left; higher z is up in the image
    back = origin + rotate(pixel_ray_optical(u, v, depth, K), q)
    assert np.allclose(back, wall)
    assert project_optical(-optical, K) is None


def test_surface_normal_keeps_the_dominant_plane_of_a_two_surface_patch():
    """Recorded patches (30 Nov 2026) hold the wall and a relief 15 cm
    closer; the former +/-15 cm band mixed both and rejected or tilted the
    normal. The dominant plane (wall) must win and give the facade normal."""
    depth = np.full((480, 640), 4.)
    depth[200:280, 290:300] = 3.85                    # a narrow 15 cm relief strip under the box
    q = (-.5, .5, -.5, .5)                            # optical camera looking along world +x
    normal = surface_normal(depth, 320, 240, (465., 465., 320., 240.), q, (4, 0, 5), (0, 0, 5))
    assert normal == pytest.approx((-1, 0, 0), abs=1e-6)
    depth[:, :] = 4.; depth[:, :320] = 3.80           # two parallel half-planes (window recess edge)
    assert surface_normal(depth, 320, 240, (465., 465., 320., 240.), q, (4, 0, 5), (0, 0, 5)) == pytest.approx((-1, 0, 0), abs=1e-6)
    rng = np.random.default_rng(7)                    # depth scattered over 40 cm: no 2 cm slab holds 40 %
    depth = 4. + rng.uniform(0., .4, size=(480, 640))
    assert surface_normal(depth, 320, 240, (465., 465., 320., 240.), q, (4, 0, 5), (0, 0, 5)) is None


def test_surface_normal_uses_a_wider_window_when_the_centre_is_occluded():
    """30 Nov 2026 flight: the lower part of the 12 px window was a slab 1 m in
    front of the wall and a stepped relief split the rest, so the wall inside
    the 5 cm band held under 40 % of the samples -> rejected. The wider
    window sees the wall as the dominant plane."""
    depth = np.full((480, 640), 4.)
    depth[239:, 250:390] = 3.0                         # slab under the box centre (4 of 9 sample rows)
    depth[:239, 318:327] = 4.08                        # 8 cm relief: 3 of 9 sample columns at 12 px, 1 at 64 px
    q = (-.5, .5, -.5, .5)
    K = (465., 465., 320., 240.)
    assert surface_normal(depth, 320, 238, K, q, (4, 0, 5), (0, 0, 5), radius=12) is None
    assert surface_normal(depth, 320, 238, K, q, (4, 0, 5), (0, 0, 5)) == pytest.approx((-1, 0, 0), abs=1e-6)


def test_revisit_candidates_start_frontal_then_oblique_and_respect_max_distance():
    from uas_earthen_inspection.inspection_geometry import revisit_candidates
    target, normal = (10., 0., 5.), (1., 0., 0.)
    cands = revisit_candidates(target, normal, 2.5, 2.5, max_distance=3.)
    first_goal, first_yaw, first_view = cands[0]
    assert first_view == dict(angle_deg=0., camera_distance_m=2.5, height_offset_m=0.)
    assert first_goal[0] > target[0] and abs(first_goal[1]) < 1e-9
    assert abs(abs(first_yaw) - math.pi) < 1e-9            # looks back at the wall
    assert {round(v['camera_distance_m'], 2) for _, _, v in cands} == {2.5, 3.0}   # +1.0 m exceeds the maximum
    assert max(abs(v['angle_deg']) for _, _, v in cands) == 50.
    for goal, yaw, view in cands:                          # every view looks at the target
        assert abs(math.atan2(target[1]-goal[1], target[0]-goal[0]) - yaw) < 1e-9
        assert math.dist(goal[:2], target[:2]) >= 2.5


def test_blocked_frontal_view_falls_back_to_a_safe_oblique_view():
    # Balcony-slab case (ANOM_001, 30 Nov): the frontal position is refused;
    # an oblique view that passes the same validation is used instead.
    from uas_earthen_inspection.inspection_geometry import revisit_candidates, first_safe_revisit
    cands = revisit_candidates((10., 0., 5.), (1., 0., 0.), 2.5, 2.5, max_distance=3.5)
    def validate(goal):
        return (goal[1] > 0.5, 'facade_occluded')        # only views from +y are clear
    goal, yaw, view, tried, reasons = first_safe_revisit(cands, validate)
    assert goal is not None and view['angle_deg'] == 20. and tried > 1
    assert reasons == {'facade_occluded': tried - 1}


def test_no_safe_view_keeps_the_defect_not_revisitable_with_reasons():
    from uas_earthen_inspection.inspection_geometry import revisit_candidates, first_safe_revisit
    cands = revisit_candidates((10., 0., 5.), (1., 0., 0.), 2.5, 2.5, max_distance=3.5)
    goal, yaw, view, tried, reasons = first_safe_revisit(cands, lambda g: (False, 'inside_building_or_obstacle_clearance'))
    assert goal is None and tried == len(cands) == 63
    assert reasons == {'inside_building_or_obstacle_clearance': 63}
