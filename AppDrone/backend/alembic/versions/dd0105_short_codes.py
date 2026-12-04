"""Short display codes for buildings and apartments.

Adds ``buildings.code`` (unique per residence) and ``apartments.code`` (unique per
building). Existing rows are filled deterministically; ids, names and the stable
``reference`` used by the simulator are left unchanged.
"""
import re
import string

import sqlalchemy as sa
from alembic import op

revision = "dd0105"
down_revision = "cc0104"
branch_labels = None
depends_on = None

_NAME_LETTER = re.compile(r"^\s*B[âa]timent\s+([A-Z]{1,2})\b", re.IGNORECASE)


def _letters():
    yield from string.ascii_uppercase
    for a in string.ascii_uppercase:
        for b in string.ascii_uppercase:
            yield a + b


def upgrade():
    op.add_column("buildings", sa.Column("code", sa.String(8), nullable=True))
    op.add_column("apartments", sa.Column("code", sa.String(12), nullable=True))
    bind = op.get_bind()
    buildings = bind.execute(sa.text(
        "select id, residence_id, name, reference from buildings order by residence_id, reference nulls last, id")).fetchall()
    by_residence = {}
    for row in buildings:
        by_residence.setdefault(row.residence_id, []).append(row)
    codes = {}
    for rows in by_residence.values():
        taken = set()
        # Names that already carry a letter keep it (« Bâtiment C · Olivier » → C).
        for row in rows:
            m = _NAME_LETTER.match(row.name or "")
            if m and m.group(1).upper() not in taken:
                codes[row.id] = m.group(1).upper()
                taken.add(codes[row.id])
        letters = (c for c in _letters() if c not in taken)
        for row in rows:
            if row.id not in codes:
                codes[row.id] = next(letters)
                taken.add(codes[row.id])
    for building_id, code in codes.items():
        bind.execute(sa.text("update buildings set code=:c where id=:i"), {"c": code, "i": building_id})
    apartments = bind.execute(sa.text(
        "select id, building_id, floor, reference from apartments order by building_id, floor, reference, id")).fetchall()
    counters = {}
    for row in apartments:
        counters[row.building_id] = counters.get(row.building_id, 0) + 1
        bind.execute(sa.text("update apartments set code=:c where id=:i"),
                     {"c": f"{codes[row.building_id]}{counters[row.building_id]}", "i": row.id})
    # Batch mode: plain ALTER on PostgreSQL, copy-and-move on SQLite (tests).
    with op.batch_alter_table("buildings") as batch:
        batch.create_unique_constraint("uq_buildings_residence_code", ["residence_id", "code"])
    with op.batch_alter_table("apartments") as batch:
        batch.create_unique_constraint("uq_apartments_building_code", ["building_id", "code"])


def downgrade():
    with op.batch_alter_table("apartments") as batch:
        batch.drop_constraint("uq_apartments_building_code", type_="unique")
        batch.drop_column("code")
    with op.batch_alter_table("buildings") as batch:
        batch.drop_constraint("uq_buildings_residence_code", type_="unique")
        batch.drop_column("code")
