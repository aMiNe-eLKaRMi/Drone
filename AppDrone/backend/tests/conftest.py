import os
from pathlib import Path
import tempfile

import pytest

TEST_DIR = Path(tempfile.mkdtemp(prefix="residia-tests-"))
test_url = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{TEST_DIR / 'test.db'}")
if (
    not test_url.startswith("sqlite")
    and "residia_test" not in test_url.rsplit("/", 1)[-1]
):
    raise RuntimeError(
        "TEST_DATABASE_URL doit cibler une base dédiée nommée residia_test."
    )
os.environ.update(
    DATABASE_URL=test_url,
    STORAGE_PATH=str(TEST_DIR / "uploads"),
    ENVIRONMENT="development",
    DEMO_SEED="true",
    SECRET_KEY="test-only-key-do-not-use-in-production-123456",
    HUB_SYNC_ON_STARTUP="false",
)
# Existing tests drive the analysis engine synchronously with a fake provider;
# the reference provider has its own tests (test_reference_provider.py).
os.environ.setdefault("AI_PROVIDER", "groq")

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Apartment, Inspection, Intervention, Report, Ticket, User, Zone
from app.seed import seed


@pytest.fixture(scope="session", autouse=True)
def migrations():
    command.upgrade(Config("alembic.ini"), "head")
    yield
    engine.dispose()


@pytest.fixture()
def client(migrations):
    with engine.connect() as connection:
        if engine.dialect.name == "postgresql":
            names = ", ".join(
                engine.dialect.identifier_preparer.quote(t.name)
                for t in Base.metadata.sorted_tables
            )
            connection.execute(
                text("TRUNCATE TABLE " + names + " RESTART IDENTITY CASCADE")
            )
            connection.commit()
        else:
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
            for table in reversed(Base.metadata.sorted_tables):
                connection.execute(delete(table))
            connection.commit()
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.commit()
    with SessionLocal() as db:
        seed(db)
    with TestClient(app) as http:
        yield http


@pytest.fixture()
def auth(client):
    result = {}
    for key, email in (
        ("admin", "admin"),
        ("client", "yasmine"),
        ("other", "mehdi"),
        ("tech", "amine"),
        ("other_tech", "nora"),
    ):
        response = client.post(
            "/api/auth/login",
            json={"email": f"{email}@residia.demo", "password": "DemoResidia2026!"},
        )
        assert response.status_code == 200, response.text
        result[key] = {"Authorization": "Bearer " + response.json()["access_token"]}
    return result


@pytest.fixture()
def ids(client):
    with SessionLocal() as db:
        result = {
            "apt": {a.reference: a.id for a in db.scalars(select(Apartment))},
            "user": {u.email.split("@")[0]: u.id for u in db.scalars(select(User))},
            "inspection": {i.reference: i.id for i in db.scalars(select(Inspection))},
            "intervention": {
                i.reference: i.id for i in db.scalars(select(Intervention))
            },
        }
        result["report"] = db.scalar(
            select(Report.id)
            .join(Inspection)
            .where(Inspection.reference == "INS-2026-0001")
        )
        result["ticket"] = db.scalar(
            select(Ticket.id).where(Ticket.title == "Fuite sous l’évier de la cuisine")
        )
        result["building"] = db.get(Apartment, result["apt"]["A-101"]).building_id
        result["zone"] = db.scalar(
            select(Zone.id).where(Zone.building_id == result["building"])
        )
        return result


def create_legacy_intervention(payload: dict) -> dict:
    """Pre-gg0108 intervention (ticket, reopen…): the API no longer creates
    independent interventions, but the legacy workflows still apply to them."""
    from fastapi.encoders import jsonable_encoder
    from app import schemas as S
    from app.api import save_intervention
    with SessionLocal() as db:
        actor = db.scalar(select(User).where(User.role == "admin"))
        return jsonable_encoder(save_intervention(db, actor, S.InterventionInput(**payload)))
