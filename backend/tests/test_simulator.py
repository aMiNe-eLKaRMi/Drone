import json
import urllib.error
import pytest
from sqlalchemy import select, func
from app.config import settings
from app.database import SessionLocal
from app.models import Apartment, Building, ClientApartment, Residence, Zone
from app.models import Attachment, Inspection, Report, User
from app.report_versions import publish_version
from app.access import accessible
from fastapi import HTTPException
from app import simulator


def test_live_api_compacts_campaign_geometry_but_keeps_progress_and_proof_links():
    plan={"mission_id":"m1","scope":"residence","target_references":[],
          "inspection_points":1628,"transit_segments":240,"building_count":16,
          "waypoints":[{"x":i,"y":i,"target":"large"} for i in range(1628)],
          "unavailable_views":[{"building_id":"B01","facade_id":"F2","reason":"blocked","geometry":[1,2,3]}]}
    compact_plan=simulator._compact_plan(plan)
    assert compact_plan["inspection_points"]==1628
    assert compact_plan["unavailable_views"]==[
        {"building_id":"B01","facade_id":"F2","reason":"blocked"}]
    assert "waypoints" not in compact_plan

    snapshot={"id":"m1","state":"running","flight":{"armed":True},
              "runs":[{"run_id":"run1","run_status":{"mission":"runtime_failed",
                  "sortie":{"total_keys":[f"k{i}" for i in range(1628)],"selected_keys":["k1"]}},
                  "frames":[{"name":"photo.jpg","context":{"coverage_key":"k1"}}]}]}
    compact=simulator._compact_executor(snapshot)
    run=compact["runs"][0]
    assert compact["flight"]["armed"] is True
    assert run["frames"][0]["context"]["coverage_key"]=="k1"
    assert run["run_status"]["sortie"]["campaign_total_count"]==1628
    assert "total_keys" not in run["run_status"]["sortie"]
    assert len(json.dumps(compact))<5_000


def test_live_run_is_not_imported_before_export_finishes():
    active_run={"mission_summary":{"landing_result":{"status":"pending"}}}
    assert simulator._run_export_terminal(active_run) is False
    assert simulator._run_export_terminal({**active_run,"run_status":{"export":"running"}}) is False
    assert simulator._run_export_terminal({**active_run,"run_status":{"export":"succeeded"}}) is True
    assert simulator._run_export_terminal({**active_run,"run_status":{"export":"csv_only"}}) is True


def test_detection_is_linked_only_to_a_unique_nearby_surface():
    waypoints=[
        {"waypoint_id":"WP_0001","building_id":"B01","facade_id":"F1","floor_ref":"E1",
         "target_x":1.,"target_y":2.,"target_z":3.,"apartment_candidates":["A1"]},
        {"waypoint_id":"WP_0002","building_id":"B02","facade_id":"F2","floor_ref":"E1",
         "target_x":20.,"target_y":2.,"target_z":3.,"apartment_candidates":["A2"]},
    ]
    located=simulator._detection_location({"world_position":[1.2,2.,3.]},waypoints)
    assert located["waypoint"]["building_id"]=="B01"
    assert located["distance_m"]==pytest.approx(.2)
    assert simulator._detection_location({"world_position":[10.,2.,3.]},waypoints) is None
    assert simulator._detection_location({"world_position":[float("nan"),2.,3.]},waypoints) is None


def test_detection_tie_remains_unattributed():
    points=[{"target_x":-1.,"target_y":0.,"target_z":0.},
            {"target_x":1.,"target_y":0.,"target_z":0.}]
    assert simulator._detection_location({"world_position":[0.,0.,0.]},points) is None


def metadata_file(tmp_path, monkeypatch):
    source = {
        "residia": {
            "status": "mapped_and_landmarks_verified",
            "residence_ref": "SAADA-PREVIEW-42",
            "buildings": [{"reference":"SAADA-PREVIEW-42-B01","source_building_id":"preview_B000"}],
            "floors": [{"reference":"SAADA-PREVIEW-42-B01-E00","floor":0,"building_reference":"SAADA-PREVIEW-42-B01","apartments":["SAADA-PREVIEW-42-B01-E00-A01"]}],
            "facades": [{"reference":"SAADA-PREVIEW-42-B01-FAC1","name":"Façade 1","geometry_node":"Facade_preview_B000_1","building_reference":"SAADA-PREVIEW-42-B01"}],
            "apartments": [{"reference":"SAADA-PREVIEW-42-B01-E00-A01","floor":0,"building_reference":"SAADA-PREVIEW-42-B01","floor_reference":"SAADA-PREVIEW-42-B01-E00","area_m2":None,"room_count":None}],
        }
    }
    path=tmp_path/"residence_saada.metadata.json"; path.write_text(json.dumps(source))
    monkeypatch.setattr(settings,"simulator_metadata_path",path)


