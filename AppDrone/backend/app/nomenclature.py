"""Short display codes for buildings (A, B, …) and apartments (A1, A2, …).

Codes are a display layer only. Internal ids and the stable ``reference``
(shared with the simulator: plans, checkpoints, photos, missions) never change.

* A building code is unique within its residence. An existing name that already
  starts with « Bâtiment X » keeps X; otherwise the next free letter is used, in
  reference order.
* An apartment code is the building code followed by its position in the
  building: ordered by floor, then by reference (Saada B01-E00-A01 → A1,
  …, B01-E03-A04 → A16; demo A-101 → A1).
"""
from __future__ import annotations

import re
import string

from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session

from .models import Apartment, Building, Residence

_NAME_LETTER = re.compile(r"^\s*B[âa]timent\s+([A-Z]{1,2})\b", re.IGNORECASE)


def letter_sequence():
    """A … Z, then AA … ZZ."""
    letters = string.ascii_uppercase
    yield from letters
    for first in letters:
        for second in letters:
            yield first + second


def name_letter(name: str | None) -> str | None:
    match = _NAME_LETTER.match(name or "")
    return match.group(1).upper() if match else None


def building_label(building: Building) -> str:
    """« Bâtiment A », plus a meaningful name suffix (« Bâtiment A · Jasmin »)."""
    if not building.code:
        return building.name
    base = f"Bâtiment {building.code}"
    rest = re.sub(r"^\s*B[âa]timent\s+[A-Z]{1,2}\s*[·\-–:]?\s*", "", building.name or "", flags=re.IGNORECASE)
    if not rest or rest.lower().startswith("preview_") or rest == building.code:
        return base
    return f"{base} · {rest}"


def next_building_code(taken: set[str], preferred: str | None = None) -> str:
    if preferred and preferred not in taken:
        return preferred
    return next(code for code in letter_sequence() if code not in taken)


def apartment_sort_key(apartment: Apartment):
    return (apartment.floor if apartment.floor is not None else 0, apartment.reference or "", apartment.id or 0)


def _lock(session: Session, model, row_id):
    """Serialise code assignment per parent (row lock until commit).

    Without it, concurrent creations in one building read the same highest code
    and all but one fail on the unique constraint (seen: 5 of 8 requests → 409).
    No-op on SQLite (tests), which has no row locks.
    """
    if row_id is not None and session.get_bind().dialect.name == "postgresql":
        session.execute(select(model.id).where(model.id == row_id).with_for_update())


def _same(id_a, obj_a, id_b, obj_b):
    """Same parent, comparing ids when known and objects otherwise (unflushed)."""
    if id_a is not None and id_b is not None:
        return id_a == id_b
    return obj_a is not None and obj_a is obj_b


def assign_codes(session: Session, buildings=(), apartments=()):
    """Give codes to new buildings/apartments that have none (idempotent)."""
    for building in buildings:
        if building.code:
            continue
        residence_id = building.residence_id or getattr(building.residence, "id", None)
        _lock(session, Residence, residence_id)
        taken = set(session.scalars(select(Building.code).where(
            Building.residence_id == residence_id, Building.code.is_not(None))).all()) if residence_id else set()
        taken |= {b.code for b in session.new if isinstance(b, Building) and b is not building and b.code
                  and _same(b.residence_id, b.residence, building.residence_id, building.residence)}
        building.code = next_building_code(taken, name_letter(building.name))
    for apartment in apartments:
        if apartment.code:
            continue
        building = apartment.building or session.get(Building, apartment.building_id)
        if building is None:
            continue
        if not building.code:
            assign_codes(session, buildings=[building])
        prefix = building.code
        _lock(session, Building, building.id)
        used = set(session.scalars(select(Apartment.code).where(
            Apartment.building_id == building.id, Apartment.code.is_not(None))).all()) if building.id else set()
        used |= {a.code for a in session.new if isinstance(a, Apartment) and a is not apartment and a.code
                 and _same(a.building_id, a.building, apartment.building_id, building)}
        numbers = [int(c[len(prefix):]) for c in used if c.startswith(prefix) and c[len(prefix):].isdigit()]
        apartment.code = f"{prefix}{(max(numbers) if numbers else 0) + 1}"


@event.listens_for(Session, "before_flush")
def _codes_before_flush(session, flush_context, instances):
    # session.new is unordered: sort so letters/numbers follow the references.
    buildings = sorted((o for o in session.new if isinstance(o, Building)),
                       key=lambda b: (b.residence_id or 0, b.reference or "", b.name or ""))
    moved = []
    for obj in session.dirty:
        # An apartment moved to another building gets that building's next code.
        if isinstance(obj, Apartment) and inspect(obj).attrs.building_id.history.has_changes():
            obj.code = None
            obj.building = None if obj.building_id is None else session.get(Building, obj.building_id)
            moved.append(obj)
    apartments = sorted([o for o in session.new if isinstance(o, Apartment)] + moved,
                        key=lambda a: (a.building_id or 0, *apartment_sort_key(a)[:2]))
    if buildings or apartments:
        assign_codes(session, buildings=buildings, apartments=apartments)
