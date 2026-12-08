import json
import math
import urllib.error
import pytest
from sqlalchemy import select, func
from app.config import settings
from app.database import SessionLocal
from app.models import Apartment, Building, ClientApartment, Zone
from app.models import Anomaly, Attachment, Inspection, User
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


def _unit_run(tmp_path, run_id):
    """Run of an apartment mission: one facade, zones in the run frame."""
    a01, a02 = "SAADA-PREVIEW-42-B01-E00-A01", "SAADA-PREVIEW-42-B01-E00-A02"
    base = dict(building_ref="SAADA-PREVIEW-42-B01", facade_ref="SAADA-PREVIEW-42-B01-FAC1", floor_ref="SAADA-PREVIEW-42-B01-E00", axis=1, sign=-1, plane=10.0)
    zones = [dict(base, id="Z1", kind="apartment", apartment_ref=a01, tangent=[-8, -.25], z=[3.2, 5.9]),
             dict(base, id="Z2", kind="apartment", apartment_ref=a02, tangent=[.25, 8], z=[3.2, 5.9]),
             dict(base, id="Z3", kind="separation", between=[a01, a02], label="limite entre deux logements (mur mitoyen)", tangent=[-.25, .25], z=[3.2, 5.9]),
             dict(base, id="Z4", kind="common", label="élément de rez-de-chaussée non rattaché à un logement (entrée probable)", tangent=[-1, 1], z=[0, 2.4])]
    facades = {"SAADA-PREVIEW-42-B01": [dict(reference=base["facade_ref"], axis=1, sign=-1, plane=10.0, tangent=[-8, 8], z=[0, 9])]}
    view = dict(building_id=base["building_ref"], facade_id=base["facade_ref"], floor_ref=base["floor_ref"], target_apartment_ref=a01,
                apartment_surface_id="Z1", apartment_candidates=[a01], target_x=-4, target_y=10, target_z=4.55)
    waypoints = [dict(view, coverage_key=f"k{i}", waypoint_id=f"WP_000{i}") for i in (1, 2, 3)]
    root = tmp_path/"runs"/run_id; frames = root/"inspection_frames"; frames.mkdir(parents=True)
    (root/"coverage_plan.json").write_text(json.dumps({"waypoints": waypoints, "plan_sha256": "abc",
        "apartment_surfaces": {"zones": zones, "facades": facades, "camera": {"horizontal_fov": math.radians(75), "width": 1280, "height": 720}}}))
    (root/"mission_summary.json").write_text(json.dumps({"status": "MISSION_COMPLETE", "landing_result": {"status": "landed_on_H", "horizontal_error_m": .05}}))
    (root/"anomalies").mkdir()
    anomalies = [dict(id="on-cell", class_name="crack", confidence=.9, world_position=[-4, 10.0, 4.5]),
                 dict(id="in-air", class_name="crack", confidence=.9, world_position=[-4, 7.6, 4.5]),
                 dict(id="entrance", class_name="crack", confidence=.9, world_position=[0, 10.05, 1.0]),
                 dict(id="party-wall", class_name="crack", confidence=.9, world_position=[0, 9.9, 4.5])]
    (root/"anomalies/inspection_report.json").write_text(json.dumps({"raw_detections": 4, "anomalies": anomalies}))
    level = [-math.sqrt(.5), 0., 0., math.sqrt(.5)]          # optical frame looking +y, level
    poses = {"1": ([-4, 7.5, 4.55], level), "2": ([-1.0, 7.5, 4.55], level), "3": None}
    for i, pose in poses.items():
        ctx = {"coverage_key": f"k{i}", "mission_target_references": {"building_ref": base["building_ref"], "facade_ref": base["facade_ref"],
               "floor_ref": base["floor_ref"], "apartment_candidates": [a01], "apartment_association": "to_confirm"}}
        camera_pose = {"frame_id": "odom", "position": pose[0], "orientation_xyzw": pose[1]} if pose else {"stamp_ns": 1}
        (frames/f"initial_000{i}_1.json").write_text(json.dumps({"request_id": f"initial_000{i}_1", "accepted": True, "waypoint": int(i),
            "inspection_context": ctx, "camera_pose": camera_pose, "image_sha256": "x"}))
        (frames/f"initial_000{i}_1.jpg").write_bytes(b"jpeg")
    return a01


