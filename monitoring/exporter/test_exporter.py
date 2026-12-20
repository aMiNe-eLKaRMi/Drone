import json
import sqlite3

import residia_exporter as exporter


def values(collector) -> dict:
    return {
        (sample.name, *sample.labels.values()): sample.value
        for metric in collector.collect()
        for sample in metric.samples
    }


def simulator(tmp_path, state, log='{"battery_percent": 64.5}\n'):
    run = tmp_path / "run"
    run.mkdir()
    (run / "navigation.log").write_text('{"battery_percent": 100.0}\n' + log)
    folder = tmp_path / "rosbags/app_missions"
    folder.mkdir(parents=True)
    snapshot = {
        "flight": {"planned": 4, "captured": 3, "failed": 1},
        "runs": [{"path": str(run)}],
    }
    with sqlite3.connect(folder / "executor.sqlite3") as connection:
        connection.execute("CREATE TABLE missions (state, updated, snapshot)")
        connection.execute("INSERT INTO missions VALUES ('finished', 1, '{}')")
        row = (state, 2, json.dumps(snapshot))
        connection.execute("INSERT INTO missions VALUES (?, ?, ?)", row)
    return exporter.SimulatorCollector(tmp_path, port=1)


def test_running_mission(tmp_path):
    found = values(simulator(tmp_path, "running"))
    assert found[("residia_executor_up",)] == 0
    assert found[("residia_mission_active",)] == 1
    assert found[("residia_missions", "finished")] == 1
    assert found[("residia_mission_points_captured",)] == 3
    assert found[("residia_drone_battery_percent",)] == 64.5


def test_failed_mission_is_not_active(tmp_path):
    found = values(simulator(tmp_path, "failed"))
    assert found[("residia_mission_active",)] == 0
    assert found[("residia_missions", "failed")] == 1


def test_broken_collector_is_reported(tmp_path):
    safe = exporter.Safe("simulator", exporter.SimulatorCollector(tmp_path, port=1))
    assert values(safe) == {("residia_exporter_simulator_success",): 0}


def test_only_project_containers(monkeypatch):
    def container(name, project):
        return {
            "Names": name,
            "State": "running",
            "Status": "Up 2 minutes (healthy)",
            "Labels": f"com.docker.compose.project={project},a=b",
        }

    answers = {
        "ps": [container("residia-api-1", "residia"), container("x", "other")],
        "stats": [
            {"Name": "residia-api-1", "CPUPerc": "1.5%", "MemUsage": "2MiB / 1GiB"}
        ],
    }
    collector = exporter.DockerCollector()
    monkeypatch.setattr(collector, "run", lambda command, *_: answers[command])
    found = values(collector)
    assert found[("residia_container_memory_bytes", "residia-api-1")] == 2 * 2**20
    assert found[("residia_container_healthy", "residia-api-1")] == 1
    assert not [key for key in found if "x" in key]


def test_host_metrics():
    assert ("residia_host_memory_percent",) in values(exporter.HostCollector())
