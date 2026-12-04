"""Phase 4: the reconstructed map of a run is served from the run's own files,
for administrators only, and missing pieces are reported as unavailable."""
import json
import struct

from app.config import settings

MISSION = "c880868e-7eb0-4d77-8a2b-c7fb931100ed"
RUN = "full_inspection_20261201_120000_1"


def _run(tmp_path, monkeypatch, with_map=True):
    run = tmp_path / RUN
    (run / "analysis").mkdir(parents=True)
    (run / "app_mission.json").write_text(json.dumps({"mission_id": MISSION, "run_id": RUN}))
    (run / "coverage_plan.json").write_text(json.dumps({"waypoints": [{"x": 1, "y": 2, "z": 3}, {"x": 4, "y": 5, "z": 6}]}))
    (run / "analysis/navigation_position.csv").write_text("time_s,x_m,y_m,z_m\n0,0,0,0\n1,1,1,1\n")
    if with_map:
        points = [(0.0, 0.0, 1.0), (0.05, 0.0, 1.0), (3.0, 0.0, 1.0)]   # first two share a 0.4 m display voxel
        header = ("ply\nformat binary_little_endian 1.0\nelement vertex 3\nproperty float x\nproperty float y\n"
                  "property float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n").encode()
        (run / "analysis/octomap.ply").write_bytes(header + b"".join(struct.pack("<fffBBB", *p, 1, 2, 3) for p in points))
    monkeypatch.setattr(settings, "simulator_runs_path", tmp_path)


def test_run_map_serves_octomap_and_trajectories_to_admin_only(client, auth, tmp_path, monkeypatch):
    _run(tmp_path, monkeypatch)
    url = f"/api/saada/missions/{MISSION}/runs/{RUN}/map"
    for role in ("client", "tech"):
        assert client.get(url, headers=auth[role]).status_code == 403
    body = client.get(url, headers=auth["admin"]).json()
    assert body["octomap"]["available"] is True and body["octomap"]["voxels"] == 3 and body["octomap"]["shown"] == 2
    assert body["planned"] == [[1, 2, 3], [4, 5, 6]]
    assert body["flown"] == [[0, 0, 0], [1, 1, 1]] and body["estimated"] == []
    other = "11111111-2222-3333-4444-555555555555"
    assert client.get(f"/api/saada/missions/{other}/runs/{RUN}/map", headers=auth["admin"]).status_code == 404


def test_missing_map_is_reported_not_invented(client, auth, tmp_path, monkeypatch):
    _run(tmp_path, monkeypatch, with_map=False)
    body = client.get(f"/api/saada/missions/{MISSION}/runs/{RUN}/map", headers=auth["admin"]).json()
    assert body["octomap"]["available"] is False and "reason" in body["octomap"]
