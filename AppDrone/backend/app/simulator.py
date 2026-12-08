"""Saada simulator inventory import and scoped client access."""
import json
import hashlib
import hmac
import logging
import math
import re
import socket
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from .access import owned_ids
from .config import settings
from . import saada_surfaces
from .database import get_db
from .models import Anomaly, Apartment, Attachment, Building, ClientApartment, Inspection, Purchase, Residence, SimulatorMission, User, Zone, now
from .security import administrator, current_user
from .services import audit
from .ai.service import queue_reference_analysis

router = APIRouter(prefix="/saada", tags=["Résidence Saada"])
from .nomenclature import building_label

logger = logging.getLogger(__name__)


def _compact_plan(plan: dict | None) -> dict:
    """Return planning facts needed by the UI without all waypoint geometry."""
    if not isinstance(plan,dict): return {}
    fields=("mission_id","idempotency_key","scope","target_references",
            "inspection_points","transit_segments","building_count","shared_surfaces",
            "validation_limit","executor_busy","busy_mission_id","plan_sha256")
    result={key:plan[key] for key in fields if key in plan}
    result["unavailable_targets"]=(plan.get("unavailable_targets") or [])[:30]
    result["unavailable_views"]=[{key:view.get(key) for key in
        ("building_id","facade_id","floor_ref","reason") if key in view}
        for view in (plan.get("unavailable_views") or [])[:30]]
    # Per selected unit: its own facade surfaces and the points planned on them.
    result["apartment_targets"]=[{"reference":t.get("reference"),"facades":t.get("facades",[]),"points":t.get("points",0),
        "surfaces":[{key:row.get(key) for key in ("surface_id","facade_ref","floor_ref","horizontal_coverage","vertical_coverage",
                     "planned_associations","unavailable")}|{"points":len(row.get("waypoints") or [])} for row in t.get("surfaces",[])]}
        for t in (plan.get("apartment_targets") or [])[:60] if isinstance(t,dict)]
    return result


def _compact_run_status(status: dict | None) -> dict:
    """Strip campaign-wide key arrays from a run status sent on every poll."""
    if not isinstance(status,dict): return {}
    result=dict(status)
    sortie=result.get("sortie")
    if isinstance(sortie,dict):
        sortie=dict(sortie)
        sortie["selected_count"]=len(sortie.get("selected_keys") or [])
        sortie["campaign_total_count"]=len(sortie.get("total_keys") or [])
        sortie["failed_count"]=len(sortie.get("failed_keys") or [])
        sortie.pop("selected_keys",None);sortie.pop("total_keys",None);sortie.pop("failed_keys",None)
        result["sortie"]=sortie
    return result


def _compact_executor(snapshot: dict | None, history: bool = False) -> dict:
    """Bound the JSON payload while retaining the UI's live state and proof links."""
    if not isinstance(snapshot,dict): return {}
    if history:
        return {key:snapshot.get(key) for key in ("id","state","pid","error") if key in snapshot} | {
            "run_count":len(snapshot.get("runs") or []),"flight":snapshot.get("flight")}
    result={key:snapshot[key] for key in ("id","state","pid","error","flight","stale","plan","imports","resume") if key in snapshot}
    if "plan" in result: result["plan"]=_compact_plan(result["plan"])
    runs=[]
    for run in snapshot.get("runs") or []:
        item={key:run[key] for key in ("run_id","path","started_at","mission_summary",
            "inspection_report","frames","failure_stage","first_error","coverage_preflight","video") if key in run}
        if "run_status" in run: item["run_status"]=_compact_run_status(run["run_status"])
        runs.append(item)
    result["runs"]=runs
    return result


def _run_export_terminal(run: dict) -> bool:
    """Do not import a manifest while the simulator is still writing it."""
    export_state=(run.get("run_status") or {}).get("export")
    # csv_only is a completed export profile: continuous RGB/video was
    # intentionally disabled, while telemetry, capture JPEGs and sidecars
    # have been finalized and validated by the simulator.
    return export_state in {"succeeded", "failed", "csv_only"}


def _flight_observations(summary: dict, safe_landing: bool) -> str:
    """ISS-46: readable observations for client documents. Technical run ids
    and controller states (« ABORT_LANDED ») stay in source_metadata."""
    done,planned=summary.get("inspection_waypoints_completed"),summary.get("inspection_waypoints_generated")
    points=(f" {done}/{planned} points photographiés." if isinstance(done,int) and isinstance(planned,int) and planned else "")
    landing=("Retour et atterrissage sur l’aire H confirmés." if safe_landing
             else "Atterrissage sur l’aire H non confirmé : voir le journal technique de la mission.")
    return f"Inspection par drone (simulation).{points} {landing}"


REVISIT_REASON_CODES_FR={"inside_building_or_obstacle_clearance":"marge d’obstacle insuffisante",
    "facade_occluded":"façade masquée","outside_geofence":"hors zone de vol autorisée",
    "ground_clearance":"trop près du sol","too_close_to_facade":"trop près de la façade",
    "too_far_from_facade":"trop loin de la façade","trajectory_obstructed":"trajet obstrué"}


REVISIT_STATUS_FR={"CONFIRMED":"revisitée, défaut confirmé par YOLO","INSPECTED":"revisitée",
    "FALSE_POSITIVE":"revisitée, non confirmée par YOLO (faux positif probable)",
    "UNRESOLVED":"non revisitable","CANDIDATE":"revisite non effectuée"}


def _revisit_summary(item: dict) -> tuple[str, str]:
    """Phase 10: human-readable revisit outcome of an imported detection."""
    status=str(item.get("status") or "")
    history=item.get("history") or []
    reason=next((h.get("reason") for h in reversed(history) if isinstance(h,dict) and h.get("reason")),"") or ""
    reason_fr=("aucune position d’inspection sûre (marges de sécurité et contrôles de collision respectés)"
               if reason=="no safe inspection position" else reason)
    for code,label in REVISIT_REASON_CODES_FR.items():
        reason_fr=reason_fr.replace(code,label)
    label=REVISIT_STATUS_FR.get(status,status.lower() or "inconnue")
    return label,reason_fr


def _terminal_run_state(snapshot: dict) -> str:
    """Use the latest archived run outcome to correct stale terminal labels."""
    state=snapshot.get("state","running")
    # A human/operator may acknowledge an already-disarmed terminal landing
    # outside H. Keep the inspection failed and preserve the landing evidence,
    # but do not re-lock the executor on every status poll.
    if snapshot.get("error")=="recovery_acknowledged_after_disarmed_terminal_landing":
        # ISS-49: only if the executor really released the mission; a re-lock
        # must stay visible so that the operator can act on it.
        return "recovery_required" if state=="recovery_required" else "failed"
    # ISS-38: closed by an administrator after a recorded SITL loss, without a
    # new flight. Landing stays unconfirmed; never re-lock it on later polls.
    if str(snapshot.get("error") or "").startswith("closed_after_sitl_loss_without_resume"):
        return "failed"
    if state not in {"finished","failed","recovery_required"}:
        return state
    runs=sorted(snapshot.get("runs",[]),key=lambda item:item.get("run_id",""))
    if not runs:
        return state
    latest=runs[-1];status=latest.get("run_status") or {}
    mission_state=status.get("mission")
    if mission_state=="startup_failed":
        # ISS-38 (30 Nov 2026): WSL powered off during a start; the executor
        # could not verify a safe end and kept the mission locked. Showing
        # « failed » hid the recovery panel while every new mission was refused.
        return "recovery_required" if state=="recovery_required" else "failed"
    if mission_state=="navigation_failed":
        landing=status.get("return_result") or (latest.get("mission_summary") or {}).get("return_result") or {}
        resting=status.get("landing_result") or {}
        # Aborted before arming (run 201543): the EXIT trap's verified contact
        # and disarm on H are terminal ground evidence, not a return.
        never_armed=(status.get("flight_attempted") is False and resting.get("status")=="landed_on_H" and
                     status.get("landing_result_source")=="verified_exit_trap_contact" and
                     status.get("disarm_confirmed") is True)
        return "failed" if landing.get("status") in {"returned","landed_on_H"} or never_armed else "recovery_required"
    if mission_state=="succeeded":
        return "finished"
    return state


def _detection_location(item: dict, waypoints: list[dict], max_distance_m: float = 6.0):
    """Resolve a YOLO point only when it is close to one planned facade surface."""
    position=item.get("world_position")
    if not isinstance(position,list) or len(position)!=3 or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in position):
        return None
    ranked=[]
    for waypoint in waypoints:
        target=[waypoint.get(f"target_{axis}",waypoint.get(axis)) for axis in "xyz"]
        if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in target):
            continue
        ranked.append((math.dist(position,target),waypoint))
    ranked.sort(key=lambda pair:pair[0])
    if not ranked or ranked[0][0]>max_distance_m:
        return None
    if len(ranked)>1 and abs(ranked[1][0]-ranked[0][0])<0.15:
        return None
    return {"waypoint":ranked[0][1],"distance_m":ranked[0][0]}


