import logging
import threading
import traceback
from contextlib import asynccontextmanager
from uuid import uuid4
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from . import api, auth, files, business, simulator, run_map
from . import nomenclature  # noqa: F401 — registers automatic code assignment
from .config import settings
from .database import SessionLocal
from .metrics import setup_metrics
from .ai import router as ai_router
from .ai.service import engine as ai_engine, worker_enabled
from .hub import inspections as hub_inspections, interventions as hub_interventions, people as hub_people


def _hub_sync():
    """Group new sorties into business inspections and name their photos (idempotent)."""
    from .hub.sync import sync_all
    try:
        with SessionLocal() as db:
            stats = sync_all(db)
            db.commit()
        logging.getLogger(__name__).info("hub_sync %s", stats)
    except Exception:  # never blocks the API; the next start or import retries
        logging.getLogger(__name__).exception("hub_sync_failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # The worker runs only when the analysis is enabled and a key is present;
    # tests drive the engine synchronously instead.
    worker = worker_enabled()
    if worker:
        ai_engine().start()
    if settings.hub_sync_on_startup:
        threading.Thread(target=_hub_sync, name="hub-sync", daemon=True).start()
    yield
    if worker:
        ai_engine().stop()


app = FastAPI(
    lifespan=lifespan,
    title="Résidia — Gestion immobilière et maintenance",
    version="2.0.0",
    description="Inspections manuelles, suivi des biens et maintenance. Trois rôles et fichiers privés.",
    # The interactive schema lists every route: not published in production.
    docs_url=None if settings.environment == "production" else "/api/docs",
    openapi_url=None if settings.environment == "production" else "/api/openapi.json",
    redoc_url=None if settings.environment == "production" else "/api/redoc",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def headers_and_limits(request: Request, call_next):
    length = request.headers.get("content-length", "0")
    if length.isdigit() and int(length) > (settings.max_upload_mb + 1) * 1024 * 1024:
        return JSONResponse(
            {"detail": "La requête dépasse la taille autorisée."}, status_code=413
        )
    try:
        response = await call_next(request)
    except Exception as exc:
        reference = uuid4().hex[:12]
        route = getattr(request.scope.get("route"), "path", "unknown")
        # Log where it failed (stack frames: file, line, code) but never the
        # exception message, which may carry private report/notes content.
        frames = "".join(traceback.format_list(traceback.extract_tb(exc.__traceback__)[-12:]))
        logging.getLogger("residia.errors").error(
            "api_request_failed reference=%s method=%s route=%s type=%s\n%s",
            reference,
            request.method,
            route,
            type(exc).__name__,
            frames,
        )
        return JSONResponse(
            {"detail": f"Une erreur serveur est survenue. Référence : {reference}."},
            status_code=500,
        )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(IntegrityError)
async def integrity_error(request, exc):
    return JSONResponse(
        {
            "detail": "Cette référence existe déjà ou cette ressource est utilisée par d’autres données. Aucune modification n’a été enregistrée."
        },
        status_code=409,
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    fields = [
        ".".join(str(x) for x in error["loc"] if x != "body") for error in exc.errors()
    ]
    return JSONResponse(
        {
            "detail": "Vérifiez les champs indiqués : " + ", ".join(fields),
            "fields": fields,
        },
        status_code=422,
    )


@app.get("/api/public-config", tags=["Exploitation"])
def public_config():
    return {"demo": settings.demo_seed, "environment": settings.environment}


@app.get("/api/health", tags=["Exploitation"])
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok"}


app.include_router(auth.router, prefix="/api")
# Before the generic /{kind}/{ident}/… routes of the other routers.
app.include_router(ai_router.router, prefix="/api")
app.include_router(hub_inspections.router, prefix="/api")
app.include_router(hub_interventions.router, prefix="/api")
app.include_router(hub_people.router, prefix="/api")
app.include_router(files.router, prefix="/api")
app.include_router(business.router, prefix="/api")
app.include_router(simulator.router, prefix="/api")
app.include_router(run_map.router, prefix="/api")
app.include_router(api.router, prefix="/api")
setup_metrics(app)
