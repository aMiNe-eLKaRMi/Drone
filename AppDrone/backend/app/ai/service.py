"""Analysis engine: cache, provider calls, persistent queue and worker.

Task life cycle (``ai_analysis_tasks.status``)::

    queued ──claim──▶ processing ──▶ completed | needs_review
       ▲                  │
       │                  ├─ 429 / quota ─▶ rate_limited (waits, attempts unchanged)
       │                  ├─ 5xx / network / timeout / invalid answer ─▶ queued with
       │                  │      bounded exponential backoff, then failed after max retries
       │                  └─ 401/403, unreadable photo, rejected request ─▶ failed
       └──────── retry (administrator) ◀── failed ; cancel ─▶ cancelled

A provider error is never turned into "no defect": the task fails or waits and
no result is stored. On start-up, tasks left in ``processing`` by a stopped
backend go back to ``queued`` (no result was committed for them).
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal
from ..models import (AiAnalysisJob, AiAnalysisResult, AiAnalysisTask, AiFinding, AiProviderUsage, Anomaly,
                      Attachment, Building, Inspection, User)
from . import imaging, photos, prompt
from .groq import GroqVisionProvider
from .reference import ReferenceDefectProvider
from .provider import AuthenticationFailed, ProviderError, RateLimited, VisionProvider
from .quota import QuotaGate, backoff_seconds, next_utc_midnight, utcnow
from .schemas import CLASS_LABELS_FR, ImageQuality, ModelAnswer

logger = logging.getLogger("residia.ai")

TERMINAL = {"completed", "failed", "cancelled", "needs_review"}
ACTIVE = {"pending", "queued", "processing", "rate_limited"}
CATEGORY = {"crack": "crack", "leakage": "humidity", "abscission": "detachment",
            "corrosion": "corrosion", "bulge": "other"}
PROMPT_TOKENS_ESTIMATE = 900  # system + user text; measured ~800 with facade-v1.2
MAX_INLINE_WAIT_S = 65.0


def cache_key(image_sha256: str, provider: str, model: str, mode: str) -> str:
    raw = "|".join((image_sha256, provider, model, prompt.PROMPT_VERSION, mode, imaging.PREPROCESS_VERSION))
    return hashlib.sha256(raw.encode()).hexdigest()


def _reference_sheet() -> bytes | None:
    path = settings.groq_reference_sheet_path
    if not path:
        return None
    try:
        return Path(path).read_bytes()
    except OSError:
        logger.warning("ai_reference_sheet_unreadable")
        return None


class Cancelled(Exception):
    pass


def default_provider():
    """Provider chosen by AI_PROVIDER. « reference » (default) needs no key and
    sends nothing outside; « groq » is optional; « yolo » stays disabled."""
    if settings.ai_provider == "groq":
        return GroqVisionProvider(
            settings.groq_api_key.get_secret_value(), settings.groq_model,
            settings.groq_timeout_seconds, settings.groq_max_completion_tokens,
            reasoning_effort=settings.groq_reasoning_effort, reference=_reference_sheet())
    return ReferenceDefectProvider(settings.reference_defects_path,
                                   max_position_m=settings.reference_max_position_m,
                                   max_angle_deg=settings.reference_max_angle_deg,
                                   min_similarity=settings.reference_min_similarity)


def worker_enabled() -> bool:
    """The background worker runs for the reference lookup (local, no cost) or
    for Groq only when it is explicitly enabled with a key."""
    if settings.ai_provider == "reference":
        return True
    return (settings.ai_provider == "groq" and settings.ai_analysis_enabled
            and bool(settings.groq_api_key.get_secret_value()))


class AnalysisEngine:
    def __init__(self, provider: VisionProvider | None = None, session_factory=SessionLocal):
        self.provider = provider or default_provider()
        self.gate = QuotaGate(settings.groq_max_requests_per_minute, settings.groq_max_tokens_per_minute)
        self.session_factory = session_factory
        self.paused_reason = ""
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._threads: list[threading.Thread] = []
        self.request_cost = settings.groq_image_token_cost + PROMPT_TOKENS_ESTIMATE + 400

    # ---------------------------------------------------------------- usage
    def _usage(self, db: Session) -> AiProviderUsage:
        row = db.get(AiProviderUsage, (self.provider.name, utcnow().date()))
        if row is None:
            row = AiProviderUsage(provider=self.provider.name, day=utcnow().date(), requests=0, prompt_tokens=0,
                                  completion_tokens=0, rate_limited=0, errors=0, last_rate={}, paused_reason="")
            db.add(row)
            db.flush()
        return row

    def _record(self, *, requests=0, prompt_tokens=0, completion_tokens=0, rate_limited=0, errors=0, rate=None):
        with self.session_factory() as db:
            row = self._usage(db)
            row.requests += requests
            row.prompt_tokens += prompt_tokens
            row.completion_tokens += completion_tokens
            row.rate_limited += rate_limited
            row.errors += errors
            if rate:
                row.last_rate = {k: v for k, v in rate.items() if v is not None}
            db.commit()

    def daily_requests(self, db: Session) -> int:
        row = db.get(AiProviderUsage, (self.provider.name, utcnow().date()))
        return row.requests if row else 0

    def daily_tokens(self, db: Session) -> int:
        row = db.get(AiProviderUsage, (self.provider.name, utcnow().date()))
        return (row.prompt_tokens + row.completion_tokens) if row else 0

    # ---------------------------------------------------------------- calls
    def _call(self, jpeg: bytes, tile: bool, cancelled) -> tuple[ModelAnswer, dict]:
        with self.session_factory() as db:
            if self.daily_requests(db) >= settings.groq_max_daily_requests:
                wait = (next_utc_midnight() - utcnow()).total_seconds()
                raise RateLimited("Plafond journalier configuré atteint (GROQ_MAX_DAILY_REQUESTS).", retry_after_s=wait)
            if self.daily_tokens(db) + self.request_cost > settings.groq_max_daily_tokens:
                wait = (next_utc_midnight() - utcnow()).total_seconds()
                raise RateLimited("Plafond journalier de jetons atteint (GROQ_MAX_DAILY_TOKENS).", retry_after_s=wait)
        waited = 0.0
        while True:
            wait = self.gate.reserve(self.request_cost)
            if not wait:
                break
            if wait > MAX_INLINE_WAIT_S or waited > 3 * MAX_INLINE_WAIT_S:
                raise RateLimited(self.gate.block_reason or "Limite par minute atteinte.", retry_after_s=wait)
            if cancelled():
                raise Cancelled()
            time.sleep(min(wait, 5.0))
            waited += min(wait, 5.0)
        try:
            call = self.provider.analyze(jpeg, tile=tile)
        except RateLimited as exc:
            self.gate.block(exc.retry_after_s or 60.0, "HTTP 429 du fournisseur")
            self._record(rate_limited=1)
            raise
        except ProviderError:
            # 5xx, timeout, invalid answer: the request reached (or may have
            # reached) the provider and counts against the quota.
            self._record(requests=1, errors=1)
            raise
        self.gate.observe(call.rate, self.request_cost)
        self._record(requests=1, prompt_tokens=call.prompt_tokens, completion_tokens=call.completion_tokens,
                     rate=call.rate)
        return call.answer, {"prompt_tokens": call.prompt_tokens, "completion_tokens": call.completion_tokens,
                             "latency_ms": call.latency_ms}

    def analyze_bytes(self, data: bytes, mode: str, cancelled=lambda: False) -> tuple[ModelAnswer, dict]:
        """Analyse one photo. Raises ``imaging.UnreadableImage`` or ``ProviderError``."""
        started = time.monotonic()
        image = imaging.open_image(data)
        metrics = imaging.quality_metrics(image)
        stats = {"requests": 0, "prompt_tokens": 0, "completion_tokens": 0, "local_quality": metrics, "tiles": []}

        def add(s):
            stats["requests"] += 1
            stats["prompt_tokens"] += s["prompt_tokens"]
            stats["completion_tokens"] += s["completion_tokens"]

        if imaging.locally_unusable(metrics):
            answer = ModelAnswer(status="insufficient_quality", defects=[],
                                 image_quality=ImageQuality(level="unusable", issues=metrics["local_issues"] or ["image uniforme"]),
                                 overall_uncertainty="low", needs_human_review=False, regions_to_inspect=[],
                                 summary_fr="Photographie inexploitable (contrôle local avant envoi) : aucune requête envoyée.")
        else:
            full = None
            tile_answers = []
            if mode in ("standard", "adaptive"):
                full, s = self._call(imaging.encode(image), False, cancelled)
                add(s)
            chosen = imaging.tiles() if mode == "detailed" else imaging.adaptive_tiles(full) if mode == "adaptive" else []
            for tile in chosen:
                if cancelled():
                    raise Cancelled()
                answer_tile, s = self._call(imaging.encode(imaging.crop(image, tile), upscale=True), True, cancelled)
                add(s)
                tile_answers.append((tile, answer_tile))
                stats["tiles"].append(tile.index)
            answer = imaging.combine(full, tile_answers)
        stats["processing_ms"] = int((time.monotonic() - started) * 1000)
        return answer, stats

    def _reference_answer(self, photo: dict, data: bytes) -> tuple[ModelAnswer, dict]:
        started = time.monotonic()
        imaging.open_image(data)  # unreadable JPEG -> UnreadableImage, as for any provider
        answer, info = self.provider.analyze_photo(photos.read_metadata(photo), data)
        return answer, {"requests": 0, "prompt_tokens": 0, "completion_tokens": 0, "tiles": [],
                        "local_quality": {}, "reference_match": info,
                        "processing_ms": int((time.monotonic() - started) * 1000)}

    def _variant(self) -> str:
        return getattr(self.provider, "variant", self.provider.model)

    # ---------------------------------------------------------------- tasks
    def recover(self):
        """Tasks interrupted by a restart go back to the queue (no result was committed)."""
        with self.session_factory() as db:
            count = db.execute(update(AiAnalysisTask).where(AiAnalysisTask.status == "processing").values(
                status="queued", locked_at=None, error_code="interrupted",
                error="Tâche interrompue par un redémarrage ; reprise automatique.")).rowcount
            db.commit()
        if count:
            logger.warning("ai_tasks_recovered count=%s", count)
        return count

    def claim(self, db: Session) -> AiAnalysisTask | None:
        now = utcnow()
        candidates = db.scalars(select(AiAnalysisTask.id).join(AiAnalysisJob).where(
            AiAnalysisTask.status.in_(("queued", "rate_limited")), AiAnalysisTask.next_attempt_at <= now,
            AiAnalysisJob.status.in_(("queued", "processing"))).order_by(AiAnalysisTask.id).limit(5)).all()
        for task_id in candidates:
            # Optimistic claim: portable (PostgreSQL and SQLite) and safe with several workers.
            claimed = db.execute(update(AiAnalysisTask).where(
                AiAnalysisTask.id == task_id, AiAnalysisTask.status.in_(("queued", "rate_limited"))).values(
                status="processing", locked_at=now)).rowcount
            db.commit()
            if claimed == 1:
                return db.get(AiAnalysisTask, task_id)
        return None

    def process_next(self) -> bool:
        """Process one task; False when nothing is ready."""
        if self.paused_reason:
            return False
        with self.session_factory() as db:
            task = self.claim(db)
            if task is None:
                return False
            self._process(db, task)
            self.refresh_job(db, task.job_id)
            db.commit()
        return True

    def _cancelled(self, task_id: int):
        def check():
            with self.session_factory() as db:
                status = db.scalar(select(AiAnalysisTask.status).where(AiAnalysisTask.id == task_id))
                return status == "cancelled"
        return check

    def _process(self, db: Session, task: AiAnalysisTask):
        job = db.get(AiAnalysisJob, task.job_id)
        try:
            photo = photos.resolve(task.photo_key)
            data, sha = photos.read_bytes(photo)
        except Exception as exc:  # HTTPException from the photo sources
            self._fail(task, "photo_unavailable", getattr(exc, "detail", type(exc).__name__))
            return
        key = cache_key(sha, self.provider.name, self._variant(), task.mode)
        if getattr(self.provider, "name", "") == "reference":
            # A cached reference answer belongs to ANOTHER photo key (a capture of
            # the same bytes elsewhere): each photo of each mission gets its own
            # result, and the same photo is never analysed twice by one job.
            key = hashlib.sha256(f"{key}|{task.photo_key}".encode()).hexdigest()
        cached = None if job.force else db.scalar(select(AiAnalysisResult).where(
            AiAnalysisResult.cache_key == key).order_by(AiAnalysisResult.id.desc()))
        if cached:
            self._done(db, task, cached, from_cache=True)
            return
        task.attempts += 1
        try:
            if getattr(self.provider, "name", "") == "reference":
                answer, stats = self._reference_answer(photo, data)
            else:
                answer, stats = self.analyze_bytes(data, task.mode, self._cancelled(task.id))
        except Cancelled:
            task.status, task.locked_at = "cancelled", None
            return
        except imaging.UnreadableImage as exc:
            self._fail(task, "unreadable_image", f"Photo inexploitable : {exc}")
            return
        except RateLimited as exc:
            task.attempts -= 1  # waiting for quota is not a failed attempt
            task.status, task.locked_at, task.error_code = "rate_limited", None, exc.code
            task.error = str(exc)[:500]
            task.next_attempt_at = utcnow() + timedelta(seconds=max(1.0, exc.retry_after_s or 60.0))
            return
        except AuthenticationFailed as exc:
            self.paused_reason = str(exc)
            self._fail(task, exc.code, str(exc))
            logger.error("ai_provider_paused reason=auth_failed")
            return
        except ProviderError as exc:
            if exc.retryable and task.attempts <= settings.groq_max_retries:
                task.status, task.locked_at, task.error_code = "queued", None, exc.code
                task.error = str(exc)[:500]
                task.next_attempt_at = utcnow() + timedelta(seconds=backoff_seconds(task.attempts))
            else:
                self._fail(task, exc.code, str(exc))
            return
        result = self._store(db, task.photo_key, sha, key, task.mode, answer, stats)
        self._done(db, task, result, from_cache=False)

    @staticmethod
    def _fail(task: AiAnalysisTask, code: str, message: str):
        task.status, task.locked_at, task.error_code, task.error = "failed", None, code, str(message)[:500]

    def _done(self, db: Session, task: AiAnalysisTask, result: AiAnalysisResult, from_cache: bool):
        task.result_id, task.from_cache, task.locked_at = result.id, from_cache, None
        task.status = "needs_review" if result.status == "needs_review" else "completed"
        task.error_code = task.error = ""

    def _store(self, db, photo_key, sha, key, mode, answer: ModelAnswer, stats) -> AiAnalysisResult:
        db.execute(update(AiAnalysisResult).where(AiAnalysisResult.photo_key == photo_key).values(current=False))
        quality = answer.image_quality.model_dump() | {"local": stats["local_quality"], "tiles": stats["tiles"]}
        if "reference_match" in stats:
            quality["reference_match"] = stats["reference_match"]
        result = AiAnalysisResult(
            photo_key=photo_key, image_sha256=sha, cache_key=key, provider=self.provider.name,
            model=self._variant(), prompt_version=prompt.PROMPT_VERSION,
            preprocess_version=imaging.PREPROCESS_VERSION, mode=mode, status=answer.status, image_quality=quality,
            overall_uncertainty=answer.overall_uncertainty, needs_human_review=answer.needs_human_review,
            summary_fr=answer.summary_fr, requests_count=stats["requests"], prompt_tokens=stats["prompt_tokens"],
            completion_tokens=stats["completion_tokens"], processing_ms=stats["processing_ms"], current=True)
        db.add(result)
        db.flush()
        for d in answer.defects:
            db.add(AiFinding(result_id=result.id, class_name=d.class_name, description_fr=d.description_fr,
                             visual_location_fr=d.visual_location_fr, bbox=d.bbox.model_dump() if d.bbox else None,
                             visual_cues=d.visual_cues, uncertainty=d.uncertainty, origin="model",
                             review_status="pending", reviewer_note=""))
        db.flush()
        return result

    @staticmethod
    def refresh_job(db: Session, job_id: str):
        job = db.get(AiAnalysisJob, job_id)
        counts = dict(db.execute(select(AiAnalysisTask.status, func.count()).where(
            AiAnalysisTask.job_id == job_id).group_by(AiAnalysisTask.status)).all())
        active = sum(v for k, v in counts.items() if k in ACTIVE)
        if job.status == "cancelled":
            return
        if active:
            job.status = "queued" if set(counts) <= {"queued", "pending"} else "processing"
            return
        job.status = "failed" if counts and set(counts) <= {"failed"} else "completed"
        job.finished_at = job.finished_at or utcnow()

    # ---------------------------------------------------------------- worker
    def start(self):
        if self._threads:
            return
        self.recover()
        for n in range(settings.groq_max_concurrent_requests):
            thread = threading.Thread(target=self._loop, name=f"ai-worker-{n}", daemon=True)
            thread.start()
            self._threads.append(thread)
        logger.info("ai_worker_started threads=%s model=%s", len(self._threads), self._variant())

    def stop(self):
        self._stop.set()
        self._wake.set()
        for thread in self._threads:
            thread.join(timeout=5)
        self._threads.clear()

    def wake(self):
        self._wake.set()

    def _loop(self):
        while not self._stop.is_set():
            try:
                busy = self.process_next()
            except Exception:  # never let the worker die; the task stays recoverable
                logger.exception("ai_worker_iteration_failed")
                busy = False
            if not busy:
                self._wake.wait(timeout=2.0)
                self._wake.clear()


_engine: AnalysisEngine | None = None
_engine_lock = threading.Lock()


def engine() -> AnalysisEngine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = AnalysisEngine()
        return _engine


def set_engine(value: AnalysisEngine | None):
    global _engine
    with _engine_lock:
        _engine = value


# -------------------------------------------------------------------- review
def _inspection_for(db: Session, photo: dict, actor: User, provider: str = "groq") -> Inspection:
    from fastapi import HTTPException

    building = db.scalar(select(Building).where(Building.reference == photo.get("building_ref")))
    if not building:
        raise HTTPException(409, "Bâtiment de la photo inconnu dans Saada : importez d’abord l’inventaire.")
    external = f"ai:{photo['mission_id']}:{building.reference}"
    inspection = db.scalar(select(Inspection).where(Inspection.source == "ai_analysis",
                                                     Inspection.external_reference == external))
    if inspection:
        return inspection
    from ..nomenclature import building_label
    inspection = Inspection(
        reference=f"IA-{photo['mission_id'][:8]}-{building.reference[-6:]}",
        title=(f"Inspection drone (référence de simulation) — {building_label(building)}" if provider == "reference"
               else f"Analyse IA post-vol — {building_label(building)}"), building_id=building.id,
        target_type="building", responsible_id=actor.id, scheduled_date=date.today(),
        completed_date=date.today(), status="completed",
        observations=(("Constats issus de la correspondance des photographies du drone avec la référence "
                       "préannotée de l’environnement simulé (pas une détection IA en temps réel). ")
                      if provider == "reference" else
                      "Constats issus de l’analyse post-vol des photographies du drone par un modèle de vision "
                      "(Groq). ") + "Chaque constat a été examiné et validé par un administrateur.",
        conclusion="", review_status="draft", source="ai_analysis", external_reference=external,
        source_metadata={"mission_id": photo["mission_id"], "building_ref": building.reference})
    db.add(inspection)
    db.flush()
    return inspection


def queue_reference_analysis(db: Session, run_id: str, actor: User) -> dict:
    """Automatic reference lookup of the accepted photos of an imported run.

    Idempotent (one job per run, key ``auto-reference:<run_id>``), local only
    (no external call) and never creates an anomaly: findings stay
    suggestions until an administrator confirms them."""
    from uuid import uuid4
    eng = engine()
    if eng.provider.name != "reference" or settings.ai_provider != "reference":
        return {"queued": 0, "reason": "provider_not_reference"}
    if not eng.provider.status().get("available"):
        return {"queued": 0, "reason": "reference_unavailable"}
    try:
        ref, _digest = eng.provider._load()
        if any(point.source_run_id == run_id for point in ref.points.values()):
            # The reference was built from this run: matching it against itself proves nothing.
            return {"queued": 0, "reason": "reference_source_run"}
    except (OSError, ValueError):
        return {"queued": 0, "reason": "reference_unavailable"}
    key = f"auto-reference:{run_id}"
    existing = db.scalar(select(AiAnalysisJob).where(AiAnalysisJob.idempotency_key == key))
    if existing:
        return {"queued": 0, "job_id": existing.id, "reason": "already_queued"}
    keys = [p["key"] for p in photos.run_photos() if p.get("run_id") == run_id]
    if not keys:
        return {"queued": 0, "reason": "no_photo"}
    job = AiAnalysisJob(id=str(uuid4()), idempotency_key=key, created_by_id=actor.id, mode="standard",
                        scope="photos", status="queued", total=len(keys), force=False,
                        selection={"scope": "photos", "run_id": run_id, "automatic": True, "photo_count": len(keys)})
    db.add(job)
    db.flush()
    now = utcnow()
    db.add_all([AiAnalysisTask(job_id=job.id, photo_key=k, mode="standard", status="queued", attempts=0,
                               next_attempt_at=now, error_code="", error="", from_cache=False) for k in keys])
    from ..services import audit
    audit(db, actor, "ai_reference_job_created", "ai_job", 0, f"{job.id} run={run_id} photos={len(keys)} automatic")
    db.flush()
    eng.wake()
    return {"queued": len(keys), "job_id": job.id}


def promote(db: Session, finding: AiFinding, actor: User) -> Anomaly:
    """Create the anomaly of a confirmed finding (idempotent: one anomaly per finding)."""
    if finding.anomaly_id:
        return db.get(Anomaly, finding.anomaly_id)
    result = finding.result
    photo = photos.resolve(result.photo_key)
    inspection = _inspection_for(db, photo, actor, result.provider)
    parts = [photo.get("building_ref"), photo.get("facade_ref") and f"façade {photo['facade_ref'].split('-')[-1]}",
             photo.get("floor_ref") and f"étage {photo['floor_ref'].split('-')[-1]}", finding.visual_location_fr]
    anomaly = Anomaly(
        inspection_id=inspection.id, title=f"{CLASS_LABELS_FR[finding.class_name]} — " + (
            "constat de référence validé" if result.provider == "reference" else "constat IA validé"),
        category=CATEGORY[finding.class_name],
        description=(f"{finding.description_fr}\n\nOrigine : " + (
                     f"correspondance avec la référence préannotée de simulation ({result.model}, point "
                     f"{(result.image_quality or {}).get('reference_match', {}).get('point_id')}) d’une photographie "
                     "du drone, validée par un administrateur. Ce n’est pas une détection IA en temps réel."
                     if result.provider == "reference" else
                     f"analyse IA post-vol ({result.provider}, modèle {result.model}, prompt "
                     f"{result.prompt_version}, mode {result.mode}) d’une photographie du drone, validée par un "
                     "administrateur.") + " Logement : attribution à confirmer."),
        severity="medium", location=" · ".join(p for p in parts if p)[:200], status="confirmed",
        zone_id=None, source="ai_reference" if result.provider == "reference" else "ai_groq",
        external_reference=f"ai_finding:{finding.id}",
        source_metadata={"finding_id": finding.id, "result_id": result.id, "photo_key": result.photo_key,
                         "image_sha256": result.image_sha256, "provider": result.provider, "model": result.model,
                         "prompt_version": result.prompt_version, "mode": result.mode,
                         "class_name": finding.class_name, "model_class_name": finding.original_class_name or finding.class_name,
                         "bbox": finding.bbox, "origin": finding.origin, "mission_id": photo["mission_id"],
                         "run_id": photo.get("run_id"), "building_ref": photo.get("building_ref"),
                         "facade_ref": photo.get("facade_ref"), "floor_ref": photo.get("floor_ref"),
                         "coverage_key": photo.get("coverage_key"), "attribution": "to_confirm",
                         "apartment_candidates": photo.get("apartment_candidates", []),
                         "localization": "2d_only", "reviewed_by_id": actor.id})
    db.add(anomaly)
    db.flush()
    _attach_photo(db, inspection, photo, result, actor)
    finding.anomaly_id = anomaly.id
    return anomaly


def _attach_photo(db: Session, inspection: Inspection, photo: dict, result: AiAnalysisResult, actor: User):
    """Copy the original photo once into the inspection (internal, the admin decides its use)."""
    exists = db.scalar(select(Attachment).where(Attachment.inspection_id == inspection.id,
                                                Attachment.source_metadata["image_sha256"].as_string() == result.image_sha256))
    if exists:
        return
    from uuid import uuid4
    data, _ = photos.read_bytes(photo)
    key = uuid4().hex + ".jpg"
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    (settings.storage_path / key).write_bytes(data)
    db.add(Attachment(inspection_id=inspection.id, uploader_id=actor.id, visibility="internal", filename=photo["name"],
                      storage_key=key, content_type="image/jpeg", size=len(data), phase="general",
                      include_in_report=False, source_metadata={"photo_key": result.photo_key,
                                                                 "image_sha256": result.image_sha256,
                                                                 "ai_result_id": result.id}))