def _executor(method: str, path: str, payload: dict | None = None):
    raw = b"" if method == "GET" else json.dumps(payload or {}, separators=(",", ":")).encode()
    stamp = str(int(time.time()))
    nonce = uuid4().hex
    canonical = "\n".join((stamp, nonce, method, path, hashlib.sha256(raw).hexdigest())).encode()
    try:
        secret = settings.simulator_executor_secret_path.read_bytes().strip()
    except OSError as exc:
        raise HTTPException(503, "L’exécuteur Saada n’est pas configuré côté API.") from exc
    if len(secret) < 32:
        raise HTTPException(503, "Le secret de l’exécuteur Saada est invalide.")
    signature = hmac.new(secret, canonical, hashlib.sha256).hexdigest()
    request = urllib.request.Request(settings.simulator_executor_url + path, data=raw if method != "GET" else None,
        method=method, headers={"Content-Type":"application/json", "X-ADI-Timestamp":stamp,
            "X-ADI-Nonce":nonce, "X-ADI-Signature":signature})
    try:
        # Scheme restricted to http(s) by Settings._executor_url_is_http.
        with urllib.request.urlopen(request, timeout=90) as response:  # nosec B310
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:1000]
        logger.warning("Saada executor rejected method=%s path=%s status=%s detail=%s",
                       method, path, exc.code, detail or "empty response")
        try:
            response_body=json.loads(detail)
        except (TypeError,json.JSONDecodeError):
            response_body={}
        message=response_body.get("message") or response_body.get("error") or detail
        raise HTTPException(exc.code, message or "L’exécuteur a refusé la demande.") from exc
    except urllib.error.URLError as exc:
        reason = exc.reason
        reason_type = type(reason).__name__
        errno = getattr(reason, "errno", None)
        host = urllib.parse.urlsplit(settings.simulator_executor_url).netloc
        logger.error("Saada executor unreachable method=%s path=%s host=%s reason_type=%s errno=%s reason=%s",
                     method, path, host, reason_type, errno, str(reason)[:300])
        if isinstance(reason, (TimeoutError, socket.timeout)):
            detail = f"Délai dépassé vers l’exécuteur Saada ({host}); vérifiez son processus et son port 8765."
        else:
            detail = f"Exécuteur Saada injoignable ({host}, {reason_type}{f' errno={errno}' if errno is not None else ''}); vérifiez le service WSL et le port 8765."
        raise HTTPException(503, detail) from exc
    except (OSError, TimeoutError, json.JSONDecodeError) as exc:
        host = urllib.parse.urlsplit(settings.simulator_executor_url).netloc
        logger.error("Saada executor request failed method=%s path=%s host=%s type=%s errno=%s error=%s",
                     method, path, host, type(exc).__name__, getattr(exc, "errno", None), str(exc)[:300])
        detail = (f"Délai dépassé vers l’exécuteur Saada ({host})." if isinstance(exc, TimeoutError)
                  else f"Connexion à l’exécuteur Saada impossible ({host}, {type(exc).__name__}); vérifiez le service WSL et le port 8765.")
        raise HTTPException(503, detail) from exc


def _validate_targets(scope: str, refs: list[str], db: Session):
    if scope not in {"residence", "buildings", "apartments"} or len(refs) != len(set(refs)):
        raise HTTPException(422, "Périmètre ou cibles invalides.")
    residence = db.scalar(select(Residence).where(Residence.name == "Résidence Saada"))
    if not residence:
        raise HTTPException(409, "Importez d’abord l’inventaire Saada.")
    if scope == "residence":
        if refs: raise HTTPException(422, "Le périmètre résidence ne reçoit pas de cibles.")
    elif scope == "buildings":
        rows = db.scalars(select(Building).where(Building.residence_id == residence.id, Building.reference.in_(refs))).all()
        if not refs or len(rows) != len(refs): raise HTTPException(422, "Un bâtiment sélectionné est introuvable dans Saada.")
    else:
        rows = db.scalars(select(Apartment).join(Building).where(Building.residence_id == residence.id, Apartment.reference.in_(refs))).all()
        if not refs or len(rows) != len(refs): raise HTTPException(422, "Un appartement sélectionné est introuvable dans Saada.")


def _metadata():
    path = settings.simulator_metadata_path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(503, f"Métadonnées Saada indisponibles ({path}): {type(exc).__name__}.")
    if data.get("residia", {}).get("status") != "mapped_and_landmarks_verified":
        raise HTTPException(409, "Les identifiants Saada ne sont pas vérifiés dans les métadonnées.")
    return data


_CENTERS_CACHE: dict = {}


def _building_centers() -> dict[str, list[float]]:
    """Building label anchors in odom metres (mean x/y of its apartment markers, top z).

    Display only; returns {} when the metadata file is unavailable.
    """
    path = settings.simulator_metadata_path
    try:
        stamp = path.stat().st_mtime
        if _CENTERS_CACHE.get("stamp") != stamp:
            markers = json.loads(path.read_text(encoding="utf-8")).get("apartment_markers", [])
            groups: dict[str, list] = {}
            for marker in markers:
                ref = marker.get("apartment_reference") or ""
                pos = marker.get("position_odom_m")
                if "-E" in ref and isinstance(pos, list) and len(pos) == 3:
                    groups.setdefault(ref.rsplit("-E", 1)[0], []).append(pos)
            _CENTERS_CACHE.update(stamp=stamp, centers={
                b: [round(sum(p[0] for p in ps) / len(ps), 2), round(sum(p[1] for p in ps) / len(ps), 2),
                    round(max(p[2] for p in ps), 2)] for b, ps in groups.items()})
        return _CENTERS_CACHE["centers"]
    except (OSError, ValueError, TypeError, ZeroDivisionError):
        return {}


@router.get("/executor")
def executor_health(actor: User = Depends(administrator)):
    return _executor("GET", "/health")


