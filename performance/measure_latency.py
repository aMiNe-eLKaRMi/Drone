"""Latency of a deployed service: one client, one request at a time.

This is not a load test: the free Azure plan has one shared core. The time is split
between the model (reported by the service) and the complete request, which also
contains the upload of the photo.

    INFERENCE_API_KEY=... python performance/measure_latency.py https://... 40
"""

from __future__ import annotations

import http.client
import json
import math
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

PHOTO = Path(__file__).parent / "data" / "facade.jpg"
BOUNDARY = "residia-latency"


def summary(times: list[float]) -> dict:
    """Mean and P95, computed like check_results.py."""
    ordered = sorted(times)
    return {
        "mean_ms": round(sum(ordered) / len(ordered), 1),
        "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 1),
    }


def measure(url: str, count: int, key: str, photo: Path = PHOTO) -> dict:
    """Send the same photo again and again on one connection."""
    parts = urlsplit(url)
    secure = parts.scheme == "https"
    if not secure and parts.hostname not in ("127.0.0.1", "localhost"):
        raise ValueError("HTTPS is required outside this machine")
    factory = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    connection = factory(parts.netloc, timeout=90)
    body = (
        f"--{BOUNDARY}\r\nContent-Disposition: form-data; "
        f'name="file"; filename="{photo.name}"\r\n'
        "Content-Type: image/jpeg\r\n\r\n"
    ).encode()
    body += photo.read_bytes() + f"\r\n--{BOUNDARY}--\r\n".encode()
    headers = {
        "X-API-Key": key,
        "Content-Type": f"multipart/form-data; boundary={BOUNDARY}",
    }
    requests, models = [], []
    for index in range(count + 2):  # the first two open the connection
        started = time.perf_counter()
        connection.request("POST", "/predict", body, headers)
        response = connection.getresponse()
        content = response.read()
        elapsed = (time.perf_counter() - started) * 1000
        if response.status != 200:
            raise RuntimeError(f"/predict answers {response.status}")
        if index >= 2:
            requests.append(elapsed)
            models.append(json.loads(content)["inference_ms"])
    connection.close()
    return {"requests": count, "request": summary(requests), "model": summary(models)}


if __name__ == "__main__":
    print(
        json.dumps(
            measure(sys.argv[1], int(sys.argv[2]), os.environ["INFERENCE_API_KEY"])
        )
    )