def test_saada_import_is_idempotent_and_does_not_invent_dimensions(client, auth, tmp_path, monkeypatch):
    metadata_file(tmp_path,monkeypatch)
    first=client.post("/api/saada/import",headers=auth["admin"])
    second=client.post("/api/saada/import",headers=auth["admin"])
    assert first.status_code==200,first.text
    assert second.status_code==200,second.text
    assert first.json()["apartments_added"]==1
    assert second.json()["apartments_added"]==0
    with SessionLocal() as db:
        apt=db.scalar(select(Apartment).where(Apartment.reference=="SAADA-PREVIEW-42-B01-E00-A01"))
        assert apt.surface is None and apt.rooms is None
        assert db.scalar(select(func.count()).select_from(Building).where(Building.reference=="SAADA-PREVIEW-42-B01"))==1
        assert db.scalar(select(func.count()).select_from(Zone))>=2


def test_client_apartment_association_scopes_saada_tree(client, auth, tmp_path, monkeypatch):
    metadata_file(tmp_path,monkeypatch)
    client.post("/api/saada/import",headers=auth["admin"])
    with SessionLocal() as db:
        apt=db.scalar(select(Apartment).where(Apartment.reference=="SAADA-PREVIEW-42-B01-E00-A01"))
        apt_id=apt.id
    catalog=client.get("/api/catalog",headers=auth["admin"]).json()
    client_id=next(u["id"] for u in catalog["users"] if u["email"]=="yasmine@residia.demo")
    other_id=next(u["id"] for u in catalog["users"] if u["email"]=="mehdi@residia.demo")
    linked=client.post(f"/api/saada/clients/{client_id}/apartments/{apt_id}",headers=auth["admin"])
    assert linked.status_code==201,linked.text
    # Link Yasmine's existing token to the new stable apartment and prove the
    # other client remains isolated.
    session=client.post("/api/auth/login",json={"email":"yasmine@residia.demo","password":"DemoResidia2026!"}).json()["access_token"]
    visible=client.get("/api/saada/tree",headers={"Authorization":"Bearer "+session})
    assert visible.status_code==200
    assert visible.json()["buildings"][0]["apartments"][0]["id"]==apt_id
    other_visible=client.get("/api/saada/tree",headers=auth["other"])
    assert other_visible.status_code==200 and other_visible.json()["buildings"]==[]
    denied=client.post(f"/api/saada/clients/{other_id}/apartments/{apt_id}",headers=auth["client"])
    assert denied.status_code==403
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(ClientApartment).where(ClientApartment.apartment_id==apt_id))==1


