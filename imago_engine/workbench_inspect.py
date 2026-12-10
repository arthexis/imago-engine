"""Bounded Workbench inspection of an existing SQLite world.

No World constructor, migration, write transaction or arbitrary SQL.
This is an operator-side local interface, not a remote authorization layer.
"""
import json
import sqlite3
from pathlib import Path


def inspect_world(path, *, after=0, limit=50):
    if type(after) is not int or after < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("invalid inspection bounds")
    uri = Path(path).resolve(strict=True).as_uri() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)
    try:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        schema, revision = db.execute(
            "SELECT schema_version,revision FROM world_meta WHERE singleton=1").fetchone()
        from .migrations import CURRENT
        if schema != CURRENT:
            raise ValueError("unsupported inspection schema; no migration performed")
        rows = db.execute(
            "SELECT revision,changes FROM events WHERE revision>? ORDER BY revision LIMIT ?",
            (after, limit+1)).fetchall()
        return {"schema": 1, "world_schema": schema, "revision": revision,
                "entities": db.execute("SELECT count(*) FROM entities").fetchone()[0],
                "placements": db.execute("SELECT count(*) FROM spatial_placements").fetchone()[0],
                "frames": db.execute("SELECT count(*) FROM spatial_frames").fetchone()[0],
                "events": [{"revision": rev, "change_count": len(json.loads(changes))}
                           for rev, changes in rows[:limit]],
                "has_more": len(rows)>limit}
    finally:
        db.close()
