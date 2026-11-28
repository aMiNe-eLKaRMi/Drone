from sqlalchemy import select, func
from app.database import SessionLocal
from app.models import Apartment, Building, Zone


def test_import_real_saada_metadata(client, auth):
    result=client.post("/api/saada/import",headers=auth["admin"])
    assert result.status_code==200,result.text
    body=result.json()
    assert body["reference"]=="SAADA-PREVIEW-42"
    assert (body["buildings"],body["floors"],body["facades"],body["apartments"])==(16,56,64,224)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Building).where(Building.reference.like("SAADA-PREVIEW-42-%")))==16
        assert db.scalar(select(func.count()).select_from(Apartment).where(Apartment.reference.like("SAADA-PREVIEW-42-%")))==224
        assert db.scalar(select(func.count()).select_from(Zone).where(Zone.reference.like("SAADA-PREVIEW-42-%")))==120
