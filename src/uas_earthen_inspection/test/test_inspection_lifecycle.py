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
    normal = surface_normal(depth,320,240,(465.,465.,320.,240.),(0,0,0,1),(4,0,5),(0,0,5))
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