def test_run_import_preserves_capture_metadata_and_is_idempotent(client, auth, tmp_path, monkeypatch):
    metadata_file(tmp_path,monkeypatch)
    client.post("/api/saada/import",headers=auth["admin"])
    runs=tmp_path/"runs"; run_id="full_inspection_20261112_120000_1234"; root=runs/run_id
    frames=root/"inspection_frames"; frames.mkdir(parents=True)
    (root/"coverage_plan.json").write_text(json.dumps({"waypoints":[{"building_id":"SAADA-PREVIEW-42-B01"}],"plan_sha256":"abc"}))
    (root/"mission_summary.json").write_text(json.dumps({"status":"MISSION_INCOMPLETE","landing_result":{"status":"emergency_elsewhere","horizontal_error_m":5.0},"stop_reason":"test"}))
    (root/"anomalies").mkdir()
    (root/"anomalies/inspection_report.json").write_text(json.dumps({"raw_detections":1,"candidate_anomalies":0,"unique_confirmed_anomalies":0,"anomalies":[]}))
    (frames/"initial_0001_1.json").write_text(json.dumps({"request_id":"initial_0001_1","accepted":True,"waypoint":1,"inspection_context":{"mission_target_references":{"building_ref":"SAADA-PREVIEW-42-B01","facade_ref":"SAADA-PREVIEW-42-B01-FAC1","apartment_candidates":["SAADA-PREVIEW-42-B01-E00-A01"],"apartment_association":"to_confirm"}},"camera_pose":{"stamp_ns":42},"image_sha256":"abc"}))
    (frames/"initial_0001_1.jpg").write_bytes(b"test-jpeg")
    # Revisit sidecars can carry explicit null target references; waypoint 1
    # resolves to the archived plan, while the apartment stays unconfirmed.
    (frames/"revisit_0001_1.json").write_text(json.dumps({"request_id":"revisit_0001_1","accepted":True,"waypoint":1,"inspection_context":{"mission_target_references":None},"camera_pose":{"stamp_ns":43},"image_sha256":"def"}))
    (frames/"revisit_0001_1.jpg").write_bytes(b"test-revisit-jpeg")
    monkeypatch.setattr(settings,"simulator_runs_path",runs)
    first=client.post(f"/api/saada/runs/{run_id}/import",headers=auth["admin"])
    second=client.post(f"/api/saada/runs/{run_id}/import",headers=auth["admin"])
    assert first.status_code==200,first.text
    assert first.json()["captures_imported"]==2 and not first.json()["safe_landing"]
    assert second.json()["already_imported"] is True
    third=client.post(f"/api/saada/runs/{run_id}/import",headers=auth["admin"])
    assert third.json()["already_imported"] is True
    with SessionLocal() as db:
        # Status polling re-imports finished runs: no audit row per poll.
        from app.models import AuditLog
        rows=db.scalars(select(AuditLog).where(AuditLog.action=="Run Saada importé",AuditLog.detail.contains(run_id))).all()
        assert len(rows)==1,[r.detail for r in rows]
    with SessionLocal() as db:
        inspection=db.get(Inspection,first.json()["inspection_id"])
        attachment=db.scalar(select(Attachment).where(Attachment.inspection_id==inspection.id))
        assert inspection.status=="cancelled"
        assert attachment.source_metadata["apartment_association"]=="to_confirm"
        assert attachment.source_metadata["apartment_candidates"]==["SAADA-PREVIEW-42-B01-E00-A01"]
        revisit=db.scalar(select(Attachment).where(Attachment.inspection_id==inspection.id,Attachment.source_metadata["request_id"].as_string()=="revisit_0001_1"))
        assert revisit is not None
        assert revisit.source_metadata["facade_ref"]=="SAADA-PREVIEW-42-B01-FAC1"
        assert revisit.source_metadata["apartment_association"]=="to_confirm"


def test_reports_follow_current_explicit_client_apartment_links(client, auth, tmp_path, monkeypatch):
    metadata_file(tmp_path,monkeypatch)
    client.post("/api/saada/import",headers=auth["admin"])
    with SessionLocal() as db:
        apt=db.scalar(select(Apartment).where(Apartment.reference=="SAADA-PREVIEW-42-B01-E00-A01"))
        yasmine=db.scalar(select(User).where(User.email=="yasmine@residia.demo"))
        admin=db.scalar(select(User).where(User.email=="admin@residia.demo"))
        db.add(ClientApartment(client_id=yasmine.id,apartment_id=apt.id,created_by_id=admin.id))
        ins=Inspection(reference="SIM-REPORT-TEST",title="Saada test",building_id=apt.building_id,target_type="apartment",responsible_id=admin.id,scheduled_date=__import__('datetime').date.today(),status="completed",conclusion="À vérifier",apartments=[apt])
        db.add(ins); db.flush()
        report=publish_version(db,ins,admin); ins.published=True; db.commit(); report_id=report.id
        assert accessible(db,"reports",report_id,yasmine).id==report_id
        mehdi=db.scalar(select(User).where(User.email=="mehdi@residia.demo"))
        try:
            accessible(db,"reports",report_id,mehdi)
            assert False,"un autre client ne doit pas voir le rapport"
        except HTTPException as exc:
            assert exc.status_code==404


