"""« Analyse intelligente » API (administrators only).

No endpoint returns or accepts the provider key. Jobs larger than
``AI_MASS_ANALYSIS_THRESHOLD`` photos require ``confirm_mass``: nothing is
sent in bulk without an explicit administrator decision.
"""
from __future__ import annotations

import io
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import AiAnalysisJob, AiAnalysisResult, AiAnalysisTask, AiFinding, AiProviderUsage, User
from ..security import administrator
from ..services import audit
from . import imaging, photos, prompt
from .quota import utcnow
from .schemas import CLASS_LABELS_FR, DEFECT_CLASSES, FindingReview, JobCreate, ManualFinding
from .service import ACTIVE, engine, promote

router = APIRouter(prefix="/ai", tags=["Analyse intelligente"])
REQUESTS_PER_PHOTO = {"standard": (1, 1), "detailed": (4, 4), "adaptive": (1, 3)}


def _finding(f: AiFinding) -> dict:
    return {"id": f.id, "class_name": f.class_name, "class_label": CLASS_LABELS_FR[f.class_name],
            "description_fr": f.description_fr, "visual_location_fr": f.visual_location_fr, "bbox": f.bbox,
            "visual_cues": f.visual_cues or [], "uncertainty": f.uncertainty, "origin": f.origin,
            "review_status": f.review_status, "original_class_name": f.original_class_name,
            "original_bbox": f.original_bbox, "reviewer_note": f.reviewer_note, "anomaly_id": f.anomaly_id,
            "reviewed_at": f.reviewed_at.isoformat() if f.reviewed_at else None}


def _result(r: AiAnalysisResult) -> dict:
    return {"id": r.id, "photo_key": r.photo_key, "image_sha256": r.image_sha256, "status": r.status,
            "provider": r.provider, "model": r.model, "prompt_version": r.prompt_version, "mode": r.mode,
            "preprocess_version": r.preprocess_version, "image_quality": r.image_quality,
            "overall_uncertainty": r.overall_uncertainty, "needs_human_review": r.needs_human_review,
            "summary_fr": r.summary_fr, "analyzed_at": r.analyzed_at.isoformat(), "processing_ms": r.processing_ms,
            "requests_count": r.requests_count, "prompt_tokens": r.prompt_tokens,
            "completion_tokens": r.completion_tokens, "current": r.current,
            "findings": [_finding(f) for f in r.findings],
            "reference_match": (r.image_quality or {}).get("reference_match"),
            "disclaimer": (("Correspondance avec une référence préannotée de l’environnement simulé (analyse visuelle "
                            "réalisée par Claude puis enregistrée dans image_defects.json). Ce n’est ni une détection "
                            "IA en temps réel ni une vérité scientifique. Aucune anomalie n’est retenue sans "
                            "validation humaine.") if r.provider == "reference" else
                           ("Candidats proposés par un modèle de vision généraliste. L’incertitude est déclarée par "
                            "le modèle, ce n’est pas une probabilité calibrée. Aucune anomalie n’est retenue sans "
                            "validation humaine."))}


def _current_results(db: Session) -> dict[str, AiAnalysisResult]:
    return {r.photo_key: r for r in db.scalars(select(AiAnalysisResult).where(AiAnalysisResult.current.is_(True)))}


def _latest_tasks(db: Session) -> dict[str, AiAnalysisTask]:
    latest = select(func.max(AiAnalysisTask.id)).group_by(AiAnalysisTask.photo_key)
    return {t.photo_key: t for t in db.scalars(select(AiAnalysisTask).where(AiAnalysisTask.id.in_(latest)))}


def _filter(items: list[dict], mission_id=None, building=None, facade=None) -> list[dict]:
    return [p for p in items if (not mission_id or p["mission_id"] == mission_id)
            and (not building or p["building_ref"] == building) and (not facade or p["facade_ref"] == facade)]


