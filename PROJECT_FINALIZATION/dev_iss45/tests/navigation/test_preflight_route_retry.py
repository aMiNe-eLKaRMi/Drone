from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts' / 'navigation'))

import preflight_city_coverage as preflight


class SearchState:
    last_search = ''


def test_preflight_retries_deadline_and_keeps_original_config(monkeypatch):
    config = {'navigation': {'search_timeout': 4.0, 'planning_timeout': 45.0}}
    state = SearchState()
    calls = []

    def fake_route(start, goal, cfg, obstacles, target=None):
        calls.append(cfg['navigation']['search_timeout'])
        if len(calls) == 1:
            obstacles.last_search = 'search deadline after 17344 nodes'
            return None
        assert cfg['navigation']['max_search_nodes'] == 200_000
        obstacles.last_search = 'route found after 7100 nodes'
        return [goal]

    monkeypatch.setattr(preflight, 'route', fake_route)
    result, retry = preflight.route_with_bounded_retry((0, 0, 0), (1, 2, 3),
                                                        config, state)
    assert result == [(1, 2, 3)]
    assert calls == [4.0, 45.0]
    assert retry['retry_timeout_s'] == 45.0
    assert retry['retry_max_nodes'] == 200_000
    assert retry['succeeded'] is True
    assert config['navigation']['search_timeout'] == 4.0


def test_preflight_retries_node_limited_search_with_remaining_frontier(monkeypatch):
    config = {'navigation': {'search_timeout': 4.0, 'planning_timeout': 45.0}}
    state = SearchState()
    calls = []

    def fake_route(start, goal, cfg, obstacles, target=None):
        calls.append(cfg['navigation'].get('max_search_nodes', 30_000))
        if len(calls) == 1:
            obstacles.last_search = 'no route after 25000 nodes (limit=25000, frontier=14116)'
            return None
        assert cfg['navigation']['search_timeout'] == 45.0
        obstacles.last_search = 'route found after 64459 nodes'
        return [goal]

    monkeypatch.setattr(preflight, 'route', fake_route)
    result, retry = preflight.route_with_bounded_retry((0, 0, 0), (1, 2, 3),
                                                        config, state)
    assert result == [(1, 2, 3)]
    assert calls == [30_000, 200_000]
    assert retry['succeeded'] is True
    assert config['navigation']['search_timeout'] == 4.0


def test_preflight_does_not_retry_exhausted_frontier_or_collision(monkeypatch):
    config = {'navigation': {'search_timeout': 4.0, 'planning_timeout': 45.0}}
    state = SearchState()
    calls = []

    def fake_route(start, goal, cfg, obstacles, target=None):
        calls.append(1)
        obstacles.last_search = 'no route after 25000 nodes (limit=25000, frontier=0)'
        return None

    monkeypatch.setattr(preflight, 'route', fake_route)
    result, retry = preflight.route_with_bounded_retry((0, 0, 0), (1, 2, 3),
                                                       config, state)
    assert result is None
    assert retry is None
    assert len(calls) == 1


def test_preflight_does_not_retry_collision_reason(monkeypatch):
    config = {'navigation': {'search_timeout': 4.0, 'planning_timeout': 45.0}}
    state = SearchState()
    calls = []

    def fake_route(start, goal, cfg, obstacles, target=None):
        calls.append(1)
        obstacles.last_search = 'invalid endpoint or unsafe start'
        return None

    monkeypatch.setattr(preflight, 'route', fake_route)
    result, retry = preflight.route_with_bounded_retry((0, 0, 0), (1, 2, 3),
                                                       config, state)
    assert result is None
    assert retry is None
    assert len(calls) == 1


def test_preflight_search_timeout_is_deferred_not_declared_unavailable():
    waypoints = [
        {'waypoint_id': 'WP_1', 'coverage_key': 'timeout-key'},
        {'waypoint_id': 'WP_2', 'coverage_key': 'blocked-key'},
    ]
    failures = [
        {'waypoint_id': 'WP_1', 'reason':
         'search deadline after 12640 nodes; bounded retry 45.0s: search deadline after 124672 nodes'},
        {'waypoint_id': 'WP_2', 'reason': 'invalid endpoint or unsafe start'},
    ]

    unavailable, deferred = preflight.classify_failed_views(waypoints, failures)

    assert [item['coverage_key'] for item in deferred] == ['timeout-key']
    assert deferred[0]['disposition'] == 'deferred_search_budget'
    assert [item['coverage_key'] for item in unavailable] == ['blocked-key']