def test_mission_api_validates_scope_and_start_is_idempotent(client,auth,tmp_path,monkeypatch):
    metadata_file(tmp_path,monkeypatch)
    client.post("/api/saada/import",headers=auth["admin"])
    calls=[]
    def executor(method,path,payload=None):
        calls.append((method,path,payload))
        if path=="/plan":
            return {"mission_id":payload["mission_id"],"state":"planning","error":"","plan":{}}
        if path.startswith("/plan/"):
            return {"mission_id":path.rsplit("/",1)[-1],"state":"planned","error":"","plan":{"inspection_points":2,"transit_segments":3,"building_count":1,"unavailable_targets":[],"unavailable_views":[],"shared_surfaces":1,"waypoints":[{},{}]}}
        if path=="/start": return {"id":payload["mission_id"],"state":"running","runs":[]}
        if path=="/stop": return {"id":payload["mission_id"],"state":"stop_requested","runs":[]}
        if path=="/status": return {"id":payload["mission_id"],"state":"running","runs":[]}
        raise AssertionError(path)
    monkeypatch.setattr(simulator,"_executor",executor)
    invalid=client.post("/api/saada/missions/plan",headers=auth["client"],json={"scope":"apartments","target_references":["x"]})
    assert invalid.status_code==403
    invalid=client.post("/api/saada/missions/plan",headers=auth["admin"],json={"scope":"apartments","target_references":["not-saada"]})
    assert invalid.status_code==422
    planned=client.post("/api/saada/missions/plan",headers=auth["admin"],json={"scope":"apartments","target_references":["SAADA-PREVIEW-42-B01-E00-A01"]})
    assert planned.status_code==200,planned.text
    mission_request=planned.json()
    assert mission_request["status"]=="planning"
    planned=client.get(f"/api/saada/missions/{mission_request['mission_id']}/plan",headers=auth["admin"])
    assert planned.status_code==200,planned.text
    assert planned.json()["status"]=="planned"
    mission={**mission_request,**planned.json()}
    started=client.post(f"/api/saada/missions/{mission['mission_id']}/start",headers=auth["admin"])
    again=client.post(f"/api/saada/missions/{mission['mission_id']}/start",headers=auth["admin"])
    assert started.status_code==202 and started.json()["status"]=="running"
    assert again.status_code==202 and again.json()["idempotent"] is True
    assert len([c for c in calls if c[1]=="/start"])==1
    stopped=client.post(f"/api/saada/missions/{mission['mission_id']}/stop",headers=auth["admin"])
    assert stopped.status_code==200 and stopped.json()["status"]=="stop_requested"


def test_recovery_ack_is_admin_only_and_preserves_terminal_failure(client,auth,monkeypatch):
    from uuid import uuid4
    with SessionLocal() as db:
        admin=db.scalar(select(User).where(User.email=="admin@residia.demo"))
        admin_id=admin.id
        mission_id=str(uuid4())
        db.add(simulator.SimulatorMission(id=mission_id,idempotency_key=uuid4().hex,
            requested_by_id=admin.id,scope="residence",target_references=[],
            status="recovery_required",executor_status={"return_result":{"status":"outside_H"}},
            plan={"inspection_points":1628},error="landing_outside_H; checkpoint conserved"))
        db.commit()
    calls=[]
    def executor(method,path,payload=None):
        calls.append((method,path,payload))
        assert path=="/recovery/ack"
        return {"id":mission_id,"state":"failed","error":"recovery_acknowledged_after_disarmed_terminal_landing"}
    monkeypatch.setattr(simulator,"_executor",executor)
    denied=client.post(f"/api/saada/missions/{mission_id}/acknowledge-recovery",headers=auth["client"])
    assert denied.status_code==403
    accepted=client.post(f"/api/saada/missions/{mission_id}/acknowledge-recovery",headers=auth["admin"])
    assert accepted.status_code==200,accepted.text
    assert accepted.json()["status"]=="failed"
    assert calls==[("POST","/recovery/ack",{"mission_id":mission_id})]
    with SessionLocal() as db:
        row=db.get(simulator.SimulatorMission,mission_id)
        assert row.status=="failed"
        assert row.plan=={"inspection_points":1628}