@router.get("/status")
def status(actor: User = Depends(administrator), db: Session = Depends(get_db)):
    eng = engine()
    all_items = photos.all_photos()
    results = _current_results(db)
    by_status: dict[str, int] = {}
    for r in results.values():
        by_status[r.status] = by_status.get(r.status, 0) + 1
    tasks = dict(db.execute(select(AiAnalysisTask.status, func.count()).group_by(AiAnalysisTask.status)).all())
    classes = dict(db.execute(select(AiFinding.class_name, func.count()).join(AiAnalysisResult).where(
        AiAnalysisResult.current.is_(True), AiFinding.review_status != "rejected").group_by(AiFinding.class_name)).all())
    usage = db.get(AiProviderUsage, (eng.provider.name, utcnow().date()))
    latest = _latest_tasks(db)
    return {
        "enabled": settings.ai_analysis_enabled if eng.provider.name != "reference" else True,
        "configured": (eng.provider.status().get("available", False) if eng.provider.name == "reference"
                       else bool(settings.groq_api_key.get_secret_value())),
        "provider_setting": settings.ai_provider,
        "reference": eng.provider.status() if eng.provider.name == "reference" else None,
        "providers": [{"name": "reference", "active": settings.ai_provider == "reference",
                       "label": "Base de référence visuelle préannotée (simulation)"},
                      {"name": "groq", "active": settings.ai_provider == "groq", "label": "Groq (facultatif)"},
                      {"name": "yolo", "active": False, "label": "YOLO (conservé, désactivé)"}],
        "provider": eng.provider.name, "model": eng.provider.model, "prompt_version": prompt.PROMPT_VERSION,
        "preprocess_version": imaging.PREPROCESS_VERSION, "paused_reason": eng.paused_reason,
        "worker_running": bool(eng._threads), "mass_threshold": settings.ai_mass_analysis_threshold,
        "limits": {"requests_per_minute": settings.groq_max_requests_per_minute,
                   "tokens_per_minute": settings.groq_max_tokens_per_minute,
                   "daily_requests": settings.groq_max_daily_requests, "daily_tokens": settings.groq_max_daily_tokens,
                   "concurrent_requests": settings.groq_max_concurrent_requests,
                   "max_retries": settings.groq_max_retries, "estimated_tokens_per_request": eng.request_cost},
        "quota": eng.gate.snapshot() | {
            "requests_today": usage.requests if usage else 0, "tokens_today": (usage.prompt_tokens + usage.completion_tokens) if usage else 0,
            "rate_limited_today": usage.rate_limited if usage else 0, "errors_today": usage.errors if usage else 0,
            "provider_headers": usage.last_rate if usage else {}},
        "counts": {"photos": len(all_items), "analyzed": len(results),
                   "pending": sum(v for k, v in tasks.items() if k in ACTIVE),
                   "with_defects": by_status.get("defects_found", 0), "no_defect": by_status.get("no_defect", 0),
                   "needs_review": by_status.get("needs_review", 0),
                   "insufficient_quality": by_status.get("insufficient_quality", 0),
                   "failed": sum(1 for t in latest.values() if t.status == "failed"),
                   "findings_to_review": db.scalar(select(func.count()).select_from(AiFinding).join(AiAnalysisResult).where(
                       AiAnalysisResult.current.is_(True), AiFinding.review_status == "pending")) or 0},
        "classes": [{"class_name": c, "label": CLASS_LABELS_FR[c], "count": classes.get(c, 0)} for c in DEFECT_CLASSES],
    }


@router.post("/provider/resume")
def resume(actor: User = Depends(administrator), db: Session = Depends(get_db)):
    eng = engine()
    eng.paused_reason = ""
    eng.wake()
    audit(db, actor, "ai_provider_resumed", "ai_provider", 0, eng.provider.name)
    db.commit()
    return {"paused_reason": ""}


@router.get("/photos")
def list_photos(mission_id: str | None = Query(None, pattern=r"^[0-9a-f-]{36}$"), building: str | None = None,
                facade: str | None = None, status: str | None = None, offset: int = Query(0, ge=0),
                limit: int = Query(48, ge=1, le=200), actor: User = Depends(administrator),
                db: Session = Depends(get_db)):
    every = photos.all_photos()
    items = _filter(every, mission_id, building, facade)
    results = _current_results(db)
    tasks = _latest_tasks(db)

    def state(p):
        r, t = results.get(p["key"]), tasks.get(p["key"])
        if t and t.status in ACTIVE:
            return t.status
        if t and t.status == "failed" and (not r or t.id and r.analyzed_at < t.updated_at):
            return "failed"
        return r.status if r else "not_analyzed"

    rows = []
    for p in items:
        s = state(p)
        if status and s != status:
            continue
        r = results.get(p["key"])
        rows.append(photos.public(p) | {"analysis_state": s, "result_id": r.id if r else None,
                                        "findings": len([f for f in r.findings if f.review_status != "rejected"]) if r else 0,
                                        "task_error": tasks[p["key"]].error if p["key"] in tasks and s == "failed" else ""})
    missions = sorted({p["mission_id"] for p in every})
    scoped = _filter(every, mission_id)
    return {"total": len(rows), "offset": offset, "limit": limit, "items": rows[offset:offset + limit],
            "missions": [{"mission_id": m, "photos": sum(1 for p in every if p["mission_id"] == m),
                          "source": next(p["source"] for p in every if p["mission_id"] == m)} for m in missions],
            "buildings": sorted({p["building_ref"] for p in scoped if p["building_ref"]}),
            "facades": sorted({p["facade_ref"] for p in _filter(scoped, None, building) if p["facade_ref"]})}


