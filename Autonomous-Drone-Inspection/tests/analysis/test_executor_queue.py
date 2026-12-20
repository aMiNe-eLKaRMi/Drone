"""The queue never starts a second simulation while one needs the machine."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "appdrone_executor.py"
SPEC = importlib.util.spec_from_file_location("appdrone_executor_queue", SCRIPT)
executor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(executor)


@pytest.fixture
def queue(tmp_path, monkeypatch):
    """Temporary mission database; launches are recorded, never executed."""
    launched = []
    monkeypatch.setattr(executor, "DB_PATH", tmp_path / "missions.sqlite")
    monkeypatch.setattr(executor, "reconcile", lambda conn, row: None)
    monkeypatch.setattr(executor, "launch_queued", lambda conn, row: launched.append(row["id"]))

    def run(*states):
        conn = executor.db()
        for number, state in enumerate(states):
            conn.execute(
                "INSERT INTO missions (id,idempotency_key,scope,targets,state,config_path,"
                "checkpoint_path,created,updated) VALUES (?,?,'s','[]',?,'','',?,0)",
                (f"m{number}", f"k{number}", state, number))
        conn.commit()
        conn.close()
        executor.schedule_queue()
        return launched

    return run


def test_oldest_queued_mission_starts_alone(queue):
    assert queue("finished", "queued", "queued") == ["m1"]


@pytest.mark.parametrize("state", ["running", "stop_requested", "recovery_required", "interrupted_sitl"])
def test_nothing_starts_while_a_mission_is_active(queue, state):
    assert queue(state, "queued") == []


def test_empty_queue(queue):
    assert queue() == []


def test_plans_are_read_without_any_pending_mission(queue):
    queue()
    executor.schedule_plans()
    assert executor.PLAN_ACTIVE == set()
