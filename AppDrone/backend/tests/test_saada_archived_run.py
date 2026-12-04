from pathlib import Path


def test_import_archived_saada_run_without_claiming_safe_return(client, auth):
    run_id="full_inspection_20261112_084444_2987"
    if not (Path("/simulator/rosbags")/run_id).is_dir():
        return
    imported=client.post("/api/saada/import",headers=auth["admin"])
    assert imported.status_code==200,imported.text
    result=client.post(f"/api/saada/runs/{run_id}/import",headers=auth["admin"])
    assert result.status_code==200,result.text
    body=result.json()
    assert body["captures_imported"]==24
    assert body["raw_detection_count"]==1
    assert body["safe_landing"] is True