@router.post("/missions/plan")
def plan_mission(body: dict, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    scope=body.get("scope"); refs=body.get("target_references",[])
    if not isinstance(refs,list) or not all(isinstance(r,str) for r in refs): raise HTTPException(422,"Références de cible invalides.")
    _validate_targets(scope,refs,db)
    mission_id=str(uuid4())
    key=uuid4().hex
    row=SimulatorMission(id=mission_id,idempotency_key=key,requested_by_id=actor.id,scope=scope,
        target_references=refs,status="planning",executor_status={"online":True},plan={})
    db.add(row);db.commit()
    try:
        accepted=_executor("POST","/plan",{"mission_id":mission_id,"idempotency_key":key,"scope":scope,"target_references":refs})
    except HTTPException as exc:
        row.status="plan_failed";row.error=str(exc.detail);db.commit()
        raise
    row.executor_status=accepted
    db.commit()
    return {"mission_id":mission_id,"idempotency_key":key,"status":accepted.get("state","planning")}


@router.get("/missions/{mission_id}/plan")
def mission_plan_status(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status == "plan_failed":
        return {"mission_id":row.id,"status":row.status,"error":row.error,"plan":_compact_plan(row.plan)}
    snapshot=_executor("GET",f"/plan/{row.id}")
    status=snapshot.get("state","planning")
    row.status=status;row.executor_status=snapshot
    if status=="planned":
        row.plan=snapshot.get("plan") or {}
        audit(db,actor,"Plan de mission Saada calculé","simulator_missions",0,
            f"mission={row.id}; scope={row.scope}; targets={len(row.target_references)}; points={row.plan.get('inspection_points',0)}")
    elif status=="plan_failed": row.error=snapshot.get("error", "Échec du calcul du plan.")
    db.commit()
    return {"mission_id":row.id,"status":status,"error":row.error,"plan":_compact_plan(row.plan)}


@router.post("/missions/{mission_id}/start",status_code=202)
def start_mission(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status not in {"planned","start_failed"}: return {"mission_id":row.id,"status":row.status,"idempotent":True}
    # ISS-59: the busy flag stored with the plan describes the executor at
    # PLANNING time (a mission planned while another was locked stayed
    # unstartable forever). Re-read it live; the executor also queues a start
    # instead of ever running two missions at once.
    live=_executor("GET",f"/plan/{row.id}")
    if (live.get("plan") or {}).get("executor_busy"):
        raise HTTPException(409,"Une autre mission utilise déjà le simulateur.")
    if isinstance(live.get("plan"),dict) and live["plan"]:
        row.plan=live["plan"]
    payload={"mission_id":row.id,"idempotency_key":row.idempotency_key,"scope":row.scope,"target_references":row.target_references}
    snapshot=_executor("POST","/start",payload)
    row.status=snapshot.get("state","running");row.executor_status=snapshot;row.started_at=now()
    audit(db,actor,"Mission Saada lancée","simulator_missions",0,f"mission={row.id}; scope={row.scope}; targets={len(row.target_references)}")
    db.commit()
    return {"mission_id":row.id,"status":row.status,"executor":_compact_executor(snapshot)}


@router.post("/missions/{mission_id}/stop")
def stop_mission(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    snapshot=_executor("POST","/stop",{"mission_id":row.id})
    row.status=snapshot.get("state","stop_requested");row.executor_status=snapshot
    audit(db,actor,"Retour au H demandé depuis AppDrone","simulator_missions",0,f"mission={row.id}")
    db.commit()
    logger.info("Saada stop accepted mission=%s state=%s persisted=%s created=%s",
                row.id,row.status,(snapshot.get("stop_request") or {}).get("persisted"),
                (snapshot.get("stop_request") or {}).get("created"))
    return {"mission_id":row.id,"status":row.status,"executor":_compact_executor(snapshot)}


@router.post("/missions/{mission_id}/acknowledge-recovery")
def acknowledge_recovery(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """Release the simulator queue only after terminal, disarmed flight evidence."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status!="recovery_required":
        raise HTTPException(409,"Cette mission n’attend pas une vérification de récupération.")
    snapshot=_executor("POST","/recovery/ack",{"mission_id":row.id})
    row.status=snapshot.get("state","failed");row.executor_status=snapshot
    row.error=snapshot.get("error") or "Récupération vérifiée après atterrissage terminal."
    audit(db,actor,"Récupération du simulateur vérifiée","simulator_missions",0,
          f"mission={row.id}; state={row.status}; run/checkpoint conservés")
    db.commit()
    logger.warning("Saada recovery acknowledged mission=%s state=%s",row.id,row.status)
    return {"mission_id":row.id,"status":row.status,"executor":_compact_executor(snapshot)}


@router.post("/missions/{mission_id}/sitl-loss-check")
def check_sitl_loss_recovery(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """Read-only checks for an administrator-confirmed Gazebo/PX4 SITL loss."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status not in {"recovery_required","interrupted_sitl"}:
        raise HTTPException(409,"Cette mission ne peut pas utiliser la récupération de session SITL.")
    return _executor("POST","/recovery/sitl-loss/check",{"mission_id":row.id})


@router.post("/missions/{mission_id}/confirm-sitl-loss")
def confirm_sitl_loss(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """Record a lost SITL session; this does not assert landing or disarm."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status not in {"recovery_required","interrupted_sitl"}:
        raise HTTPException(409,"Cette mission ne peut pas utiliser la récupération de session SITL.")
    snapshot=_executor("POST","/recovery/sitl-loss/confirm",{
        "mission_id":row.id,"admin_user_id":actor.id,
        "confirmation":"I_CONFIRM_SITL_SESSION_LOSS"})
    row.status=snapshot.get("state","interrupted_sitl")
    row.executor_status=snapshot
    row.error="Interrompu — session de simulation perdue; atterrissage non confirmé."
    audit(db,actor,"Perte de session Gazebo/PX4 SITL confirmée","simulator_missions",0,
          f"mission={row.id}; run interrompu; landing=unconfirmed; captures/checkpoint conservés")
    db.commit()
    logger.warning("Saada SITL loss confirmed mission=%s admin_id=%s landing=unconfirmed",
                   row.id,actor.id)
    return {"mission_id":row.id,"status":row.status,"executor":_compact_executor(snapshot)}


@router.post("/missions/{mission_id}/kept-session-check")
def check_kept_session(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """ISS-48: read-only state of a simulation session kept after an
    unconfirmed landing (PX4 presence, fresh armed/landed state, controllers)."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status!="recovery_required":
        raise HTTPException(409,"Seule une mission en vérification de récupération a une session conservée.")
    return _executor("POST","/recovery/kept-session/check",{"mission_id":row.id})


@router.post("/missions/{mission_id}/kept-session-stop")
def stop_kept_session(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """ISS-48: stop the kept simulation session, only if PX4 is gone or reports
    (fresh) disarmed and on the ground. Never confirms a landing; the mission
    stays in recovery. Every attempt, refused or not, is audited."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status!="recovery_required":
        raise HTTPException(409,"Seule une mission en vérification de récupération a une session conservée.")
    try:
        snapshot=_executor("POST","/recovery/kept-session/stop",{
            "mission_id":row.id,"admin_user_id":actor.id,"confirmation":"I_STOP_KEPT_SESSION"})
    except HTTPException as exc:
        audit(db,actor,"Arrêt de session conservée refusé","simulator_missions",0,
              f"mission={row.id}; code={exc.status_code}; landing=unconfirmed")
        db.commit()
        raise
    kept=snapshot.get("kept_session") or {}
    row.executor_status=snapshot
    audit(db,actor,"Session de simulation conservée arrêtée","simulator_missions",0,
          f"mission={row.id}; motif={kept.get('reason')}; landing=unconfirmed; preuves conservées")
    db.commit()
    logger.warning("Saada kept session stopped mission=%s admin_id=%s reason=%s landing=unconfirmed",
                   row.id,actor.id,kept.get("reason"))
    return {"mission_id":row.id,"status":row.status,"kept_session":kept,"executor":_compact_executor(snapshot)}


@router.post("/missions/{mission_id}/close-after-sitl-loss")
def close_after_sitl_loss(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """ISS-38: close an interrupted SITL mission without any new flight.

    The executor re-runs the fail-closed SITL checks. The mission ends failed,
    landing unconfirmed; captures, checkpoint and journals are kept."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status not in {"interrupted_sitl","recovery_required"}:
        raise HTTPException(409,"Seule une mission verrouillée en récupération peut être clôturée sans nouveau vol.")
    snapshot=_executor("POST","/recovery/sitl-loss/close",{
        "mission_id":row.id,"admin_user_id":actor.id,
        "confirmation":"I_CLOSE_WITHOUT_NEW_FLIGHT"})
    row.status="failed"
    row.executor_status=snapshot
    row.error="Clôturée sans nouveau vol ; atterrissage non confirmé (aucun décollage pour un démarrage interrompu)."
    audit(db,actor,"Mission clôturée sans nouveau vol après perte SITL","simulator_missions",0,
          f"mission={row.id}; landing=unconfirmed; captures/checkpoint conservés")
    db.commit()
    logger.warning("Saada mission closed after SITL loss mission=%s admin_id=%s landing=unconfirmed",row.id,actor.id)
    return {"mission_id":row.id,"status":row.status,"executor":_compact_executor(snapshot)}


@router.post("/missions/{mission_id}/resume-sitl-loss")
def resume_sitl_loss(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """Explicitly queue a fresh SITL run under the same mission/checkpoint."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status!="interrupted_sitl":
        raise HTTPException(409,"La perte de session SITL doit être confirmée avant la reprise.")
    snapshot=_executor("POST","/recovery/sitl-loss/resume",{
        "mission_id":row.id,"admin_user_id":actor.id,
        "confirmation":"I_RESUME_SITL_MISSION"})
    row.status=snapshot.get("state","queued")
    row.executor_status=snapshot
    row.error=""
    audit(db,actor,"Reprise explicite de la mission après perte SITL","simulator_missions",0,
          f"mission={row.id}; checkpoint={row.executor_status.get('resume',{}).get('checkpoint_summary','conservé')}")
    db.commit()
    logger.warning("Saada SITL mission resume authorized mission=%s admin_id=%s",row.id,actor.id)
    return {"mission_id":row.id,"status":row.status,"executor":_compact_executor(snapshot)}


@router.post("/missions/{mission_id}/retry-safe-startup")
def retry_safe_startup(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """Retry a zero-progress failed start only after the executor verifies safe cleanup."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    # ISS-65: an operator pause (« finished » after a stop) of an incomplete
    # campaign is also resumable; the executor alone decides, with the same
    # checks (verified H landing, intact checkpoint proofs, clean host).
    if row.status not in {"failed","recovery_required","finished"}:
        raise HTTPException(409,"La mission n’est pas dans un état de reprise après échec au sol.")
    snapshot=_executor("POST","/recovery/startup-retry",{
        "mission_id":row.id,"admin_user_id":actor.id,
        "confirmation":"I_RETRY_SAFE_STARTUP_FAILURE"})
    row.status=snapshot.get("state","queued")
    row.executor_status=snapshot
    row.error=""
    audit(db,actor,"Nouvelle tentative après échec de démarrage sûr","simulator_missions",0,
          f"mission={row.id}; failed_run={snapshot.get('retry',{}).get('failed_run_id')}; checkpoint conservé")
    db.commit()
    logger.warning("Saada safe startup retry mission=%s admin_id=%s",row.id,actor.id)
    return {"mission_id":row.id,"status":row.status,"executor":_compact_executor(snapshot)}


@router.post("/missions/{mission_id}/resume-after-safe-landing")
def resume_after_safe_landing(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """Continue an incomplete campaign only after a verified H landing."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status not in {"failed","finished"}:
        raise HTTPException(409,"La mission ne peut pas reprendre depuis cet état.")
    snapshot=_executor("POST","/recovery/safe-sortie-resume",{
        "mission_id":row.id,"admin_user_id":actor.id,
        "confirmation":"I_RESUME_AFTER_CONFIRMED_H_LANDING"})
    row.status=snapshot.get("state","queued")
    row.executor_status=snapshot
    row.error=""
    audit(db,actor,"Reprise après retour confirmé au H","simulator_missions",0,
          f"mission={row.id}; sortie précédente={snapshot.get('retry',{}).get('failed_run_id')}; checkpoint conservé")
    db.commit()
    logger.warning("Saada sortie resume after safe H mission=%s admin_id=%s",row.id,actor.id)
    return {"mission_id":row.id,"status":row.status,"executor":_compact_executor(snapshot)}


@router.post("/missions/{mission_id}/outside-h-restart-check")
def check_outside_h_restart(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """Read-only checks for a fresh SITL session after a known failed landing."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status!="recovery_required": raise HTTPException(409,"La mission n’attend pas une vérification de récupération.")
    return _executor("POST","/recovery/outside-h/check",{"mission_id":row.id})


@router.post("/missions/{mission_id}/resume-after-outside-h")
def resume_after_outside_h(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    """Explicitly start a fresh H-initialized SITL run; keep the outside-H run failed in its evidence."""
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    if row.status!="recovery_required": raise HTTPException(409,"La mission n’attend pas une reprise après atterrissage hors H.")
    snapshot=_executor("POST","/recovery/outside-h/restart",{
        "mission_id":row.id,"admin_user_id":actor.id,
        "confirmation":"I_CONFIRM_FRESH_SITL_AFTER_OUTSIDE_H"})
    row.status=snapshot.get("state","queued");row.executor_status=snapshot;row.error=""
    audit(db,actor,"Nouvelle session SITL autorisée après atterrissage hors H","simulator_missions",0,
          f"mission={row.id}; failed_run={snapshot.get('resume',{}).get('previous_run_id')}; landing=outside_H; checkpoint conservé")
    db.commit()
    logger.warning("Saada fresh SITL restart after outside-H mission=%s admin_id=%s",row.id,actor.id)
    return {"mission_id":row.id,"status":row.status,"executor":_compact_executor(snapshot)}


@router.get("/missions/{mission_id}")
def mission_status(mission_id:str,actor:User=Depends(administrator),db:Session=Depends(get_db)):
    row=db.get(SimulatorMission,mission_id)
    if not row: raise HTTPException(404,"Mission introuvable.")
    try:
        snapshot=_executor("POST","/status",{"mission_id":row.id})
        imported=[]
        for run in snapshot.get("runs",[]):
            summary=run.get("mission_summary")
            if not summary or not _run_export_terminal(run): continue
            # The executor only returns runs whose app_mission.json contains this UUID.
            try:
                result=import_run(run["run_id"],actor,db)
                persisted=db.scalars(select(Anomaly).where(
                    Anomaly.source=="simulator_yolo",
                    Anomaly.external_reference.like(f"{run['run_id']}:%"))).all()
                result["detections"]=[{"anomaly_id":item.id,
                    "detection_id":(item.source_metadata or {}).get("detection_id"),
                    "class_name":(item.source_metadata or {}).get("class_name"),
                    "confidence":(item.source_metadata or {}).get("confidence"),
                    "building_ref":(item.source_metadata or {}).get("building_ref"),
                    "facade_ref":(item.source_metadata or {}).get("facade_ref"),
                    "floor_ref":(item.source_metadata or {}).get("floor_ref"),
                    "coverage_key":(item.source_metadata or {}).get("coverage_key"),
                    "apartment_reference":(item.source_metadata or {}).get("apartment_reference"),
                    "attribution":(item.source_metadata or {}).get("attribution","ambiguous"),
                    "attribution_reason":(item.source_metadata or {}).get("attribution_reason"),
                    "status":item.status} for item in persisted]
                try:
                    result["reference_analysis"]=queue_reference_analysis(db,run["run_id"],actor)
                except Exception as exc:  # the run import itself must not fail because of the lookup queue
                    logger.exception("reference analysis queue failed run=%s",run.get("run_id"))
                    result["reference_analysis"]={"queued":0,"reason":f"error:{type(exc).__name__}"}
                imported.append(result)
            except HTTPException as exc:
                imported.append({"run_id":run.get("run_id"),"import_error":exc.detail})
        snapshot["imports"]=imported
        row.executor_status=snapshot;row.status=_terminal_run_state(snapshot)
        if row.status=="planned" and isinstance(snapshot.get("plan"),dict):
            row.plan=snapshot["plan"]
        failed_runs=_failed_runs(snapshot)
        if row.status not in ACTIVE_ERROR_STATES:
            # A finished, planned or running mission has no active error. Earlier failed sorties stay visible in
            # the incident history returned below (never erased, never presented as the current state).
            row.error=""
        elif failed_runs and (failed_runs[-1].get("run_id")==((snapshot.get("runs") or [{}])[-1] or {}).get("run_id")
                              or not snapshot.get("error")):
            failed_run=failed_runs[-1]
            row.error=(f"{failed_run.get('failure_stage','Démarrage')} : "
                       f"{failed_run['first_error']} (run {failed_run.get('run_id','inconnu')})")
        elif snapshot.get("error"):
            # A-04: cause recorded by the executor (refused next sortie, safety stop…).
            row.error=str(snapshot["error"])[:1000]
        if row.status in {"finished","recovery_required"} and row.finished_at is None: row.finished_at=now()
        db.commit()
    except HTTPException:
        snapshot=row.executor_status or {"state":row.status,"stale":True}
        snapshot["stale"]=True
    return {"mission_id":row.id,"scope":row.scope,"target_references":row.target_references,
        "plan":_compact_plan(row.plan),"status":row.status,"executor":_compact_executor(snapshot),"error":row.error,
        "incidents":_incidents(snapshot),"updated_at":row.updated_at.isoformat() if row.updated_at else None}


ACTIVE_ERROR_STATES={"failed","recovery_required","plan_failed"}
FAILED_RUN_STATES={"startup_failed","navigation_failed","runtime_failed"}


def _failed_runs(snapshot:dict)->list[dict]:
    return [run for run in (snapshot or {}).get("runs",[])
            if (run.get("run_status") or {}).get("mission") in FAILED_RUN_STATES and run.get("first_error")]


def _incidents(snapshot:dict)->list[dict]:
    """Every failed sortie of the mission, kept as history whatever the final state."""
    out=[]
    for run in _failed_runs(snapshot):
        status=run.get("run_status") or {}
        landing=status.get("landing_result") or {}
        out.append({"run_id":run.get("run_id"),"stage":run.get("failure_stage"),"error":run.get("first_error"),
                    "mission":status.get("mission"),"landing":landing.get("status"),
                    "horizontal_error_m":landing.get("horizontal_error_m")})
    return out


@router.get("/missions")
def mission_history(actor:User=Depends(administrator),db:Session=Depends(get_db)):
    rows=db.scalars(select(SimulatorMission).order_by(SimulatorMission.created_at.desc()).limit(30)).all()
    return [{"mission_id":r.id,"scope":r.scope,"target_references":r.target_references,
        "status":r.status,"error":r.error if r.status in ACTIVE_ERROR_STATES else "",
        "incidents":len(_incidents(r.executor_status or {})),"created_at":r.created_at.isoformat(),"executor":_compact_executor(r.executor_status,history=True),
        "plan_summary":{"inspection_points":r.plan.get("inspection_points",0),"transit_segments":r.plan.get("transit_segments",0)}} for r in rows]


@router.get("/missions/{mission_id}/runs/{run_id}/frames/{name}")
def mission_frame(mission_id:str,run_id:str,name:str,actor:User=Depends(administrator)):
    if not re.fullmatch(r"[0-9a-f-]{36}",mission_id) or not re.fullmatch(r"full_inspection_[0-9]{8}_[0-9]{6}_[0-9]+",run_id) or not re.fullmatch(r"[A-Za-z0-9_.-]+\.jpg",name):
        raise HTTPException(422,"Référence de capture invalide.")
    run=(settings.simulator_runs_path/run_id).resolve()
    try: run.relative_to(settings.simulator_runs_path.resolve())
    except ValueError: raise HTTPException(422,"Run hors racine autorisée.")
    try: manifest=json.loads((run/"app_mission.json").read_text())
    except (OSError,json.JSONDecodeError): raise HTTPException(404,"Run de mission introuvable.")
    if manifest.get("mission_id")!=mission_id: raise HTTPException(404,"Cette capture n’appartient pas à la mission.")
    image=run/"inspection_frames"/name
    if not image.is_file(): raise HTTPException(404,"Capture introuvable.")
    return FileResponse(image,media_type="image/jpeg",filename=name,headers={"Cache-Control":"private, no-store"})


def _run_video_state(run) -> dict:
    """Video state of a run read from its own status file, never guessed."""
    try: status=json.loads((run/"analysis/video_status.json").read_text())
    except (OSError,json.JSONDecodeError):
        return {"state":"not_recorded","reason":"aucun enregistrement vidéo pour ce run (fonction absente ou désactivée)"}
    if status.get("state")=="available" and not (run/"analysis"/str(status.get("path","flight_video.mp4"))).is_file():
        return {"state":"failed","reason":"fichier vidéo annoncé mais absent"}
    return status


@router.get("/missions/{mission_id}/runs/{run_id}/video")
def mission_video(mission_id:str,run_id:str,download:bool=False,actor:User=Depends(administrator)):
    """Flight video of one run of this mission (administrators only: it shows
    the whole route, other buildings and other units)."""
    if not re.fullmatch(r"[0-9a-f-]{36}",mission_id) or not re.fullmatch(r"full_inspection_[0-9]{8}_[0-9]{6}_[0-9]+",run_id):
        raise HTTPException(422,"Référence de vidéo invalide.")
    run=(settings.simulator_runs_path/run_id).resolve()
    try: run.relative_to(settings.simulator_runs_path.resolve())
    except ValueError: raise HTTPException(422,"Run hors racine autorisée.")
    try: manifest=json.loads((run/"app_mission.json").read_text())
    except (OSError,json.JSONDecodeError): raise HTTPException(404,"Run de mission introuvable.")
    if manifest.get("mission_id")!=mission_id: raise HTTPException(404,"Ce run n’appartient pas à la mission.")
    state=_run_video_state(run)
    if state.get("state")!="available":
        raise HTTPException(409,f"Vidéo indisponible : {state.get('state')} — {state.get('reason') or 'en cours'}")
    video=(run/"analysis"/str(state.get("path","flight_video.mp4"))).resolve()
    try: video.relative_to(run/"analysis")
    except ValueError: raise HTTPException(422,"Chemin vidéo invalide.")
    return FileResponse(video,media_type="video/mp4",filename=f"{run_id}.mp4",
        content_disposition_type="attachment" if download else "inline",headers={"Cache-Control":"private, no-store"})


@router.get("/missions/{mission_id}/runs/{run_id}/detections/{detection_id}/image")
def mission_detection_image(mission_id:str,run_id:str,detection_id:str,actor:User=Depends(administrator)):
    if (not re.fullmatch(r"[0-9a-f-]{36}",mission_id) or
        not re.fullmatch(r"full_inspection_[0-9]{8}_[0-9]{6}_[0-9]+",run_id) or
        not re.fullmatch(r"ANOM_[A-Za-z0-9_-]+",detection_id)):
        raise HTTPException(422,"Référence de détection invalide.")
    run=(settings.simulator_runs_path/run_id).resolve()
    try: run.relative_to(settings.simulator_runs_path.resolve())
    except ValueError: raise HTTPException(422,"Run hors racine autorisée.")
    try:
        if json.loads((run/"app_mission.json").read_text()).get("mission_id")!=mission_id:
            raise HTTPException(404,"Cette détection n’appartient pas à la mission.")
        report=json.loads((run/"anomalies/inspection_report.json").read_text())
    except (OSError,json.JSONDecodeError):
        raise HTTPException(404,"Résultat de détection introuvable.")
    if not any(item.get("id")==detection_id for item in report.get("anomalies",[])):
        raise HTTPException(404,"Détection introuvable.")
    folder=(run/"anomalies"/detection_id).resolve()
    image=folder/"initial.jpg"
    try: image.resolve().relative_to(folder)
    except ValueError: raise HTTPException(422,"Chemin d’image de détection invalide.")
    if not image.is_file(): raise HTTPException(404,"Image de détection indisponible.")
    return FileResponse(image,media_type="image/jpeg",filename=image.name,headers={"Cache-Control":"private, no-store"})


@router.post("/import")
def import_saada(actor: User = Depends(administrator), db: Session = Depends(get_db)):
    data = _metadata()
    inventory = data["residia"]
    residence_ref = inventory["residence_ref"]
    residence = db.scalar(select(Residence).where(Residence.name == "Résidence Saada"))
    if residence is None:
        residence = Residence(name="Résidence Saada", address="Résidence Saada — inventaire du simulateur", description="Import idempotent depuis les métadonnées vérifiées de residence_saada.glb.")
        db.add(residence); db.flush()
    building_map = {}
    for item in inventory["buildings"]:
        ref = item["reference"]
        building = db.scalar(select(Building).where(Building.reference == ref))
        if building is None:
            building = Building(residence_id=residence.id, reference=ref, name=item["source_building_id"], description=f"Identifiant source simulateur {item['source_building_id']}.")
            db.add(building); db.flush()
        elif building.residence_id != residence.id:
            raise HTTPException(409, f"La référence {ref} est déjà associée à une autre résidence.")
        building_map[ref] = building
    zone_count = 0
    for floor in inventory["floors"]:
        building = building_map[floor["building_reference"]]
        zone = db.scalar(select(Zone).where(Zone.reference == floor["reference"]))
        if zone is None:
            db.add(Zone(reference=floor["reference"], building_id=building.id, name=f"Étage {floor['floor']}", kind="other", floor=int(floor["floor"]), description="Niveau issu des métadonnées simulateur.")); zone_count += 1
    for facade in inventory["facades"]:
        building = building_map[facade["building_reference"]]
        zone = db.scalar(select(Zone).where(Zone.reference == facade["reference"]))
        if zone is None:
            db.add(Zone(reference=facade["reference"], building_id=building.id, name=facade["name"], kind="facade", description=f"Surface extérieure source {facade['geometry_node']} — rattachement des défauts à confirmer.")); zone_count += 1
    apartment_count = 0
    for item in inventory["apartments"]:
        building = building_map[item["building_reference"]]
        apt = db.scalar(select(Apartment).where(Apartment.reference == item["reference"]))
        if apt is None:
            apt = Apartment(building_id=building.id, reference=item["reference"], floor=int(item["floor"]), surface=item.get("area_m2"), rooms=item.get("room_count"), description="Dimensions non cartographiées" if item.get("area_m2") is None else "Import simulateur.")
            db.add(apt); apartment_count += 1
        elif apt.building_id != building.id:
            raise HTTPException(409, f"L’appartement {item['reference']} est déjà dans un autre bâtiment.")
        # Preserve manually entered facts where the simulator has no value.
        if apt.surface is None and item.get("area_m2") is not None: apt.surface = item["area_m2"]
        if apt.rooms is None and item.get("room_count") is not None: apt.rooms = item["room_count"]
    db.flush()
    audit(db, actor, "Inventaire Saada importé (idempotent)", "residences", residence.id, f"source={residence_ref}; appartements_ajoutés={apartment_count}; zones_ajoutées={zone_count}")
    db.commit()
    return {"residence_id": residence.id, "reference": residence_ref, "buildings": len(building_map), "floors": len(inventory["floors"]), "facades": len(inventory["facades"]), "apartments": len(inventory["apartments"]), "apartments_added": apartment_count, "zones_added": zone_count}


@router.get("/tree")
def saada_tree(user: User = Depends(current_user), db: Session = Depends(get_db)):
    residence = db.scalar(select(Residence).where(Residence.name == "Résidence Saada"))
    if not residence:
        return {"imported": False, "residence": None, "buildings": []}
    buildings = db.scalars(select(Building).where(Building.residence_id == residence.id).order_by(Building.reference)).all()
    allowed = set(db.scalars(owned_ids(user)).all()) if user.role == "client" else None
    result=[]
    centers=_building_centers()
    for building in buildings:
        apartments=db.scalars(select(Apartment).where(Apartment.building_id == building.id).order_by(Apartment.floor,Apartment.reference)).all()
        zones=db.scalars(select(Zone).where(Zone.building_id==building.id).order_by(Zone.reference)).all()
        visible=[a for a in apartments if allowed is None or a.id in allowed]
        if user.role == "client" and not visible: continue
        floors=[z for z in zones if z.floor is not None]
        facades=[z for z in zones if z.kind=="facade"]
        result.append({"id":building.id,"reference":building.reference,"name":building.name,
            "code":building.code,"label":building_label(building),"center_odom":centers.get(building.reference),
            "floors":[{"id":z.id,"reference":z.reference,"name":z.name,"floor":z.floor,
                "apartment_count":sum(a.floor==z.floor for a in visible)} for z in floors],
            "facades":[{"id":z.id,"reference":z.reference,"name":z.name} for z in facades],
            "apartments":[{"id":a.id,"reference":a.reference,"code":a.code or a.reference,"floor":a.floor,"surface":a.surface,"rooms":a.rooms,"client_ids":list(set(db.scalars(select(ClientApartment.client_id).where(ClientApartment.apartment_id==a.id)).all()) | set(db.scalars(select(Purchase.client_id).where(Purchase.apartment_id==a.id,Purchase.ended_at.is_(None))).all())) if user.role=="admin" else []} for a in visible]})
    return {"imported": True, "residence": {"id":residence.id,"name":residence.name,"reference":"SAADA-PREVIEW-42"},
        "buildings":result,"floor_count":sum(len(item["floors"]) for item in result),
        "facade_count":sum(len(item["facades"]) for item in result),
        "apartment_count":sum(len(item["apartments"]) for item in result)}


@router.post("/clients/{client_id}/apartments/{apartment_id}", status_code=201)
def associate_client(client_id:int, apartment_id:int, actor:User=Depends(administrator), db:Session=Depends(get_db)):
    client=db.get(User,client_id); apt=db.get(Apartment,apartment_id)
    if not client or client.role!="client": raise HTTPException(404,"Client introuvable.")
    if not apt: raise HTTPException(404,"Appartement introuvable.")
    item=db.get(ClientApartment,(client_id,apartment_id))
    if item is None:
        db.add(ClientApartment(client_id=client_id,apartment_id=apartment_id,created_by_id=actor.id,created_at=now()))
        audit(db,actor,"Association client-appartement ajoutée","apartments",apartment_id,f"client_id={client_id}")
        db.commit()
    return {"client_id":client_id,"apartment_id":apartment_id,"associated":True}


@router.delete("/clients/{client_id}/apartments/{apartment_id}", status_code=204)
def remove_client(client_id:int, apartment_id:int, actor:User=Depends(administrator), db:Session=Depends(get_db)):
    item=db.get(ClientApartment,(client_id,apartment_id))
    if item:
        db.delete(item); audit(db,actor,"Association client-appartement retirée","apartments",apartment_id,f"client_id={client_id}"); db.commit()
    return None


def _photo_attribution(meta:dict, view:dict|None, surfaces:dict, camera:dict):
    """Unit shown by a capture, recomputed from its recorded exposure pose.

    Only views planned on a selected unit's own cell (target_apartment_ref)
    can be attributed. The planned footprint alone is never proof: without a
    valid exposure pose the capture stays « à confirmer ».
    """
    if not view or not view.get("target_apartment_ref") or not surfaces.get("zones"):
        return None
    facades={f["reference"]:f for rows in (surfaces.get("facades") or {}).values() for f in rows}
    facade=facades.get(view.get("facade_id"))
    pose=meta.get("camera_pose") or {}
    position,orientation=pose.get("position"),pose.get("orientation_xyzw")
    valid=(facade is not None and isinstance(position,list) and isinstance(orientation,list) and len(position)==3 and len(orientation)==4
           and all(isinstance(v,(int,float)) and math.isfinite(v) for v in position+orientation))
    if not valid:
        return {"apartment_ref":None,"apartment_association":"to_confirm","apartment_candidates":view.get("apartment_candidates",[]),
                "attribution_source":"planned_pose_only","apartment_shares":view.get("planned_shares"),"footprint":view.get("planned_footprint"),
                "target_apartment_ref":view["target_apartment_ref"],"surface_id":view.get("apartment_surface_id"),
            "coverage_key":view.get("coverage_key")}
    footprint=saada_surfaces.footprint_optical(position,orientation,facade,camera)
    result=saada_surfaces.classify(footprint,surfaces["zones"],facade["reference"],view["target_apartment_ref"])
    association=result["association"] if result["association"] in ("exclusive","primary","common") else "to_confirm"
    units=[k for k in result["shares"] if k not in ("separation","common","outside")]
    return {"apartment_ref":result["apartment_ref"] if association in ("exclusive","primary") else None,
            "apartment_association":association,"apartment_candidates":sorted(units,key=lambda k:k!=view["target_apartment_ref"]),
            "attribution_source":"exposure_pose","apartment_shares":result["shares"],"footprint":footprint,
            "target_apartment_ref":view["target_apartment_ref"],"surface_id":view.get("apartment_surface_id"),
            "coverage_key":view.get("coverage_key")}


def _run_camera(root, surfaces:dict):
    camera=dict(surfaces.get("camera") or {})
    try:
        profile=json.loads((root/"camera_profile.json").read_text())
        camera.update({k:profile[k] for k in ("horizontal_fov","width","height") if k in profile})
    except (OSError,json.JSONDecodeError):
        pass
    return camera if all(k in camera for k in ("horizontal_fov","width","height")) else None


@router.post("/runs/{run_id}/import")
def import_run(run_id:str, actor:User=Depends(administrator), db:Session=Depends(get_db)):
    if not re.fullmatch(r"full_inspection_[0-9]{8}_[0-9]{6}_[0-9]+",run_id):
        raise HTTPException(422,"Identifiant de run invalide.")
    root=(settings.simulator_runs_path/run_id).resolve()
    try: root.relative_to(settings.simulator_runs_path.resolve())
    except ValueError: raise HTTPException(422,"Chemin de run hors racine autorisée.")
    if not root.is_dir(): raise HTTPException(404,"Run simulateur introuvable ou volume non monté.")
    if db.get_bind().dialect.name=="postgresql":
        # Phase 8: concurrent status polls (several tabs) imported the same
        # finished run at once; all but one hit the unique index and the whole
        # status request answered 409. Serialise imports of ONE run until the
        # end of this transaction; the next one then sees it already imported.
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                   {"key":f"saada-run-import:{run_id}"})
    try: mission_id=json.loads((root/"app_mission.json").read_text()).get("mission_id")
    except (OSError,json.JSONDecodeError): mission_id=None
    try:
        plan=json.loads((root/"coverage_plan.json").read_text())
        summary=json.loads((root/"mission_summary.json").read_text())
        report=json.loads((root/"anomalies/inspection_report.json").read_text())
    except (OSError,json.JSONDecodeError) as exc:
        raise HTTPException(409,f"Run incomplet: {type(exc).__name__}.")
    building_refs={w.get("building_id") for w in plan.get("waypoints",[]) if w.get("building_id")}
    buildings=db.scalars(select(Building).where(Building.reference.in_(building_refs)).order_by(Building.reference)).all() if building_refs else []
    if not buildings: raise HTTPException(409,"Aucun bâtiment du plan n’est importé dans Saada.")
    if len(buildings)!=len(building_refs):
        raise HTTPException(409,"Le plan contient des références de bâtiment non importées; aucune capture n’a été enregistrée.")
    building_by_ref={b.reference:b for b in buildings}
    if len(buildings)==1:
        external_refs=[f"simulator:{run_id}"]
    else:
        external_refs=[f"simulator:{run_id}:{b.reference}" for b in buildings]
    existing=db.scalars(select(Inspection).where(Inspection.external_reference.in_(external_refs))).all()
    already_imported=len(existing)==len(buildings) and bool(existing)
    landed=summary.get("landing_result") or {}
    safe_landing=landed.get("status")=="landed_on_H" and float(landed.get("horizontal_error_m",999))<.5
    frame_dir=root/"inspection_frames"
    grouped={ref:[] for ref in building_by_ref}
    unresolved_frames=0
    # Target references of the initial capture of each waypoint in this run;
    # a revisit of that same waypoint inherits its facade/floor when the
    # archived plan lacks them. Apartment attribution stays pending.
    waypoint_refs={}
    surfaces=plan.get("apartment_surfaces") or {}
    camera=_run_camera(root,surfaces) if surfaces.get("zones") else None
    views_by_key={w.get("coverage_key"):w for w in plan.get("waypoints",[]) if w.get("coverage_key")}
    for sidecar in sorted(frame_dir.glob("*.json")):
        try:
            meta=json.loads(sidecar.read_text())
            context=meta.get("inspection_context") or {}
            refs=context.get("mission_target_references") or {}
            if not isinstance(refs,dict): refs={}
        except (OSError,json.JSONDecodeError): continue
        if not meta.get("accepted"): continue
        # Revisit captures may not carry target references. Their 1-based
        # waypoint number still points to the exact, archived sortie plan;
        # use that for building/facade context while keeping apartment
        # attribution explicitly pending unless the plan proves it unique.
        if not refs.get("building_ref"):
            waypoint_number=meta.get("waypoint")
            try:
                waypoint_index=int(waypoint_number)-1 if not isinstance(waypoint_number,bool) else -1
            except (TypeError,ValueError):
                waypoint_index=-1
            if 0<=waypoint_index<len(plan.get("waypoints",[])):
                waypoint=plan["waypoints"][waypoint_index]
                if waypoint.get("building_id") in grouped:
                    initial=waypoint_refs.get(waypoint_number) or {}
                    same_building=initial.get("building_ref")==waypoint.get("building_id")
                    refs={"building_ref":waypoint.get("building_id"),
                        "facade_ref":waypoint.get("facade_id") or (initial.get("facade_ref") if same_building else None),
                        "floor_ref":waypoint.get("floor_ref") or (initial.get("floor_ref") if same_building else None),
                        "apartment_candidates":waypoint.get("apartment_candidates") or (initial.get("apartment_candidates",[]) if same_building else []),
                        "apartment_association":"to_confirm"}
        view=views_by_key.get((meta.get("inspection_context") or {}).get("coverage_key"))
        attribution=_photo_attribution(meta,view,surfaces,camera) if camera else None
        if attribution:
            refs={**refs,**attribution}
        ref=refs.get("building_ref")
        if ref and meta.get("waypoint") is not None and str(meta.get("request_id","")).startswith("initial"):
            waypoint_refs.setdefault(meta.get("waypoint"),refs)
        if ref in grouped: grouped[ref].append((sidecar,meta,refs))
        else: unresolved_frames+=1
    inspections={}
    for index,(ref,building) in enumerate(building_by_ref.items()):
        if len(buildings)==1 and existing:
            inspections[ref]=existing[0];continue
        if len(buildings)>1 and any(i.source_metadata.get("building_ref")==ref for i in existing):
            inspections[ref]=next(i for i in existing if i.source_metadata.get("building_ref")==ref);continue
        external=f"simulator:{run_id}" if len(buildings)==1 else f"simulator:{run_id}:{ref}"
        apt_refs={refs.get("apartment_ref") for _,_,refs in grouped[ref] if refs.get("apartment_ref")}
        apt_rows=list(db.scalars(select(Apartment).where(Apartment.reference.in_(apt_refs)))) if apt_refs else []
        inspection=Inspection(reference=f"SIM-{run_id[-13:]}-{index+1:02d}",title=f"Inspection par drone — {building_label(building)}",building_id=building.id,target_type="building",responsible_id=actor.id,scheduled_date=date.today(),completed_date=date.today() if safe_landing else None,status="completed" if safe_landing else "cancelled",observations=_flight_observations(summary,safe_landing),conclusion="Constats établis à partir des photos du vol. Chaque détection automatique est soumise à la revue d’un administrateur avant d’être retenue.",review_status="draft",source="simulator",external_reference=external,apartments=apt_rows,source_metadata={"run_id":run_id,"mission_id":mission_id,"building_ref":ref,"mission_status":summary.get("status"),"landing_result":landed,"stop_reason":summary.get("stop_reason"),"raw_detections":report.get("raw_detections",0),"candidate_anomalies":report.get("candidate_anomalies",0),"confirmed_anomalies":report.get("unique_confirmed_anomalies",0),"capture_count":len(grouped[ref]),"coverage_plan_sha256":plan.get("plan_sha256")})
        db.add(inspection);db.flush();inspections[ref]=inspection
    uploads=settings.storage_path; uploads.mkdir(parents=True,exist_ok=True)
    existing_photo_keys=set()
    if inspections:
        for attachment in db.scalars(select(Attachment).where(Attachment.inspection_id.in_([i.id for i in inspections.values()]))):
            source=attachment.source_metadata or {}
            if source.get("run_id")==run_id and source.get("request_id"):
                existing_photo_keys.add((source["run_id"],source["request_id"]))
    photo_count=0
    for ref,items in grouped.items():
      for sidecar,meta,refs in items:
        image=sidecar.with_suffix(".jpg")
        if not image.is_file() or image.stat().st_size>20*1024*1024: continue
        if (run_id,meta.get("request_id")) in existing_photo_keys: continue
        key=uuid4().hex+".jpg"; shutil.copyfile(image,uploads/key)
        db.add(Attachment(inspection_id=inspections[ref].id,uploader_id=actor.id,visibility="internal",filename=image.name,storage_key=key,content_type="image/jpeg",size=image.stat().st_size,phase="general",include_in_report=False,source_metadata={"run_id":run_id,"request_id":meta.get("request_id"),"waypoint":meta.get("waypoint"),"building_ref":refs.get("building_ref"),"facade_ref":refs.get("facade_ref"),"floor_ref":refs.get("floor_ref"),"apartment_ref":refs.get("apartment_ref"),"apartment_candidates":refs.get("apartment_candidates",[]),"apartment_association":refs.get("apartment_association","to_confirm"),"apartment_shares":refs.get("apartment_shares"),"target_apartment_ref":refs.get("target_apartment_ref"),"surface_id":refs.get("surface_id"),"coverage_key":refs.get("coverage_key"),"footprint":refs.get("footprint"),"attribution_source":refs.get("attribution_source"),"camera_pose":meta.get("camera_pose"),"image_sha256":meta.get("image_sha256")})); photo_count+=1
    candidate_count=0; imported_detections=[]
    plan_waypoints=plan.get("waypoints",[])
    zone_units={z["apartment_ref"] for z in surfaces.get("zones",[]) if z.get("apartment_ref")}
    apartment_by_ref={a.reference:a for a in db.scalars(select(Apartment).where(
        Apartment.reference.in_({ref for w in plan_waypoints for ref in w.get("apartment_candidates",[])}|zone_units))).all()} if plan_waypoints else {}
    for item in report.get("anomalies",[]):
        external=f"{run_id}:{item.get('id','unknown')}"
        if db.scalar(select(Anomaly).where(Anomaly.external_reference==external)): continue
        located=_detection_location(item,plan_waypoints)
        view=(located or {}).get("waypoint",{})
        building_ref=view.get("building_id") if located else None
        inspection=inspections.get(building_ref) or next(iter(inspections.values()))
        apartment_refs=view.get("apartment_candidates",[]) if located else []
        zone=None
        if surfaces.get("zones"):
            # Unit plans carry verified surfaces: only the defect's own position
            # on a unit cell attributes it, never the view it was seen from.
            position=item.get("world_position")
            if isinstance(position,list) and len(position)==3 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in position):
                zone=saada_surfaces.locate_point(position,surfaces["zones"])
            # A presumed sector is not a proven apartment limit (no partitions
            # or window ownership in the source): never link a defect, hence
            # a client, from it. The sector is kept as a candidate only.
            assigned_apartment=None
            if zone and zone["kind"]=="apartment": apartment_refs=[zone["apartment_ref"]]
            elif zone and zone["kind"]=="separation": apartment_refs=[r for r in zone.get("between",[]) if r in apartment_by_ref]
        else:
            assigned_apartment=(apartment_refs[0] if len(apartment_refs)==1 and located["distance_m"]<=2.5 else None)
        assigned_rows=[apartment_by_ref[assigned_apartment]] if assigned_apartment in apartment_by_ref else []
        if surfaces.get("zones") and zone and zone["kind"]=="apartment":
            attribution="presumed_sector"
            location=f"{zone['building_ref']} · {zone['facade_ref']} · étage {zone['floor_ref']} · secteur présumé de {zone['apartment_ref']}"
            reason=("position du défaut dans le secteur présumé de ce logement ; la source ne fournit ni cloisons ni lien "
                    "fenêtres-logement, l’attribution au logement et à son client reste à confirmer")
        elif surfaces.get("zones") and zone and zone["kind"]=="common":
            attribution="common"
            location=f"{zone['building_ref']} · {zone['facade_ref']} · partie commune"
            reason=f"position du défaut sur une partie commune : {zone.get('label')}"
        elif surfaces.get("zones") and zone:
            attribution="ambiguous"
            location=f"{zone['building_ref']} · {zone['facade_ref']} · {zone.get('floor_ref') or 'étage inconnu'} · appartement à confirmer"
            reason=f"position du défaut sur une limite : {zone.get('label')}"
        elif surfaces.get("zones"):
            attribution="ambiguous"
            location=(f"{building_ref} · {view.get('facade_id','façade inconnue')} · {view.get('floor_ref','étage inconnu')} · appartement à confirmer" if located
                      else "Surface Saada non localisée · attribution à confirmer")
            reason="position du défaut hors de toute surface de façade connue (pas sur le mur) : attribution impossible"
        elif assigned_apartment:
            attribution="apartment"
            location=f"{building_ref} · {view.get('facade_id','façade inconnue')} · étage {view.get('floor_ref','inconnu')} · {assigned_apartment}"
            reason="point défaut proche d’une surface planifiée rattachée à un seul appartement"
        elif located:
            attribution="ambiguous"
            location=f"{building_ref} · {view.get('facade_id','façade inconnue')} · {view.get('floor_ref','étage inconnu')} · appartement à confirmer"
            reason="plusieurs logements ou distance insuffisante pour une attribution fiable"
        else:
            attribution="ambiguous"
            location="Surface Saada non localisée · attribution à confirmer"
            reason="position du défaut absente, trop éloignée ou équidistante de plusieurs surfaces"
        revisit_label,revisit_reason=_revisit_summary(item)
        candidate=Anomaly(inspection_id=inspection.id,title=f"Détection YOLO : {item.get('class_name','classe inconnue')}",category="other",description=f"Revisite : {revisit_label}{(' — '+revisit_reason) if revisit_reason else ''}. Détection automatique importée du vol {run_id} (score {item.get('confidence') if item.get('confidence') is not None else 'non fourni'}). Candidate tant qu’un administrateur ne l’a pas examinée : l’état et les logements concernés résultent de cette revue humaine.",severity="medium",location=location,status="to_review",source="simulator_yolo",external_reference=external,apartments=assigned_rows,source_metadata={"mission_id":mission_id,"run_id":run_id,"detection_id":item.get("id"),"waypoint":view.get("waypoint_id"),"coverage_key":view.get("coverage_key"),"building_ref":building_ref,"facade_ref":view.get("facade_id") if located else None,"floor_ref":view.get("floor_ref") if located else None,"apartment_reference":assigned_apartment,"apartment_candidates":apartment_refs,"attribution":attribution,"attribution_reason":reason,"localization_distance_m":located.get("distance_m") if located else None,"class_name":item.get("class_name"),"confidence":item.get("confidence"),"bbox":item.get("bbox"),"world_position":item.get("world_position"),"history":item.get("history",[])})
        db.add(candidate); db.flush(); candidate_count+=1
        imported_detections.append({"detection_id":item.get("id"),"class_name":item.get("class_name"),"confidence":item.get("confidence"),"status":"candidate_to_review","revisit_status":item.get("status"),"revisit_reason":revisit_reason,"building_ref":building_ref,"facade_ref":view.get("facade_id") if located else None,"floor_ref":view.get("floor_ref") if located else None,"apartment_reference":assigned_apartment,"attribution":attribution,"attribution_reason":reason,"inspection_id":inspection.id})
        candidate_image=root/"anomalies"/str(item.get("id",""))/"initial.jpg"
        if candidate_image.is_file() and candidate_image.stat().st_size<=20*1024*1024:
            key=uuid4().hex+".jpg"; shutil.copyfile(candidate_image,uploads/key)
            db.add(Attachment(anomaly_id=candidate.id,uploader_id=actor.id,visibility="internal",filename=candidate_image.name,storage_key=key,content_type="image/jpeg",size=candidate_image.stat().st_size,phase="general",include_in_report=False,source_metadata={"mission_id":mission_id,"run_id":run_id,"detection_id":item.get("id"),"class_name":item.get("class_name"),"confidence":item.get("confidence"),"attribution":"ambiguous"}))
    targets=plan.get("apartment_targets") or []
    if targets and inspections:
        # A unit sector can be photographed over several sorties of the same
        # mission (30 Nov: L13/L14 split in two runs, each declared
        # incomplete). Count distinct in-sector coverage keys over every run
        # of this mission already imported, plus this run.
        db.flush()
        mission_inspections=[i for i in db.scalars(select(Inspection).where(Inspection.source=="simulator"))
                             if mission_id and (i.source_metadata or {}).get("mission_id")==mission_id] or list(inspections.values())
        seen=set()
        for attachment in db.scalars(select(Attachment).where(Attachment.inspection_id.in_([i.id for i in mission_inspections]))):
            meta=attachment.source_metadata or {}
            if meta.get("apartment_ref") and meta.get("surface_id"):
                seen.add((meta["surface_id"],meta.get("coverage_key") or f'{meta.get("run_id")}:{meta.get("request_id")}'))
        photographed={}
        for surface_id,_ in seen:
            photographed[surface_id]=photographed.get(surface_id,0)+1
        coverage=[]
        for target in targets:
            rows=[{"surface_id":r.get("surface_id"),"facade_ref":r.get("facade_ref"),"planned":len(r.get("waypoints") or []),
                   "photographed_in_sector":photographed.get(r.get("surface_id"),0),
                   "horizontal_coverage":r.get("horizontal_coverage"),"vertical_coverage":r.get("vertical_coverage")} for r in target.get("surfaces",[])]
            full=all(r["horizontal_coverage"]>=.99 and r["vertical_coverage"]>=.99 for r in rows)
            shot=bool(rows) and all(r["planned"] and r["photographed_in_sector"]>=r["planned"] for r in rows)
            reasons=[]
            if not shot:
                reasons.append("vues partagées avec un logement voisin ou non photographiées : "+
                    ", ".join(f"{r['photographed_in_sector']}/{r['planned']} sur {r['facade_ref']}" for r in rows))
            for r in rows:
                if (r["horizontal_coverage"] or 0)<.99 or (r["vertical_coverage"] or 0)<.99:
                    reasons.append(f"{r['facade_ref']} : secteur dans le champ à {round((r['horizontal_coverage'] or 0)*100)} % en largeur × "
                                   f"{round((r['vertical_coverage'] or 0)*100)} % en hauteur")
            coverage.append({"reference":target.get("reference"),"surfaces":rows,
                "status":"secteur_présumé_complet" if shot and full else "incomplet",
                "reason":None if shot and full else " ; ".join(reasons)})
        complete=all(c["status"]=="secteur_présumé_complet" for c in coverage)
        for inspection in set(mission_inspections)|set(inspections.values()):
            meta=dict(inspection.source_metadata or {}); meta["apartment_sector_coverage"]=coverage
            landing=(meta.get("landing_result") or {})
            safe=landing.get("status")=="landed_on_H" and float(landing.get("horizontal_error_m",999))<.5
            if complete and meta.get("sector_incomplete_demoted") and safe and inspection.status=="in_progress":
                # Completed by a later sortie of the same mission.
                inspection.status="completed"; inspection.completed_date=date.today()
                inspection.conclusion="Inspection importée; secteur extérieur présumé couvert sur l’ensemble des sorties de la mission. Résultats à vérifier par un administrateur."
                meta["sector_incomplete_demoted"]=False
            inspection.source_metadata=meta
            if not complete:
                # A safe flight is not a complete unit inspection.
                if inspection.status=="completed":
                    inspection.status="in_progress"; inspection.completed_date=None
                    meta["sector_incomplete_demoted"]=True; inspection.source_metadata=meta
                inspection.conclusion=("Inspection importée; secteur extérieur présumé du logement incomplet : "+
                    "; ".join(f"{c['reference']} — {c['reason']}" for c in coverage if c["status"]!="secteur_présumé_complet")+
                    ". Résultats à vérifier par un administrateur.")
    # Status polling re-imports finished runs; only record an import that
    # actually added something, otherwise each poll wrote one audit row
    # (≈330 000/day on 27 Nov 2026).
    if not already_imported or photo_count or candidate_count:
      audit(db,actor,"Run Saada importé", "inspections",next(iter(inspections.values())).id if inspections else 0,f"run={run_id}; bâtiments={len(inspections)}; captures={photo_count}; captures_non_rattachées={unresolved_frames}; candidates={candidate_count}; landing={landed.get('status')}")
    db.commit()
    # gg0108: every sortie of one mission belongs to ONE business inspection;
    # name and classify the new photos right away (never blocks the import).
    try:
        from .hub.sync import sync_all
        sync_all(db, keys={f"mission:{mission_id}" if mission_id else f"run:{run_id}"})
        db.commit()
    except Exception:
        db.rollback()
        logging.getLogger(__name__).exception("hub_sync_after_import_failed run=%s", run_id)
    return {"inspection_id":next(iter(inspections.values())).id if inspections else None,"inspection_ids":[i.id for i in inspections.values()],"run_id":run_id,"already_imported":already_imported and photo_count==0 and candidate_count==0,"captures_imported":photo_count,"unresolved_capture_count":unresolved_frames,"detections_as_candidates":candidate_count,"raw_detections_unassigned":max(0,report.get("raw_detections",0)-len(report.get("anomalies",[])),),"detections":imported_detections,"safe_landing":safe_landing,"raw_detection_count":report.get("raw_detections",0)}