def test_safe_ground_abort_retry_accepts_recovery_required_only_for_admin(client,auth,monkeypatch):
    from uuid import uuid4
    mission_id=str(uuid4())
    with SessionLocal() as db:
        admin=db.scalar(select(User).where(User.email=="admin@residia.demo"))
        admin_id=admin.id
        db.add(simulator.SimulatorMission(id=mission_id,idempotency_key=uuid4().hex,
            requested_by_id=admin.id,scope="residence",target_references=[],
            status="recovery_required",executor_status={"last_run":"runtime_failed"},
            plan={"inspection_points":2},error="runtime_failed; zero captures"))
        db.commit()
    calls=[]
    def executor(method,path,payload=None):
        calls.append((method,path,payload))
        assert path=="/recovery/startup-retry"
        return {"id":mission_id,"state":"queued","retry":{"explicit_admin_action":True,
            "failed_run_id":"full_inspection_20261126_090802_43210"}}
    monkeypatch.setattr(simulator,"_executor",executor)

    denied=client.post(f"/api/saada/missions/{mission_id}/retry-safe-startup",headers=auth["client"])
    assert denied.status_code==403
    resumed=client.post(f"/api/saada/missions/{mission_id}/retry-safe-startup",headers=auth["admin"])
    assert resumed.status_code==200,resumed.text
    assert resumed.json()["status"]=="queued"
    assert calls==[("POST","/recovery/startup-retry",{
        "mission_id":mission_id,"admin_user_id":admin_id,
        "confirmation":"I_RETRY_SAFE_STARTUP_FAILURE"})]


def test_sitl_loss_recovery_requires_admin_and_separate_resume_action(client,auth,monkeypatch):
    from uuid import uuid4
    mission_id=str(uuid4())
    with SessionLocal() as db:
        admin=db.scalar(select(User).where(User.email=="admin@residia.demo"))
        admin_id=admin.id
        db.add(simulator.SimulatorMission(id=mission_id,idempotency_key=uuid4().hex,
            requested_by_id=admin.id,scope="buildings",target_references=["SAADA-PREVIEW-42-B13"],
            status="recovery_required",executor_status={},
            plan={"inspection_points":96},error="recovery_required"))
        db.commit()
    checks={"mission_id":mission_id,"run_id":"full_inspection_20261117_175650_58759",
        "state":"recovery_required","recoverable":True,"verified_points":17,"total_points":96,
        "checkpoint_summary":"17/96 preuves vérifiées","checks":[{"name":"landing","passed":True}]}
    calls=[]
    def executor(method,path,payload=None):
        calls.append((method,path,payload))
        if path=="/recovery/sitl-loss/check": return checks
        if path=="/recovery/sitl-loss/confirm":
            return {"id":mission_id,"state":"interrupted_sitl","error":"interrupted_session_lost",
                "sitl_recovery":{**checks,"state":"interrupted_sitl"},
                "runs":[{"run_id":checks["run_id"],"run_status":{"mission":"interrupted_session_lost",
                    "export":"interrupted_unfinalized","landing_result":{"status":"unconfirmed"}}}]}
        if path=="/recovery/sitl-loss/resume":
            return {"id":mission_id,"state":"queued","resume":{"checkpoint_summary":"17/96 preuves vérifiées"}}
        raise AssertionError(path)
    monkeypatch.setattr(simulator,"_executor",executor)

    denied=client.post(f"/api/saada/missions/{mission_id}/sitl-loss-check",headers=auth["client"])
    assert denied.status_code==403
    checked=client.post(f"/api/saada/missions/{mission_id}/sitl-loss-check",headers=auth["admin"])
    assert checked.status_code==200 and checked.json()["recoverable"] is True
    assert calls[-1]==("POST","/recovery/sitl-loss/check",{"mission_id":mission_id})

    confirmed=client.post(f"/api/saada/missions/{mission_id}/confirm-sitl-loss",headers=auth["admin"])
    assert confirmed.status_code==200 and confirmed.json()["status"]=="interrupted_sitl"
    assert confirmed.json()["executor"]["runs"][0]["run_status"]["landing_result"]["status"]=="unconfirmed"
    assert calls[-1][1:]==("/recovery/sitl-loss/confirm",{
        "mission_id":mission_id,"admin_user_id":admin_id,"confirmation":"I_CONFIRM_SITL_SESSION_LOSS"})
    with SessionLocal() as db:
        row=db.get(simulator.SimulatorMission,mission_id)
        assert row.status=="interrupted_sitl"
        assert "non confirmé" in row.error

    resumed=client.post(f"/api/saada/missions/{mission_id}/resume-sitl-loss",headers=auth["admin"])
    assert resumed.status_code==200 and resumed.json()["status"]=="queued"
    assert calls[-1][1:]==("/recovery/sitl-loss/resume",{
        "mission_id":mission_id,"admin_user_id":admin_id,"confirmation":"I_RESUME_SITL_MISSION"})