def test_unit_mission_links_photos_by_pose_and_never_attributes_defects_from_presumed_sectors(client, auth, tmp_path, monkeypatch):
    metadata_file(tmp_path, monkeypatch)
    client.post("/api/saada/import", headers=auth["admin"])
    run_id = "full_inspection_20261129_150000_4242"
    a01 = _unit_run(tmp_path, run_id)
    monkeypatch.setattr(settings, "simulator_runs_path", tmp_path/"runs")
    response = client.post(f"/api/saada/runs/{run_id}/import", headers=auth["admin"])
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        inspection = db.get(Inspection, response.json()["inspection_id"])
        assert [a.reference for a in inspection.apartments] == [a01]
        photos = {a.source_metadata["request_id"]: a.source_metadata for a in db.scalars(select(Attachment).where(Attachment.inspection_id == inspection.id))}
        exact, straddling, no_pose = photos["initial_0001_1"], photos["initial_0002_1"], photos["initial_0003_1"]
        assert exact["apartment_ref"] == a01 and exact["apartment_association"] == "exclusive"
        assert exact["attribution_source"] == "exposure_pose" and exact["apartment_shares"] == {a01: 1.0}
        # Pose 3 m to the side: the image also shows the party wall and A02.
        assert straddling["apartment_ref"] is None and straddling["apartment_association"] == "to_confirm"
        assert set(straddling["apartment_candidates"]) == {a01, "SAADA-PREVIEW-42-B01-E00-A02"}
        # Planned intention without exposure pose is not proof.
        assert no_pose["apartment_ref"] is None and no_pose["attribution_source"] == "planned_pose_only"
        found = {a.source_metadata["detection_id"]: a for a in db.scalars(select(Anomaly).where(Anomaly.source == "simulator_yolo"))}
        # A presumed sector is not a proven limit: never linked to the unit/client.
        assert found["on-cell"].apartments == []
        assert found["on-cell"].source_metadata["attribution"] == "presumed_sector"
        assert found["on-cell"].source_metadata["apartment_candidates"] == [a01]
        for name, kind in (("in-air", "ambiguous"), ("entrance", "common"), ("party-wall", "ambiguous")):
            assert found[name].apartments == [] and found[name].source_metadata["attribution"] == kind, name
        assert "hors de toute surface" in found["in-air"].source_metadata["attribution_reason"]
        assert set(found["party-wall"].source_metadata["apartment_candidates"]) <= {a01}


def test_unit_inspection_is_not_complete_when_the_sector_is_not_fully_covered(client, auth, tmp_path, monkeypatch):
    metadata_file(tmp_path, monkeypatch)
    client.post("/api/saada/import", headers=auth["admin"])
    run_id = "full_inspection_20261129_160000_4343"
    a01 = _unit_run(tmp_path, run_id)
    plan_path = tmp_path/"runs"/run_id/"coverage_plan.json"
    plan = json.loads(plan_path.read_text())
    plan["apartment_targets"] = [{"reference": a01, "surfaces": [{"surface_id": "Z1", "facade_ref": "SAADA-PREVIEW-42-B01-FAC1",
        "waypoints": ["WP_0001", "WP_0002", "WP_0003"], "horizontal_coverage": 1.0, "vertical_coverage": .56}]}]
    plan_path.write_text(json.dumps(plan))
    monkeypatch.setattr(settings, "simulator_runs_path", tmp_path/"runs")
    response = client.post(f"/api/saada/runs/{run_id}/import", headers=auth["admin"])
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        inspection = db.get(Inspection, response.json()["inspection_id"])
        coverage = inspection.source_metadata["apartment_sector_coverage"][0]
        # Safe landing on H, but only one of three planned views is in the sector and 56 % of its height.
        assert coverage["status"] == "incomplet" and inspection.status == "in_progress" and inspection.completed_date is None
        assert "incomplet" in inspection.conclusion and "56 % en hauteur" in coverage["reason"] and "1/3" in coverage["reason"]


