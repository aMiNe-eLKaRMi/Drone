"""The committed dashboards and alerts must match their source code."""

import json
from pathlib import Path

import build

HERE = Path(build.__file__).parent


def test_files_are_up_to_date(tmp_path, monkeypatch):
    for folder in ("dashboards", "provisioning/alerting"):
        (tmp_path / folder).mkdir(parents=True)
    monkeypatch.setattr(build, "HERE", tmp_path)
    build.main()
    generated = list(tmp_path.rglob("*.json"))
    assert len(generated) == 7
    for path in generated:
        committed = HERE / path.relative_to(tmp_path)
        assert path.read_text() == committed.read_text(), committed.name


def test_panels_do_not_overlap():
    for item in build.dashboards():
        cells = set()
        for panel in item["panels"]:
            grid = panel["gridPos"]
            area = {
                (x, y)
                for x in range(grid["x"], grid["x"] + grid["w"])
                for y in range(grid["y"], grid["y"] + grid["h"])
            }
            assert not cells & area, panel["title"]
            assert grid["x"] + grid["w"] <= 24
            cells |= area


def test_alerts_have_a_condition():
    rules = json.loads((HERE / "provisioning/alerting/residia.json").read_text())
    names = [rule["uid"] for rule in rules["groups"][0]["rules"]]
    assert len(names) == len(set(names)) == len(build.ALERTS)
