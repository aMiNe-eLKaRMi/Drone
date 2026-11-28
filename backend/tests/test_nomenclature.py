"""Short building/apartment codes: generation, uniqueness, stable references."""
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.models import Apartment, Building, Residence
from app.nomenclature import building_label


def test_seeded_rows_have_codes_and_keep_references(client):
    with SessionLocal() as db:
        buildings = db.scalars(select(Building)).all()
        assert buildings and all(b.code for b in buildings)
        for residence_id in {b.residence_id for b in buildings}:
            codes = [b.code for b in buildings if b.residence_id == residence_id]
            assert len(codes) == len(set(codes))
        apartments = db.scalars(select(Apartment)).all()
        assert apartments and all(a.code for a in apartments)
        for a in apartments:
            assert a.code.startswith(a.building.code)          # A1 belongs to building A
            assert a.reference                                 # stable reference untouched


def test_new_building_and_apartments_get_next_codes(client):
    with SessionLocal() as db:
        residence = db.scalars(select(Residence)).first()
        taken = set(db.scalars(select(Building.code).where(Building.residence_id == residence.id)).all())
        building = Building(residence_id=residence.id, name="Nouveau bloc", description="", reference="TEST-NOMEN-B")
        db.add(building)
        db.flush()
        assert building.code and building.code not in taken
        first = Apartment(building_id=building.id, reference="TEST-NOMEN-B-1", floor=0, description="")
        second = Apartment(building_id=building.id, reference="TEST-NOMEN-B-2", floor=1, description="")
        db.add_all([second, first])
        db.flush()
        assert (first.code, second.code) == (f"{building.code}1", f"{building.code}2")
        db.rollback()


def test_building_name_with_letter_keeps_it_and_label_is_short(client):
    with SessionLocal() as db:
        residence = Residence(name="Résidence Codes Test", address="1 rue Test", description="")
        db.add(residence)
        db.flush()
        technical = Building(residence_id=residence.id, name="preview_B099", description="", reference="TEST-NOMEN-P")
        named = Building(residence_id=residence.id, name="Bâtiment C · Olivier", description="", reference="TEST-NOMEN-C")
        db.add_all([technical, named])
        db.flush()
        assert named.code == "C"
        assert technical.code == "A"
        assert building_label(technical) == "Bâtiment A"
        assert building_label(named) == "Bâtiment C · Olivier"
        db.rollback()


def test_duplicate_codes_are_rejected_by_the_database(client):
    with SessionLocal() as db:
        existing = db.scalars(select(Building)).first()
        db.add(Building(residence_id=existing.residence_id, name="Doublon code", description="",
                        reference="TEST-NOMEN-DUP", code=existing.code))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
        apartment = db.scalars(select(Apartment)).first()
        db.add(Apartment(building_id=apartment.building_id, reference="TEST-NOMEN-DUP-A", floor=0,
                         description="", code=apartment.code))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


def test_api_exposes_codes_and_short_building_names(client, auth):
    buildings = client.get("/api/buildings", headers=auth["admin"]).json()
    items = buildings["items"] if isinstance(buildings, dict) else buildings
    assert items and all(item.get("code") and item["label"].startswith("Bâtiment ") for item in items)
    apartments = client.get("/api/apartments", headers=auth["admin"]).json()
    items = apartments["items"] if isinstance(apartments, dict) else apartments
    assert items and all(item.get("code") and item["building_name"].startswith("Bâtiment ") for item in items)


def test_lists_follow_natural_order(client, auth):
    rows = client.get("/api/buildings?page_size=100", headers=auth["admin"]).json()["items"]
    for residence_id in {r["residence_id"] for r in rows}:
        codes = [r["code"] for r in rows if r["residence_id"] == residence_id]
        assert codes == sorted(codes, key=lambda c: (len(c), c))
    apartments = client.get("/api/apartments?page_size=100", headers=auth["admin"]).json()["items"]
    first_building = [a for a in apartments if a["building_id"] == apartments[0]["building_id"]]
    numbers = [int(a["code"][len(a["code"].rstrip("0123456789")):]) for a in first_building]
    assert numbers == sorted(numbers)


def test_moved_apartment_takes_new_building_code(client):
    with SessionLocal() as db:
        buildings = db.scalars(select(Building).order_by(Building.id)).all()
        source = buildings[0]
        target = next(b for b in buildings if b.residence_id == source.residence_id and b.id != source.id)
        apartment = db.scalars(select(Apartment).where(Apartment.building_id == source.id)).first()
        reference = apartment.reference
        apartment.building_id = target.id
        db.flush()
        assert apartment.code.startswith(target.code) and apartment.reference == reference
        db.rollback()


def test_saada_tree_has_codes_and_label_anchor(client, auth, tmp_path, monkeypatch):
    from tests.test_simulator import metadata_file
    metadata_file(tmp_path, monkeypatch)
    client.post("/api/saada/import", headers=auth["admin"])
    tree = client.get("/api/saada/tree", headers=auth["admin"]).json()
    first = tree["buildings"][0]
    assert first["label"].startswith("Bâtiment ") and first["apartments"][0]["code"] == first["code"] + "1"
    assert "center_odom" in first
