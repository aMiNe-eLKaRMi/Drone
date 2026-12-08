"""Business names of inspection photos and titles of business inspections.

* ``BA_A01_I001.jpg``: building A, apartment 01, photo 001 — only when the
  apartment is certain (exclusive attribution or administrator decision).
* ``BA_F01_E02_I001.jpg``: building A, facade 1, floor 2 — whenever the
  apartment is not certain. A photo is never tied to an apartment by default.
* ``BA_I001.jpg``: building A, location inside the building unknown.

The building letter is the display code of ``buildings.code`` (B01 → A …
B16 → P for Saada) and the apartment number is the position shown in the
application (``apartments.code`` A1 … A16 → A01 … A16). The physical file,
its SHA-256 and the reference keys are never renamed: the business name is a
separate column.
"""
from __future__ import annotations

import re



def _tail_number(value: str | None, prefix: str) -> int | None:
    """'SAADA-PREVIEW-42-B01-FAC4' -> 4 with prefix 'FAC'; None otherwise."""
    if not value:
        return None
    tail = str(value).rsplit("-", 1)[-1]
    if not tail.upper().startswith(prefix):
        return None
    digits = tail[len(prefix):]
    return int(digits) if digits.isdigit() else None


def building_token(building) -> str:
    code = (getattr(building, "code", None) or "").strip().upper()
    return f"B{code}" if code else f"B{getattr(building, 'id', 0):02d}"


def apartment_number(apartment) -> int | None:
    # Trailing digits of the code ("A13" → 13), read without a regex.
    code = getattr(apartment, "code", None) or ""
    digits = len(code) - len(code.rstrip("0123456789"))
    return int(code[-digits:]) if digits else None


def apartment_token(apartment) -> str:
    number = apartment_number(apartment)
    return f"A{number:02d}" if number is not None else f"A{getattr(apartment, 'id', 0):02d}"


def facade_code(facade_ref: str | None) -> str | None:
    number = _tail_number(facade_ref, "FAC")
    return f"F{number:02d}" if number is not None else None


def floor_code(floor_ref: str | None) -> str | None:
    number = _tail_number(floor_ref, "E")
    return f"E{number:02d}" if number is not None else None


def name_prefix(building, apartment=None, facade: str | None = None, floor: str | None = None) -> str:
    base = building_token(building)
    if apartment is not None:
        return f"{base}_{apartment_token(apartment)}"
    parts = [base] + [p for p in (facade, floor) if p]
    return "_".join(parts)


def photo_name(prefix: str, sequence: int) -> str:
    return f"{prefix}_I{sequence:03d}.jpg"


def sequence_of(name: str, prefix: str) -> int | None:
    match = re.fullmatch(re.escape(prefix) + r"_I(\d{3,})\.jpg", name or "")
    return int(match.group(1)) if match else None


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " & " + items[-1]


def inspection_title(scope: str, buildings: list, apartments: list, residence_name: str = "Résidence Saada",
                     total_buildings: int | None = None) -> str:
    """Title built from the real perimeter of the mission (never the 16 letters)."""
    prefix = "Inspection par drone — "
    if scope == "residence" or (total_buildings and len(buildings) >= total_buildings > 1 and not apartments):
        return prefix + residence_name
    if apartments:
        by_building: dict = {}
        for apartment in apartments:
            by_building.setdefault(apartment.building_id, []).append(apartment)
        order = sorted(by_building, key=lambda bid: next((b.code or "" for b in buildings if b.id == bid), ""))
        lookup = {b.id: b for b in buildings}
        if len(order) == 1:
            building = lookup.get(order[0])
            units = sorted(by_building[order[0]], key=lambda a: apartment_number(a) or 0)
            label = "appartement" if len(units) == 1 else "appartements"
            return f"{prefix}Bâtiment {getattr(building, 'code', '?')}, {label} {_join([apartment_token(a) for a in units])}"
        parts = []
        for bid in order:
            units = sorted(by_building[bid], key=lambda a: apartment_number(a) or 0)
            parts.append(f"Bâtiment {getattr(lookup.get(bid), 'code', '?')} ({', '.join(apartment_token(a) for a in units)})")
        return prefix + _join(parts)
    codes = sorted({b.code or "?" for b in buildings})
    if not codes:
        return prefix + residence_name
    if len(codes) == 1:
        return f"{prefix}Bâtiment {codes[0]}"
    return f"{prefix}Bâtiments {_join(codes)}"
