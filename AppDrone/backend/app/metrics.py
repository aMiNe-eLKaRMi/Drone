"""Prometheus metrics of the API.

``/metrics`` lives outside ``/api``, so Nginx never publishes it, and it answers 404
until METRICS_TOKEN is set. Labels use route templates, never identifiers.
"""

import secrets

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from prometheus_fastapi_instrumentator import Instrumentator
from prometheus_fastapi_instrumentator import metrics as http_metrics

from .config import settings

LATENCY_BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.75, 1, 2.5, 5, 10, 30)


def setup_metrics(app: FastAPI) -> None:
    """Measure every route and expose the protected endpoint."""
    Instrumentator(
        should_group_status_codes=False, excluded_handlers=["^/metrics$"]
    ).add(http_metrics.default(latency_lowr_buckets=LATENCY_BUCKETS)).instrument(app)

    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request) -> Response:
        expected = settings.metrics_token.get_secret_value()
        if not expected:
            raise HTTPException(404)
        given = request.headers.get("authorization", "")
        if not secrets.compare_digest(given.encode(), f"Bearer {expected}".encode()):
            raise HTTPException(401)
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