def test_run_video_is_served_only_when_a_checked_file_exists(client, auth, tmp_path, monkeypatch):
    mission = "8a5c3d1e-0000-4000-8000-000000000001"
    run_id = "full_inspection_20261129_170000_5151"
    run = tmp_path/"runs"/run_id; (run/"analysis").mkdir(parents=True)
    (run/"app_mission.json").write_text(json.dumps({"mission_id": mission}))
    monkeypatch.setattr(settings, "simulator_runs_path", tmp_path/"runs")
    url = f"/api/saada/missions/{mission}/runs/{run_id}/video"
    missing = client.get(url, headers=auth["admin"])
    assert missing.status_code == 409 and "not_recorded" in missing.json()["detail"]
    (run/"analysis/video_status.json").write_text(json.dumps({"state": "recording"}))
    assert client.get(url, headers=auth["admin"]).status_code == 409
    (run/"analysis/video_status.json").write_text(json.dumps({"state": "failed", "reason": "enregistreur vidéo interrompu avant la finalisation"}))
    failed = client.get(url, headers=auth["admin"])
    assert failed.status_code == 409 and "interrompu" in failed.json()["detail"]
    # Announced but absent: never served.
    (run/"analysis/video_status.json").write_text(json.dumps({"state": "available", "path": "flight_video.mp4"}))
    assert client.get(url, headers=auth["admin"]).status_code == 409
    (run/"analysis/flight_video.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    ok = client.get(url, headers=auth["admin"])
    assert ok.status_code == 200 and ok.headers["content-type"] == "video/mp4"
    assert "attachment" in client.get(url+"?download=true", headers=auth["admin"]).headers["content-disposition"]
    assert client.get(url, headers=auth["client"]).status_code == 403
    other = client.get(f"/api/saada/missions/8a5c3d1e-0000-4000-8000-000000000002/runs/{run_id}/video", headers=auth["admin"])
    assert other.status_code == 404
    assert client.get(f"/api/saada/missions/{mission}/runs/..%2f..%2fetc/video", headers=auth["admin"]).status_code in (404, 422)


def test_unit_sector_covered_over_two_sorties_completes_both_inspections(client, auth, tmp_path, monkeypatch):
    """30 Nov 2026: L13/L14 needed two sorties (memory-reserve return, then
    resume); each run alone was declared incomplete although together they
    photographed the whole sector. Coverage is counted over the mission's
    runs, by distinct coverage key (a view re-shot in sortie 2 counts once)."""
    metadata_file(tmp_path, monkeypatch)
    client.post("/api/saada/import", headers=auth["admin"])
    monkeypatch.setattr(settings, "simulator_runs_path", tmp_path/"runs")
    level = [-math.sqrt(.5), 0., 0., math.sqrt(.5)]
    runs = {"full_inspection_20261130_010000_5151": ("1",), "full_inspection_20261130_011000_5252": ("1", "2")}
    ids = []
    for run_id, keep in runs.items():
        a01 = _unit_run(tmp_path, run_id)
        root = tmp_path/"runs"/run_id
        (root/"app_mission.json").write_text(json.dumps({"mission_id": "mission-two-sorties"}))
        (root/"anomalies/inspection_report.json").write_text(json.dumps({"raw_detections": 0, "anomalies": []}))
        plan = json.loads((root/"coverage_plan.json").read_text())
        plan["waypoints"] = plan["waypoints"][:2]
        plan["apartment_targets"] = [{"reference": a01, "surfaces": [{"surface_id": "Z1", "facade_ref": "SAADA-PREVIEW-42-B01-FAC1",
            "waypoints": ["WP_0001", "WP_0002"], "horizontal_coverage": 1.0, "vertical_coverage": 1.0}]}]
        (root/"coverage_plan.json").write_text(json.dumps(plan))
        for i in ("1", "2", "3"):
            side = root/"inspection_frames"/f"initial_000{i}_1.json"
            if i not in keep:
                side.unlink(); (root/"inspection_frames"/f"initial_000{i}_1.jpg").unlink(); continue
            meta = json.loads(side.read_text())
            meta["camera_pose"] = {"frame_id": "odom", "position": [-4, 7.5, 4.55], "orientation_xyzw": level}   # in-sector view
            side.write_text(json.dumps(meta))
        response = client.post(f"/api/saada/runs/{run_id}/import", headers=auth["admin"])
        assert response.status_code == 200, response.text
        ids.append(response.json()["inspection_id"])
        with SessionLocal() as db:
            first = db.get(Inspection, ids[0])
            coverage = first.source_metadata["apartment_sector_coverage"][0]
            if len(ids) == 1:
                assert coverage["status"] == "incomplet" and first.status == "in_progress" and "1/2" in coverage["reason"]
    with SessionLocal() as db:
        for inspection_id in ids:
            inspection = db.get(Inspection, inspection_id)
            coverage = inspection.source_metadata["apartment_sector_coverage"][0]
            assert coverage["status"] == "secteur_présumé_complet", coverage
            assert coverage["surfaces"][0]["photographed_in_sector"] == 2   # k1 shot twice, counted once
            assert inspection.status == "completed" and inspection.completed_date is not None


def test_client_pdf_shows_the_human_review_of_a_yolo_detection_and_hides_candidates(client, auth, tmp_path, monkeypatch):
    """Spec B (30 Nov 2026): the published PDF said « constatées manuellement »
    for a YOLO detection and omitted its state and unit. Reviewed detection:
    state, unit and origin shown. Unreviewed candidate: never shown."""
    from io import BytesIO
    from pypdf import PdfReader
    metadata_file(tmp_path, monkeypatch)
    client.post("/api/saada/import", headers=auth["admin"])
    with SessionLocal() as db:
        apt = db.scalar(select(Apartment).where(Apartment.reference == "SAADA-PREVIEW-42-B01-E00-A01"))
        yasmine = db.scalar(select(User).where(User.email == "yasmine@residia.demo"))
        admin = db.scalar(select(User).where(User.email == "admin@residia.demo"))
        db.add(ClientApartment(client_id=yasmine.id, apartment_id=apt.id, created_by_id=admin.id))
        ins = Inspection(reference="SIM-PDF-YOLO", title="Saada YOLO", building_id=apt.building_id, target_type="apartment",
                         responsible_id=admin.id, scheduled_date=__import__('datetime').date.today(), status="completed",
                         conclusion="Revue faite", apartments=[apt], source="simulator")
        db.add(ins); db.flush()
        db.add(Anomaly(inspection_id=ins.id, title="Détection YOLO : crack", category="crack", description="Fissure revue.",
                       severity="medium", location="Façade", status="confirmed", source="simulator_yolo",
                       apartments=[apt], recipients=[apt]))
        db.add(Anomaly(inspection_id=ins.id, title="Candidate jamais examinée", category="other", description="x",
                       severity="medium", location="Façade", status="to_review", source="simulator_yolo"))
        db.flush()
        report = publish_version(db, ins, admin); ins.published = True; db.commit(); report_id = report.id
    login = client.post("/api/auth/login", json={"email": "yasmine@residia.demo", "password": settings.demo_password})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    response = client.get(f"/api/reports/{report_id}/pdf", headers=headers)
    assert response.status_code == 200, response.text
    text = " ".join(" ".join(p.extract_text() for p in PdfReader(BytesIO(response.content)).pages).split())   # PDF wraps lines
    assert "manuellement" not in text
    assert "État : Confirmée" in text and "Logement(s) concerné(s) :" in text
    assert "détection automatique (YOLO)" in text and "revue humaine" in text
    assert "Candidate jamais examinée" not in text


def test_locked_startup_failure_stays_in_recovery_until_closed():
    """ISS-38: a start interrupted by a WSL power-off is locked by the executor;
    the API must not hide that lock behind « failed »."""
    from app.simulator import _terminal_run_state
    run = {"run_id": "full_inspection_20261130_114607_1666",
           "run_status": {"mission": "startup_failed", "flight_attempted": False, "landing_result": None}}
    assert _terminal_run_state({"state": "recovery_required", "runs": [run]}) == "recovery_required"
    assert _terminal_run_state({"state": "failed", "runs": [run]}) == "failed"
    closed = {"state": "failed", "runs": [run],
              "error": "closed_after_sitl_loss_without_resume: atterrissage non confirmé; aucun nouveau vol"}
    assert _terminal_run_state(closed) == "failed"
    flown = {"run_id": "r2", "run_status": {"mission": "navigation_failed", "return_result": {"status": "failed"}}}
    assert _terminal_run_state(dict(closed, runs=[flown])) == "failed"
    assert _terminal_run_state({"state": "failed", "runs": [flown]}) == "recovery_required"


def test_imported_detection_explains_why_it_was_not_revisited():
    """Phase 10: ANOM_001 (30 Nov) had no safe view; the app must say so."""
    from app.simulator import _revisit_summary
    item = {"id": "ANOM_001", "status": "UNRESOLVED", "history": [
        {"event": "CANDIDATE", "reason": "no safe inspection position"},
        {"event": "UNRESOLVED", "reason": "no safe inspection position"}]}
    label, reason = _revisit_summary(item)
    assert label == "non revisitable"
    assert "aucune position d’inspection sûre" in reason
    oblique = {"status": "OUT_OF_SCOPE", "history": [{"event": "OUT_OF_SCOPE",
               "reason": "aucun point de vue sûr parmi 63 positions (face, obliques ±50°…) : facade_occluded×40"}]}
    assert "63 positions" in _revisit_summary(oblique)[1]
    assert _revisit_summary({"status": "CONFIRMED", "history": []}) == ("revisitée, défaut confirmé par YOLO", "")


def test_client_facing_import_texts_are_readable():
    """ISS-46: no controller jargon (« ABORT_LANDED », « landed_on_H ») nor
    raw validation codes in documents a client may read."""
    from app.simulator import _flight_observations, _revisit_summary
    text = _flight_observations({"status": "ABORT_LANDED", "inspection_waypoints_completed": 6,
                                 "inspection_waypoints_generated": 6}, True)
    assert text == "Inspection par drone (simulation). 6/6 points photographiés. Retour et atterrissage sur l’aire H confirmés."
    assert "ABORT" not in _flight_observations({"status": "ABORT_LANDED"}, False)
    assert "non confirmé" in _flight_observations({}, False)
    reason = _revisit_summary({"status": "OUT_OF_SCOPE", "history": [{"reason":
        "aucun point de vue sûr parmi 63 positions : inside_building_or_obstacle_clearance×54, facade_occluded×9"}]})[1]
    assert "marge d’obstacle insuffisante×54" in reason and "façade masquée×9" in reason
    assert "inside_building" not in reason



def test_acknowledged_landing_is_shown_failed_only_when_the_executor_released_it():
    """ISS-49: the API showed « failed » while the executor still locked the mission."""
    from app.simulator import _terminal_run_state
    err = "recovery_acknowledged_after_disarmed_terminal_landing"
    assert _terminal_run_state({"state": "failed", "error": err, "runs": []}) == "failed"
    assert _terminal_run_state({"state": "recovery_required", "error": err, "runs": []}) == "recovery_required"


def test_kept_session_stop_is_admin_only_audited_and_never_confirms_landing(client,auth,monkeypatch):
    """ISS-48: the kept session can be stopped only through the executor's
    fail-closed decision; refusals are audited too; landing stays unconfirmed."""
    from uuid import uuid4
    from app.models import AuditLog
    from fastapi import HTTPException
    with SessionLocal() as db:
        admin=db.scalar(select(User).where(User.email=="admin@residia.demo"))
        mission_id=str(uuid4())
        db.add(simulator.SimulatorMission(id=mission_id,idempotency_key=uuid4().hex,
            requested_by_id=admin.id,scope="apartments",target_references=["X"],
            status="recovery_required",executor_status={},plan={"inspection_points":6},error="landing_unconfirmed"))
        db.commit()
    calls=[]
    answers={"refuse":True}
    def executor(method,path,payload=None):
        calls.append((path,payload))
        if path=="/recovery/kept-session/check":
            return {"allowed":False,"checks":[{"name":"vehicle_disarmed","passed":False}],"landing_confirmed":False}
        if answers["refuse"]:
            raise HTTPException(409,"Arrêt refusé : PX4 indique ARMÉ.")
        return {"state":"recovery_required","kept_session":{"allowed":True,"reason":"disarmed_on_ground_now","landing_confirmed":False}}
    monkeypatch.setattr(simulator,"_executor",executor)
    for role in ("client","tech"):
        assert client.post(f"/api/saada/missions/{mission_id}/kept-session-check",headers=auth[role]).status_code==403
        assert client.post(f"/api/saada/missions/{mission_id}/kept-session-stop",headers=auth[role]).status_code==403
    check=client.post(f"/api/saada/missions/{mission_id}/kept-session-check",headers=auth["admin"])
    assert check.status_code==200 and check.json()["allowed"] is False
    refused=client.post(f"/api/saada/missions/{mission_id}/kept-session-stop",headers=auth["admin"])
    assert refused.status_code==409
    answers["refuse"]=False
    stopped=client.post(f"/api/saada/missions/{mission_id}/kept-session-stop",headers=auth["admin"])
    assert stopped.status_code==200,stopped.text
    assert stopped.json()["kept_session"]["landing_confirmed"] is False
    assert stopped.json()["status"]=="recovery_required"          # still locked for the SITL procedure
    assert calls[-1][1]["confirmation"]=="I_STOP_KEPT_SESSION"
    with SessionLocal() as db:
        actions=[a.action for a in db.scalars(select(AuditLog).where(AuditLog.detail.like(f"%{mission_id}%")))]
        assert "Arrêt de session conservée refusé" in actions
        assert "Session de simulation conservée arrêtée" in actions
        assert db.get(simulator.SimulatorMission,mission_id).status=="recovery_required"


def test_concurrent_imports_of_one_run_create_one_inspection_and_one_audit_row(client, auth, tmp_path, monkeypatch):
    """Phase 8: status polls from several browser tabs can import the same
    finished run at the same time. Exactly one inspection, one attachment per
    capture and one audit row must result; no request may fail with 500."""
    import pytest
    from concurrent.futures import ThreadPoolExecutor
    from fastapi.testclient import TestClient
    from app.main import app
    from app.database import engine
    from app.models import AuditLog
    if engine.dialect.name!="postgresql":
        pytest.skip("concurrence réelle : exige PostgreSQL (TEST_DATABASE_URL vers residia_test)")
    metadata_file(tmp_path,monkeypatch)
    client.post("/api/saada/import",headers=auth["admin"])
    runs=tmp_path/"runs"; run_id="full_inspection_20261112_130000_4321"; root=runs/run_id
    frames=root/"inspection_frames"; frames.mkdir(parents=True)
    (root/"coverage_plan.json").write_text(json.dumps({"waypoints":[{"building_id":"SAADA-PREVIEW-42-B01"}],"plan_sha256":"abc"}))
    (root/"mission_summary.json").write_text(json.dumps({"status":"MISSION_INCOMPLETE","landing_result":{"status":"emergency_elsewhere","horizontal_error_m":5.0},"stop_reason":"test"}))
    (root/"anomalies").mkdir()
    (root/"anomalies/inspection_report.json").write_text(json.dumps({"raw_detections":0,"candidate_anomalies":0,"unique_confirmed_anomalies":0,"anomalies":[]}))
    for index in range(3):
        (frames/f"initial_000{index}_1.json").write_text(json.dumps({"request_id":f"initial_000{index}_1","accepted":True,"waypoint":1,"inspection_context":{"mission_target_references":{"building_ref":"SAADA-PREVIEW-42-B01","facade_ref":"SAADA-PREVIEW-42-B01-FAC1","apartment_candidates":[],"apartment_association":"to_confirm"}},"camera_pose":{"stamp_ns":40+index},"image_sha256":f"sha{index}"}))
        (frames/f"initial_000{index}_1.jpg").write_bytes(b"jpeg%d"%index)
    monkeypatch.setattr(settings,"simulator_runs_path",runs)
    def one(_):
        with TestClient(app) as local:
            return local.post(f"/api/saada/runs/{run_id}/import",headers=auth["admin"]).status_code
    with ThreadPoolExecutor(max_workers=6) as pool:
        codes=list(pool.map(one,range(6)))
    assert all(code==200 for code in codes),codes
    with SessionLocal() as db:
        inspections=db.scalars(select(Inspection).where(Inspection.external_reference.like(f"simulator:{run_id}%"))).all()
        assert len(inspections)==1,[i.external_reference for i in inspections]
        attachments=db.scalars(select(Attachment).where(Attachment.inspection_id==inspections[0].id)).all()
        assert len(attachments)==3
        rows=db.scalars(select(AuditLog).where(AuditLog.action=="Run Saada importé",AuditLog.detail.contains(run_id))).all()
        assert len(rows)==1,[r.detail for r in rows]


def test_start_rereads_executor_busy_instead_of_the_flag_frozen_at_planning(client,auth,monkeypatch):
    """ISS-59: a residence mission planned while another mission was locked
    kept plan.executor_busy=True and could never be started."""
    from uuid import uuid4
    with SessionLocal() as db:
        admin=db.scalar(select(User).where(User.email=="admin@residia.demo"))
        mission_id=str(uuid4())
        db.add(simulator.SimulatorMission(id=mission_id,idempotency_key=uuid4().hex,requested_by_id=admin.id,
            scope="residence",target_references=[],status="planned",executor_status={},
            plan={"inspection_points":1628,"executor_busy":True}))
        db.commit()
    busy={"value":True}
    calls=[]
    def executor(method,path,payload=None):
        calls.append(path)
        if path.startswith("/plan/"):
            return {"state":"planned","plan":{"inspection_points":1628,"executor_busy":busy["value"]}}
        return {"state":"queued"}
    monkeypatch.setattr(simulator,"_executor",executor)
    refused=client.post(f"/api/saada/missions/{mission_id}/start",headers=auth["admin"])
    assert refused.status_code==409 and "/start" not in calls       # really busy now: refused
    busy["value"]=False
    started=client.post(f"/api/saada/missions/{mission_id}/start",headers=auth["admin"])
    assert started.status_code==202,started.text and calls[-1]=="/start"
    assert started.json()["status"]=="queued"


def test_paused_finished_campaign_can_be_resumed_only_through_executor_checks(client,auth,monkeypatch):
    """ISS-65: a campaign paused by the operator (finished, checkpoint incomplete)
    is resumed by the executor's own checks; a refusal is passed through."""
    from uuid import uuid4
    from fastapi import HTTPException
    with SessionLocal() as db:
        admin=db.scalar(select(User).where(User.email=="admin@residia.demo"))
        mission_id=str(uuid4())
        db.add(simulator.SimulatorMission(id=mission_id,idempotency_key=uuid4().hex,requested_by_id=admin.id,
            scope="residence",target_references=[],status="finished",executor_status={},plan={"inspection_points":1628},
            error="operator_stop_after_sortie"))
        db.commit()
    answers={"refuse":True}
    def executor(method,path,payload=None):
        assert path=="/recovery/startup-retry" and payload["confirmation"]=="I_RETRY_SAFE_STARTUP_FAILURE"
        if answers["refuse"]:
            raise HTTPException(409,"startup_retry_checks_failed")
        return {"state":"queued","retry":{"failed_run_id":"r"}}
    monkeypatch.setattr(simulator,"_executor",executor)
    assert client.post(f"/api/saada/missions/{mission_id}/retry-safe-startup",headers=auth["client"]).status_code==403
    assert client.post(f"/api/saada/missions/{mission_id}/retry-safe-startup",headers=auth["admin"]).status_code==409
    answers["refuse"]=False
    resumed=client.post(f"/api/saada/missions/{mission_id}/retry-safe-startup",headers=auth["admin"])
    assert resumed.status_code==200,resumed.text and resumed.json()["status"]=="queued"


def test_finished_mission_has_no_active_error_but_keeps_its_incident_history(client,auth,monkeypatch):
    """Sortie 13 of cf0c7449 failed outside the H; later sorties finished the campaign. The finished mission must
    not show that old failure as its current error, and the incident must stay in the history."""
    from uuid import uuid4
    with SessionLocal() as db:
        admin=db.scalar(select(User).where(User.email=="admin@residia.demo"))
        mission_id=str(uuid4())
        db.add(simulator.SimulatorMission(id=mission_id,idempotency_key=uuid4().hex,requested_by_id=admin.id,
            scope="residence",target_references=[],status="running",executor_status={},plan={"inspection_points":2},
            error="Navigation en vol : Current position conflicts with updated obstacle clearance"))
        db.commit()
    failed={"run_id":"full_inspection_20261208_024401_295080","failure_stage":"Navigation en vol",
            "first_error":"Current position conflicts with updated obstacle clearance",
            "run_status":{"mission":"navigation_failed","landing_result":{"status":"outside_H","horizontal_error_m":80.3}}}
    ok={"run_id":"full_inspection_20261208_042858_488451","run_status":{"mission":"complete"}}
    snapshot={"id":mission_id,"state":"finished","error":"","runs":[failed,ok]}
    monkeypatch.setattr(simulator,"_executor",lambda method,path,payload=None:snapshot)
    monkeypatch.setattr(simulator,"_terminal_run_state",lambda snap:snap["state"])
    body=client.get(f"/api/saada/missions/{mission_id}",headers=auth["admin"]).json()
    assert body["status"]=="finished" and body["error"]==""
    assert body["incidents"]==[{"run_id":failed["run_id"],"stage":"Navigation en vol","error":failed["first_error"],
                                "mission":"navigation_failed","landing":"outside_H","horizontal_error_m":80.3}]
    history=[m for m in client.get("/api/saada/missions",headers=auth["admin"]).json() if m["mission_id"]==mission_id][0]
    assert history["error"]=="" and history["incidents"]==1
    # The same failure is the active error while the mission itself is failed or locked.
    snapshot["state"]="recovery_required"; snapshot["runs"]=[failed]
    body=client.get(f"/api/saada/missions/{mission_id}",headers=auth["admin"]).json()
    assert body["status"]=="recovery_required" and "Current position conflicts" in body["error"]
