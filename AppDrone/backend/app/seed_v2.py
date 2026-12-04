"""Add V2 examples only to explicitly enabled demo installations, without resetting V1 records."""

from datetime import date, timedelta
from sqlalchemy import select
from .models import Building, Zone, Inspection, User, Intervention, Residence, now


def extend_demo(db):
    admin = db.scalar(select(User).where(User.email == "admin@residia.demo"))
    tech = db.scalar(select(User).where(User.email == "amine@residia.demo"))
    if not admin or not tech:
        return
    buildings = list(db.scalars(select(Building).order_by(Building.id)))
    if not buildings:
        return
    for b in buildings:
        if not b.reference:
            b.reference = f"BAT-{b.id:06d}"
    for kind, name in (
        ("facade", "Façade principale"),
        ("roof", "Toiture"),
        ("stairs", "Cage d’escalier"),
        ("parking", "Parking"),
        ("elevator", "Ascenseur"),
        ("technical", "Local technique"),
    ):
        reference = f"DEMO-ZONE-{kind.upper()}"
        if not db.scalar(select(Zone.id).where(Zone.reference == reference)):
            existing = db.scalar(
                select(Zone).where(
                    Zone.building_id == buildings[0].id, Zone.name == name
                )
            )
            if not existing:
                db.add(
                    Zone(
                        reference=reference,
                        building_id=buildings[0].id,
                        name=name,
                        kind=kind,
                        description="Zone fictive de démonstration.",
                    )
                )
    db.flush()
    reference = "INS-DEMO-TECH-V2"
    if not db.scalar(select(Inspection.id).where(Inspection.reference == reference)):
        zone = db.scalar(select(Zone).where(Zone.reference == "DEMO-ZONE-ROOF"))
        if zone:
            from .models import Apartment

            apartments = list(
                db.scalars(
                    select(Apartment).where(Apartment.building_id == buildings[0].id)
                )
            )
            db.add(
                Inspection(
                    reference=reference,
                    title="Visite de toiture à renseigner par le technicien",
                    building_id=buildings[0].id,
                    zone_id=zone.id,
                    target_type="common",
                    location=zone.name,
                    responsible_id=tech.id,
                    scheduled_date=date.today() + timedelta(days=1),
                    apartments=apartments,
                )
            )
