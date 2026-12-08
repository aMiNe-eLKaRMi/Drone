"""Run 'before', restart the isolated E2E stack, then run 'after'. No auth tokens are saved."""

import hashlib
import os
from io import BytesIO
import json
from pathlib import Path
import sys
import time
import tempfile
import uuid
import httpx
from PIL import Image

STATE = Path(tempfile.gettempdir()) / "residia-persistence-probe.json"


def main(mode):
    with httpx.Client(base_url="http://localhost:8081/api", timeout=10) as client:
        for attempt in range(30):
            try:
                if client.get("/health").is_success:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        login = client.post(
            "/auth/login",
            json={"email": "admin@residia.demo", "password": os.environ["DEMO_PASSWORD"]},  # from e2e.env, never hard-coded
        )
        login.raise_for_status()
        client.headers["Authorization"] = "Bearer " + login.json()["access_token"]

        def create(path, data):
            response = client.post(path, json=data)
            response.raise_for_status()
            return response.json()

        if mode == "before":
            residence = create(
                "/residences",
                {
                    "name": f"Sonde persistance {uuid.uuid4().hex[:8]}",
                    "address": "Adresse fictive pour test de persistance",
                },
            )
            building = create(
                "/buildings",
                {"name": "Bâtiment sonde", "residence_id": residence["id"]},
            )
            apartment = create(
                "/apartments",
                {
                    "reference": f"SONDE-{uuid.uuid4().hex[:8]}",
                    "building_id": building["id"],
                    "surface": 80,
                    "rooms": 3,
                },
            )
            image = BytesIO()
            Image.new("RGB", (20, 20), "green").save(image, format="PNG")
            response = client.post(
                "/attachments",
                data={"resource_type": "apartments", "resource_id": apartment["id"]},
                files={"file": ("sonde.png", image.getvalue(), "image/png")},
            )
            response.raise_for_status()
            attachment = response.json()
            content = client.get(f'/attachments/{attachment["id"]}')
            content.raise_for_status()
            STATE.write_text(
                json.dumps(
                    {
                        "residence": residence["id"],
                        "building": building["id"],
                        "apartment": apartment["id"],
                        "reference": apartment["reference"],
                        "attachment": attachment["id"],
                        "sha256": hashlib.sha256(content.content).hexdigest(),
                    }
                )
            )
            print(
                "Sonde créée : appartement et fichier enregistrés dans les volumes de test."
            )
        elif mode == "after":
            state = json.loads(STATE.read_text())
            apartment = client.get(f'/apartments/{state["apartment"]}')
            apartment.raise_for_status()
            assert apartment.json()["reference"] == state["reference"]
            content = client.get(f'/attachments/{state["attachment"]}')
            content.raise_for_status()
            assert hashlib.sha256(content.content).hexdigest() == state["sha256"]
            for path in (
                f'/attachments/{state["attachment"]}',
                f'/apartments/{state["apartment"]}',
                f'/buildings/{state["building"]}',
                f'/residences/{state["residence"]}',
            ):
                client.delete(path).raise_for_status()
            STATE.unlink()
            print(
                "Persistance après redémarrage : référence SQL et contenu du fichier identiques. Sonde supprimée."
            )
        else:
            raise SystemExit(
                "Usage : python scripts/verify_persistence.py before|after"
            )


if __name__ == "__main__":
    main(sys.argv[1])