@router.get("/photos/image")
def photo_image(key: str = Query(max_length=300), thumbnail: bool = False, actor: User = Depends(administrator)):
    photo = photos.resolve(key)
    data, sha = photos.read_bytes(photo)
    if thumbnail:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            image = image.convert("RGB")
            image.thumbnail((320, 240))
            out = io.BytesIO()
            image.save(out, format="JPEG", quality=78)
        data = out.getvalue()
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600",
                                                            "X-Image-SHA256": sha})


@router.get("/reference/image")
def reference_image(point_id: str = Query(pattern=r"^[A-Za-z0-9_.-]{3,80}$"), actor: User = Depends(administrator)):
    """Reference photo of a permanent inspection point (read-only reference directory)."""
    eng = engine()
    if eng.provider.name != "reference":
        raise HTTPException(409, "Le fournisseur actif n’utilise pas de base de référence.")
    try:
        ref, _digest = eng.provider._load()
        point = ref.points.get(point_id)
        if point is None:
            raise HTTPException(404, "Point absent de la base de référence.")
        path = eng.provider.reference_image_path(point)
        data = path.read_bytes()
    except (OSError, ValueError):
        raise HTTPException(404, "Photo de référence indisponible.") from None
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600",
                                                            "X-Image-SHA256": point.reference_sha256})


def _selection(body: JobCreate, db: Session) -> list[dict]:
    every = photos.all_photos()
    if body.scope == "photos":
        index = {p["key"]: p for p in every}
        missing = [k for k in body.photo_keys if k not in index]
        if not body.photo_keys or missing:
            raise HTTPException(422, f"Photo(s) introuvable(s) : {len(missing)}." if missing else "Aucune photo sélectionnée.")
        return [index[k] for k in dict.fromkeys(body.photo_keys)]
    if body.scope == "mission" and not body.mission_id:
        raise HTTPException(422, "Choisissez une mission.")
    if body.scope == "building" and not body.building_ref:
        raise HTTPException(422, "Choisissez un bâtiment.")
    if body.scope == "facade" and not body.facade_ref:
        raise HTTPException(422, "Choisissez une façade.")
    items = _filter(every, body.mission_id, body.building_ref, body.facade_ref)
    if body.scope == "unanalyzed":
        analysed = set(db.scalars(select(AiAnalysisResult.photo_key).distinct()))
        items = [p for p in items if p["key"] not in analysed]
    elif body.scope == "failed":
        latest = _latest_tasks(db)
        items = [p for p in items if p["key"] in latest and latest[p["key"]].status == "failed"]
    return items


def provider_ready(eng) -> None:
    """409 with the reason when the active provider cannot run a job."""
    if settings.ai_provider == "yolo":
        raise HTTPException(409, "YOLO est conservé mais désactivé : aucune intégration active (AI_PROVIDER=yolo).")
    if eng.provider.name == "reference":
        state = eng.provider.status()
        if not state.get("available"):
            raise HTTPException(409, f"Base de référence indisponible : {state.get('error')}.")
        return
    if not settings.ai_analysis_enabled:
        raise HTTPException(409, "L’analyse intelligente est désactivée (AI_ANALYSIS_ENABLED).")
    if not settings.groq_api_key.get_secret_value():
        raise HTTPException(409, "Aucune clé de fournisseur configurée côté serveur (GROQ_API_KEY).")


