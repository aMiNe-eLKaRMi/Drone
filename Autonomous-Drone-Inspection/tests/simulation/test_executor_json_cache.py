"""Idle executor must not re-parse unchanged evidence, nor serve stale evidence."""
import json
import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
import appdrone_executor as executor


def test_cache_parses_once_and_follows_every_change(tmp_path, monkeypatch):
    executor._JSON_CACHE.clear()
    path = tmp_path/'a.json'
    path.write_text('{"accepted": true}')
    real, parsed = json.loads, []
    monkeypatch.setattr(executor.json, 'loads', lambda text: parsed.append(text) or real(text))
    assert executor.read_json_cached(path) == {'accepted': True}
    assert executor.read_json_cached(path) == {'accepted': True}
    assert len(parsed) == 1
    path.write_text('{"accepted": false}')
    assert executor.read_json_cached(path) == {'accepted': False}
    path.unlink()
    with pytest.raises(OSError):
        executor.read_json_cached(path)
    path.write_text('{broken')
    with pytest.raises(json.JSONDecodeError):
        executor.read_json_cached(path)


def test_cache_is_bounded(tmp_path, monkeypatch):
    executor._JSON_CACHE.clear()
    monkeypatch.setattr(executor, '_JSON_CACHE_MAX', 3)
    for index in range(10):
        path = tmp_path/f'{index}.json'
        path.write_text(str(index))
        assert executor.read_json_cached(path) == index
    assert len(executor._JSON_CACHE) <= 3


def test_complete_campaign_never_rehashes_its_photos(tmp_path, monkeypatch):
    monkeypatch.setattr(executor, 'ROOT', tmp_path)
    run, mission = tmp_path/'run', tmp_path/'rosbags/app_missions/m'
    run.mkdir()
    mission.mkdir(parents=True)
    (run/'run_status.json').write_text('{}')
    (run/'landing.log').write_text('')
    (run/'lifecycle.jsonl').write_text('')
    (mission/'live.json').write_text('{}')
    checkpoint = tmp_path/'checkpoint.json'
    hashed = []
    monkeypatch.setattr(executor, '_checkpoint_proofs_valid',
                        lambda *a: hashed.append(a) or (True, 1, 1))
    row = {'id': 'm', 'checkpoint_path': str(checkpoint)}
    checkpoint.write_text('{"total_keys": ["a"], "completed": ["a"]}')
    assert executor._verified_partial_sortie_ready(row, {'path': str(run)}) is False
    assert hashed == []
    checkpoint.write_text('{"total_keys": ["a", "b"], "completed": ["a"]}')
    assert executor._verified_partial_sortie_ready(row, {'path': str(run)}) is False
    assert len(hashed) == 1
