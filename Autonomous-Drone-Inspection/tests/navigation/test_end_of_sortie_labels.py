"""End-of-sortie labels: a planned battery return is not an emergency, a real incident is never hidden."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/navigation'))
pytest.importorskip('rclpy')
import path_follower  # noqa: E402
from path_follower import incomplete_phase  # noqa: E402

BATTERY = 'battery_return_reserve: 24.0% <= reserve-aware 24.1%'


@pytest.mark.parametrize('reason,landing,phase', [
    (BATTERY, 'landed_on_H', 'BATTERY_RETURN_LANDED'),          # normal end of sortie, more points to come
    (BATTERY, 'outside_H', 'LANDED_OUTSIDE_H'),                 # battery return but landed off the H: incident
    (BATTERY, 'unconfirmed', 'EMERGENCY'),                      # landing not confirmed: never shown as normal
    ('clearance_conflict', 'outside_H', 'LANDED_OUTSIDE_H'),    # sortie 13 case
    ('planner_incomplete', 'landed_on_H', 'INCOMPLETE'),        # other stop that still landed on the H
    (None, None, 'INCOMPLETE'),
])
def test_incomplete_sortie_phase(reason, landing, phase):
    assert incomplete_phase(reason, landing) == phase


def follower(status, landed=True, armed=False):
    node = SimpleNamespace(landing=True, landed=landed, state=SimpleNamespace(armed=armed), current_status=status,
                           _stop_reason=BATTERY, path=[1], _revisit_queue=[1], _publish_status=Mock(),
                           get_logger=lambda: SimpleNamespace(info=Mock(), warning=Mock()))
    return node


@pytest.mark.parametrize('status', ['MISSION_COMPLETE', 'MISSION_INCOMPLETE', 'ABORT_LANDED'])
def test_shutdown_abort_after_confirmed_landing_keeps_the_real_outcome(status):
    node = follower(status)
    path_follower.PathFollower._abort_landing_cb(node, SimpleNamespace(data=True))
    node._publish_status.assert_not_called()
    assert node.current_status == status and node.path == [1]


@pytest.mark.parametrize('landed,armed,status', [(False, True, 'NAV_TRANSIT'), (True, True, 'MISSION_INCOMPLETE'),
                                                 (True, False, 'LANDING')])
def test_abort_still_lands_whenever_flight_is_not_terminally_closed(landed, armed, status):
    node = follower(status, landed=landed, armed=armed)
    path_follower.PathFollower._abort_landing_cb(node, SimpleNamespace(data=True))
    node._publish_status.assert_called_once_with('ABORT_LANDING')
    assert node.path == [] and node.landing is True
