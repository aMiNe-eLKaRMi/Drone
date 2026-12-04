#!/usr/bin/env python3
"""Archive the duplicate « Run Saada importé » audit rows, then (optionally) purge them.

Origin: until 28 Nov 2026 the status polling re-imported finished runs and
wrote one audit row per poll (1 006 751 rows, 99.9 % of audit_logs). The bug
is fixed (simulator.py: an import that adds nothing writes no row).

Kept, never exported nor deleted:
  * every action other than « Run Saada importé »;
  * the first « Run Saada importé » row of each run;
  * every such row that recorded added captures or candidates (> 0).

Usage (DATABASE_URL in the environment, e.g. inside the api container):
  archive_audit_logs.py report
  archive_audit_logs.py export ARCHIVE.jsonl.gz        # writes ARCHIVE + ARCHIVE.manifest.json
  archive_audit_logs.py purge ARCHIVE.jsonl.gz --confirm-purge
  archive_audit_logs.py restore ARCHIVE.jsonl.gz       # undo a purge from its archive
The purge re-reads the archive, checks its SHA-256 and row count against the
manifest, deletes only ids listed in it that still match the selection, and
rolls back if the deleted count differs. Nothing is deleted without
--confirm-purge.
"""
import argparse
import gzip
import hashlib
import json
import os
import sys

import psycopg

SELECTION = """
WITH imports AS (
  SELECT id, detail, substring(detail from 'run=([^;]+)') AS run,
         coalesce(substring(detail from 'captures=([0-9]+)')::int, 0) AS captures,
         coalesce(substring(detail from 'candidates=([0-9]+)')::int, 0) AS candidates
  FROM audit_logs WHERE action = 'Run Saada importé'
), first AS (
  SELECT DISTINCT ON (run) id FROM imports ORDER BY run, id
)
SELECT i.id FROM imports i
WHERE NOT EXISTS (SELECT 1 FROM first f WHERE f.id = i.id) AND i.captures = 0 AND i.candidates = 0
"""


def connect():
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    return psycopg.connect(url)


def report(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM audit_logs"); total = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM audit_logs WHERE action='Run Saada importé'"); imports = cur.fetchone()[0]
        cur.execute(f"SELECT count(*) FROM ({SELECTION}) s"); duplicates = cur.fetchone()[0]
        cur.execute("SELECT pg_total_relation_size('audit_logs')"); size = cur.fetchone()[0]
    return dict(total=total, run_imports=imports, duplicates_to_archive=duplicates,
                kept=total - duplicates, audit_logs_bytes=size)


def export(conn, path):
    sha = hashlib.sha256(); count = 0; max_id = 0
    # 30 Nov 2026: a named cursor plans for fast first rows (cursor_tuple_fraction
    # 0.1); with NOT IN that re-ran the subquery per row (~0.5 s per 100 rows).
    with conn.cursor() as setup: setup.execute("SET cursor_tuple_fraction = 1.0")
    with conn.cursor(name="archive") as cur, gzip.open(path, "wt", encoding="utf-8") as out:
        cur.execute(f"SELECT a.id, a.actor_id, a.action, a.resource_type, a.resource_id, a.detail, a.created_at "
                    f"FROM audit_logs a WHERE a.id IN ({SELECTION}) ORDER BY a.id")
        for row in cur:
            line = json.dumps(dict(id=row[0], actor_id=row[1], action=row[2], resource_type=row[3],
                                   resource_id=row[4], detail=row[5], created_at=row[6].isoformat()),
                              ensure_ascii=False)
            out.write(line + "\n"); count += 1; max_id = max(max_id, row[0])
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""): sha.update(block)
    manifest = dict(archive=os.path.basename(path), sha256=sha.hexdigest(), rows=count, max_id=max_id,
                    selection="first row per run and rows with captures/candidates > 0 are kept")
    with open(path + ".manifest.json", "w") as f: json.dump(manifest, f, indent=2)
    return manifest


def purge(conn, path):
    manifest = json.load(open(path + ".manifest.json"))
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""): sha.update(block)
    if sha.hexdigest() != manifest["sha256"]:
        raise SystemExit("archive SHA-256 does not match its manifest; nothing deleted")
    ids = [json.loads(line)["id"] for line in gzip.open(path, "rt", encoding="utf-8")]
    if len(ids) != manifest["rows"]:
        raise SystemExit("archive row count does not match its manifest; nothing deleted")
    deleted = 0
    with conn.transaction():
        with conn.cursor() as cur:
            # Selection computed once (the per-batch re-evaluation took minutes
            # per 50 000 rows); a row is deleted only if it is BOTH in the
            # verified archive and still selected now.
            cur.execute(f"CREATE TEMP TABLE still_selected ON COMMIT DROP AS {SELECTION}")
            cur.execute("CREATE TEMP TABLE archived_ids (id integer PRIMARY KEY) ON COMMIT DROP")
            with cur.copy("COPY archived_ids (id) FROM STDIN") as copy:
                for row_id in ids:
                    copy.write_row((row_id,))
            cur.execute("DELETE FROM audit_logs a USING archived_ids x, still_selected s WHERE a.id = x.id AND a.id = s.id")
            deleted = cur.rowcount
            if deleted != len(ids):
                raise RuntimeError(f"deleted {deleted} rows, archive lists {len(ids)}: rolled back")
    return dict(deleted=deleted)


def restore(conn, path):
    """Re-insert archived rows (same ids); existing ids are left untouched."""
    inserted = 0
    with conn.transaction(), conn.cursor() as cur:
        for line in gzip.open(path, "rt", encoding="utf-8"):
            r = json.loads(line)
            cur.execute("INSERT INTO audit_logs (id, actor_id, action, resource_type, resource_id, detail, created_at) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING",
                        (r["id"], r["actor_id"], r["action"], r["resource_type"], r["resource_id"], r["detail"], r["created_at"]))
            inserted += cur.rowcount
    return dict(restored=inserted)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["report", "export", "purge", "restore"])
    p.add_argument("archive", nargs="?")
    p.add_argument("--confirm-purge", action="store_true")
    a = p.parse_args()
    with connect() as conn:
        if a.command == "report":
            print(json.dumps(report(conn), indent=2))
        elif a.command == "export":
            print(json.dumps(export(conn, a.archive), indent=2))
        elif a.command == "restore":
            print(json.dumps(restore(conn, a.archive), indent=2))
        else:
            if not a.confirm_purge:
                raise SystemExit("refused: purge needs --confirm-purge (and the user's authorisation for production)")
            print(json.dumps(purge(conn, a.archive), indent=2))


if __name__ == "__main__":
    sys.exit(main())