def test_outside_h_restart_is_admin_only_and_keeps_failed_landing_provenance(client,auth,monkeypatch):
    from uuid import uuid4
    mission_id=str(uuid4())
    with SessionLocal() as db:
        admin=db.scalar(select(User).where(User.email=="admin@residia.demo"))
        admin_id=admin.id
        db.add(simulator.SimulatorMission(id=mission_id,idempotency_key=uuid4().hex,
            requested_by_id=admin.id,scope="buildings",target_references=["SAADA-PREVIEW-42-B13"],
            status="recovery_required",executor_status={},plan={"inspection_points":96},
            error="landing_outside_H"))
        db.commit()
    checks={"mission_id":mission_id,"run_id":"full_inspection_20261118_181809_17540",
        "state":"recovery_required","recoverable":True,"verified_points":24,"total_points":96,
        "last_landing_error_m":22.7727,"checkpoint_summary":"24/96 preuves vérifiées",
        "checks":[{"name":"terminal_landing_and_disarm_confirmed","passed":True}]}
    calls=[]
    def executor(method,path,payload=None):
        calls.append((method,path,payload))
        if path=="/recovery/outside-h/check": return checks
        if path=="/recovery/outside-h/restart":
            return {"id":mission_id,"state":"running","error":"",
                "resume":{"explicit_admin_action":True,"previous_run_id":checks["run_id"],
                    "checkpoint_summary":checks["checkpoint_summary"],"fresh_sitl_at_H":True,
                    "normal_preflight_required":True}}
        raise AssertionError(path)
    monkeypatch.setattr(simulator,"_executor",executor)

    denied=client.post(f"/api/saada/missions/{mission_id}/outside-h-restart-check",headers=auth["client"])
    assert denied.status_code==403
    checked=client.post(f"/api/saada/missions/{mission_id}/outside-h-restart-check",headers=auth["admin"])
    assert checked.status_code==200 and checked.json()["recoverable"] is True
    assert calls[-1]==("POST","/recovery/outside-h/check",{"mission_id":mission_id})

    resumed=client.post(f"/api/saada/missions/{mission_id}/resume-after-outside-h",headers=auth["admin"])
    assert resumed.status_code==200 and resumed.json()["status"]=="running"
    assert resumed.json()["executor"]["resume"]["fresh_sitl_at_H"] is True
    assert calls[-1][1:]==("/recovery/outside-h/restart",{
        "mission_id":mission_id,"admin_user_id":admin_id,
        "confirmation":"I_CONFIRM_FRESH_SITL_AFTER_OUTSIDE_H"})


def test_acknowledged_outside_h_landing_does_not_relock_on_status_poll():
    snapshot={"state":"failed",
        "error":"recovery_acknowledged_after_disarmed_terminal_landing",
        "runs":[{"run_status":{"mission":"navigation_failed",
            "return_result":{"status":"outside_H"}}}]}
    assert simulator._terminal_run_state(snapshot)=="failed"
    snapshot["error"]="landing_outside_H"
    assert simulator._terminal_run_state(snapshot)=="recovery_required"


def test_executor_connection_failure_reports_actionable_cause_without_secret(tmp_path,monkeypatch,caplog):
    secret=b"local-test-secret-that-is-not-logged-0123456789"
    secret_path=tmp_path/"executor.secret";secret_path.write_bytes(secret)
    monkeypatch.setattr(settings,"simulator_executor_secret_path",secret_path)
    monkeypatch.setattr(settings,"simulator_executor_url","http://executor-test.local:8765")
    def refused(*args,**kwargs):
        raise urllib.error.URLError(ConnectionRefusedError(111,"Connection refused"))
    monkeypatch.setattr(simulator.urllib.request,"urlopen",refused)
    with pytest.raises(HTTPException) as caught:
        simulator._executor("POST","/stop",{"mission_id":"test-mission"})
    assert caught.value.status_code==503
    assert "executor-test.local:8765" in caught.value.detail
    assert "ConnectionRefusedError" in caught.value.detail
    assert "errno=111" in caught.value.detail
    assert secret.decode() not in caught.value.detail
    assert "reason_type=ConnectionRefusedError" in caplog.text