@router.post("/jobs", status_code=201)
def create_job(body: JobCreate, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    if body.idempotency_key:
        existing = db.scalar(select(AiAnalysisJob).where(AiAnalysisJob.idempotency_key == body.idempotency_key))
        if existing:
            return _job(db, existing) | {"idempotent_replay": True}
    provider_ready(engine())
    items = _selection(body, db)
    active = set(db.scalars(select(AiAnalysisTask.photo_key).where(
        AiAnalysisTask.status.in_(ACTIVE), AiAnalysisTask.mode == body.mode)))
    todo = [p for p in items if p["key"] not in active]
    if not todo:
        raise HTTPException(409, "Toutes les photos sélectionnées sont déjà en file d’attente (ou aucune photo).")
    low, high = REQUESTS_PER_PHOTO[body.mode]
    external = engine().provider.name != "reference"  # the reference lookup sends nothing outside
    if external and len(todo) > settings.ai_mass_analysis_threshold and not body.confirm_mass:
        raise HTTPException(409, {"code": "confirmation_required", "photos": len(todo),
                                  "estimated_requests": [low * len(todo), high * len(todo)],
                                  "message": (f"{len(todo)} photos ({low * len(todo)} à {high * len(todo)} requêtes). "
                                              "Confirmez l’analyse massive.")})
    job = AiAnalysisJob(id=str(uuid4()), idempotency_key=body.idempotency_key, created_by_id=actor.id,
                        mode=body.mode, scope=body.scope, status="queued", total=len(todo), force=body.force,
                        selection={k: v for k, v in body.model_dump().items() if k not in ("photo_keys",)} |
                                  {"photo_count": len(todo), "skipped_already_queued": len(items) - len(todo)})
    db.add(job)
    db.flush()
    now = utcnow()
    db.add_all([AiAnalysisTask(job_id=job.id, photo_key=p["key"], mode=body.mode, status="queued", attempts=0,
                               next_attempt_at=now, error_code="", error="", from_cache=False) for p in todo])
    audit(db, actor, "ai_job_created", "ai_job", 0, f"{job.id} mode={body.mode} photos={len(todo)}")
    db.commit()
    engine().wake()
    return _job(db, job) | {"skipped_already_queued": len(items) - len(todo)}


def _job(db: Session, job: AiAnalysisJob) -> dict:
    counts = dict(db.execute(select(AiAnalysisTask.status, func.count()).where(
        AiAnalysisTask.job_id == job.id).group_by(AiAnalysisTask.status)).all())
    usage = db.execute(select(func.coalesce(func.sum(AiAnalysisResult.requests_count), 0)).join(
        AiAnalysisTask, AiAnalysisTask.result_id == AiAnalysisResult.id).where(
        AiAnalysisTask.job_id == job.id, AiAnalysisTask.from_cache.is_(False))).scalar()
    done = sum(v for k, v in counts.items() if k not in ACTIVE)
    return {"id": job.id, "mode": job.mode, "scope": job.scope, "status": job.status, "total": job.total,
            "force": job.force, "selection": job.selection, "counts": counts, "done": done,
            "progress": round(done / job.total, 3) if job.total else 1.0, "requests_sent": usage,
            "created_at": job.created_at.isoformat(), "finished_at": job.finished_at.isoformat() if job.finished_at else None}


@router.get("/jobs")
def list_jobs(actor: User = Depends(administrator), db: Session = Depends(get_db)):
    rows = db.scalars(select(AiAnalysisJob).order_by(AiAnalysisJob.created_at.desc()).limit(20)).all()
    return [_job(db, j) for j in rows]


def _get_job(db: Session, job_id: str) -> AiAnalysisJob:
    job = db.get(AiAnalysisJob, job_id)
    if not job:
        raise HTTPException(404, "Tâche d’analyse introuvable.")
    return job


@router.get("/jobs/{job_id}")
def job_detail(job_id: str, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    job = _get_job(db, job_id)
    failed = db.scalars(select(AiAnalysisTask).where(AiAnalysisTask.job_id == job_id, AiAnalysisTask.status.in_(
        ("failed", "rate_limited"))).order_by(AiAnalysisTask.id).limit(100)).all()
    return _job(db, job) | {"errors": [{"task_id": t.id, "photo_key": t.photo_key, "status": t.status,
                                         "error_code": t.error_code, "error": t.error, "attempts": t.attempts,
                                         "next_attempt_at": t.next_attempt_at.isoformat()} for t in failed]}


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    job = _get_job(db, job_id)
    if job.status in ("completed", "failed", "cancelled"):
        raise HTTPException(409, "Cette tâche est déjà terminée.")
    count = db.execute(update(AiAnalysisTask).where(AiAnalysisTask.job_id == job_id, AiAnalysisTask.status.in_(
        ACTIVE)).values(status="cancelled", locked_at=None)).rowcount
    job.status, job.finished_at = "cancelled", utcnow()
    audit(db, actor, "ai_job_cancelled", "ai_job", 0, f"{job_id} tasks={count}")
    db.commit()
    return _job(db, job)


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    job = _get_job(db, job_id)
    count = db.execute(update(AiAnalysisTask).where(AiAnalysisTask.job_id == job_id,
                                                    AiAnalysisTask.status == "failed").values(
        status="queued", attempts=0, next_attempt_at=utcnow(), error_code="", error="")).rowcount
    if not count:
        raise HTTPException(409, "Aucune analyse en échec à reprendre.")
    job.status, job.finished_at = "queued", None
    audit(db, actor, "ai_job_retried", "ai_job", 0, f"{job_id} tasks={count}")
    db.commit()
    engine().wake()
    return _job(db, job)


@router.get("/results")
def photo_results(key: str = Query(max_length=300), actor: User = Depends(administrator),
                  db: Session = Depends(get_db)):
    photo = photos.resolve(key)
    rows = db.scalars(select(AiAnalysisResult).where(AiAnalysisResult.photo_key == key).order_by(
        AiAnalysisResult.id.desc()).limit(10)).all()
    task = _latest_tasks(db).get(key)
    return {"photo": photos.public(photo), "current": _result(rows[0]) if rows else None,
            "history": [{"id": r.id, "mode": r.mode, "status": r.status, "model": r.model,
                         "prompt_version": r.prompt_version, "analyzed_at": r.analyzed_at.isoformat()} for r in rows],
            "task": {"status": task.status, "error": task.error, "error_code": task.error_code} if task else None}


def _get_finding(db: Session, finding_id: int) -> AiFinding:
    finding = db.get(AiFinding, finding_id)
    if not finding:
        raise HTTPException(404, "Constat introuvable.")
    return finding


@router.post("/findings/{finding_id}/review")
def review_finding(finding_id: int, body: FindingReview, actor: User = Depends(administrator),
                   db: Session = Depends(get_db)):
    finding = _get_finding(db, finding_id)
    if finding.anomaly_id and body.decision != "confirm":
        raise HTTPException(409, "Ce constat est déjà devenu une anomalie : modifiez ou écartez l’anomalie elle-même.")
    if body.class_name and body.class_name != finding.class_name:
        finding.original_class_name = finding.original_class_name or finding.class_name
        finding.class_name = body.class_name
    if body.bbox is not None:
        finding.original_bbox = finding.original_bbox or finding.bbox
        finding.bbox = body.bbox.model_dump()
    if body.description_fr:
        finding.description_fr = body.description_fr
    finding.reviewer_note = body.note
    finding.reviewed_by_id, finding.reviewed_at = actor.id, utcnow()
    finding.review_status = {"confirm": "confirmed", "reject": "rejected", "reset": "pending"}[body.decision]
    anomaly = promote(db, finding, actor) if body.decision == "confirm" else None
    audit(db, actor, f"ai_finding_{finding.review_status}", "ai_finding", finding.id,
          f"class={finding.class_name}" + (f" anomaly={anomaly.id}" if anomaly else ""))
    db.commit()
    return _finding(finding) | {"anomaly_inspection_id": anomaly.inspection_id if anomaly else None}


@router.post("/results/{result_id}/findings", status_code=201)
def add_finding(result_id: int, body: ManualFinding, actor: User = Depends(administrator),
                db: Session = Depends(get_db)):
    result = db.get(AiAnalysisResult, result_id)
    if not result:
        raise HTTPException(404, "Analyse introuvable.")
    finding = AiFinding(result_id=result.id, class_name=body.class_name, description_fr=body.description_fr,
                        visual_location_fr=body.visual_location_fr, bbox=body.bbox.model_dump() if body.bbox else None,
                        visual_cues=[], uncertainty=None, origin="manual", review_status="pending",
                        reviewer_note=body.note, reviewed_by_id=actor.id, reviewed_at=utcnow())
    db.add(finding)
    db.flush()
    audit(db, actor, "ai_finding_added", "ai_finding", finding.id, f"class={body.class_name}")
    db.commit()
    db.refresh(finding)
    return _finding(finding)


@router.get("/findings/{finding_id}/revisit-proposal")
def revisit_proposal(finding_id: int, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    """Suggested targets for a revisit mission; planning and flight keep every existing check."""
    finding = _get_finding(db, finding_id)
    if finding.review_status != "confirmed":
        raise HTTPException(409, "Confirmez d’abord le constat avant de proposer une revisite.")
    photo = photos.resolve(finding.result.photo_key)
    candidates = photo.get("apartment_candidates") or []
    if candidates:
        scope, refs = "apartments", sorted(set(candidates))
        why = "Logements dans le champ de la caméra (attribution à confirmer) : la revisite les couvre tous."
    elif photo.get("building_ref"):
        scope, refs = "buildings", [photo["building_ref"]]
        why = "Aucun logement candidat enregistré : la revisite couvre le bâtiment."
    else:
        raise HTTPException(409, "La photo ne permet pas de cibler une revisite (bâtiment inconnu).")
    return {"scope": scope, "target_references": refs, "explanation": why,
            "notice": ("Proposition post-vol : la mission est seulement planifiée. Son lancement reste soumis au "
                       "contrôle prévol, au géorepérage et aux protections habituelles.")}
