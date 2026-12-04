from pathlib import Path

import pytest
from sqlalchemy import select, func
from app.config import settings
from app.database import SessionLocal
from app.models import Apartment, Building, Zone

# Outside Docker the /simulator mount does not exist: use the simulator
# repository next to AppDrone (the same file the container mounts).
SIBLING = (Path(__file__).resolve().parents[3] / "Autonomous-Drone-Inspection/gazebo_simulation/worlds/"
           "environments/residence_saada.metadata.json")


def test_import_real_saada_metadata(client, auth, monkeypatch):
    if not Path(settings.simulator_metadata_path).is_file():
        if not SIBLING.is_file():
            pytest.skip("Saada metadata not available in this environment")
        monkeypatch.setattr(settings, "simulator_metadata_path", SIBLING)
    result=client.post("/api/saada/import",headers=auth["admin"])
    assert result.status_code==200,result.text
    body=result.json()
    assert body["reference"]=="SAADA-PREVIEW-42"
    assert (body["buildings"],body["floors"],body["facades"],body["apartments"])==(16,56,64,224)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Building).where(Building.reference.like("SAADA-PREVIEW-42-%")))==16
        assert db.scalar(select(func.count()).select_from(Apartment).where(Apartment.reference.like("SAADA-PREVIEW-42-%")))==224
        assert db.scalar(select(func.count()).select_from(Zone).where(Zone.reference.like("SAADA-PREVIEW-42-%")))==120
