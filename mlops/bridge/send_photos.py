"""Send the photos of a local flight to the inference service, on Azure or not.

The link is outgoing only: the simulator stays unreachable from the Internet, and
Azure never needs access to the local files. Results are written to a separate file;
the inspections of the application are not modified.

    python -m bridge.send_photos <run folder> --url https://... --out results.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ATTEMPTS = 4


def check_url(url: str) -> str:
    """Refuse to send the key or the photos without encryption over a network."""
    parts = urlsplit(url)
    local = parts.hostname in ("127.0.0.1", "localhost")
    if parts.scheme != "https" and not (parts.scheme == "http" and local):
        raise ValueError("HTTPS is required outside this machine")
    return url.rstrip("/")


def send(client: httpx.Client, photo: Path, pause: float) -> dict:
    """Send one photo, waiting longer after each temporary failure."""
    content = photo.read_bytes()
    for attempt in range(1, ATTEMPTS + 1):
        try:
            files = {"file": (photo.name, content, "image/jpeg")}
            response = client.post("/predict", files=files)
            if response.status_code < 500 and response.status_code != 429:
                response.raise_for_status()
                break
        except httpx.TransportError:
            if attempt == ATTEMPTS:
                raise
        if attempt == ATTEMPTS:
            response.raise_for_status()
            raise RuntimeError(f"{photo.name}: HTTP {response.status_code}")
        time.sleep(pause * 2**attempt)
    digest = hashlib.sha256(content).hexdigest()
    return {"photo": photo.name, "sha256": digest, **response.json()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="folder that holds inspection_frames/")
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=50, help="photos sent at most")
    parser.add_argument("--pause", type=float, default=0.5)
    args = parser.parse_args()
    photos = sorted((args.run / "inspection_frames").glob("*.jpg"))[: args.limit]
    if not photos:
        sys.exit(f"No photo in {args.run}/inspection_frames")
    headers = {"X-API-Key": os.environ["INFERENCE_API_KEY"]}
    with httpx.Client(
        base_url=check_url(args.url), headers=headers, timeout=60
    ) as client:
        results = [send(client, photo, args.pause) for photo in photos]
    report = {"run": args.run.name, "photos": len(results), "results": results}
    args.out.write_text(json.dumps(report, indent=2))
    found = sum(len(item["detections"]) for item in results)
    version = results[0]["model_version"]
    print(f"{len(results)} photos, {found} detections, model {version}")


if __name__ == "__main__":
    main()
