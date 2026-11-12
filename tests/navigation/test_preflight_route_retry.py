from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts' / 'navigation'))

import preflight_city_coverage as preflight


class SearchState:
    last_search = ''


def test_preflight_retries_only_deadline_and_keeps_original_config(monkeypatch):
    config = {'navigation': {'search_timeout': 4.0, 'planning_timeout': 45.0}}
    state = SearchState()
    calls = []

    def fake_route(start, goal, cfg, obstacles, target=None):
        calls.append(cfg['navigation']['search_timeout'])
        if len(calls) == 1:
            obstacles.last_search = 'search deadline after 17344 nodes'
            return None
        assert cfg['navigation']['max_search_nodes'] == 100_000
        obstacles.last_search = 'route found after 7100 nodes'
        return [goal]

    monkeypatch.setattr(preflight, 'route', fake_route)
    result, retry = preflight.route_with_deadline_retry((0, 0, 0), (1, 2, 3),
                                                        config, state)
    assert result == [(1, 2, 3)]
    assert calls == [4.0, 15.0]
    assert retry['succeeded'] is True
    assert config['navigation']['search_timeout'] == 4.0


def test_preflight_does_not_retry_collision_or_node_limit_failures(monkeypatch):
    config = {'navigation': {'search_timeout': 4.0, 'planning_timeout': 45.0}}
    state = SearchState()
    calls = []

    def fake_route(start, goal, cfg, obstacles, target=None):
        calls.append(1)
        obstacles.last_search = 'no route after 25000 nodes (limit=25000, frontier=0)'
        return None

    monkeypatch.setattr(preflight, 'route', fake_route)
    result, retry = preflight.route_with_deadline_retry((0, 0, 0), (1, 2, 3),
                                                        config, state)
    assert result is None
    assert retry is None
    assert len(calls) == 1
