"""Bounded read-only Workbench snapshots; no constructors, migrations or writes.

World and optional representation library are operator-selected existing files.
Library metadata is a separate read snapshot, never claimed atomic with world.
"""
import json
import sqlite3
from pathlib import Path

VIEWS = ("summary", "entities", "frames", "placements", "portals", "clock", "ledger", "assets")
MAX_ROW_BYTES = 16384
MAX_OFFSET = 100000
MAX_REVISION = 2**63-1


class InvalidInspection(ValueError):
    """Caller-supplied inspection parameters are invalid."""


class StaleInspection(ValueError):
    """The expected world revision no longer matches the read snapshot."""


def open_readonly(path):
    uri = Path(path).resolve(strict=True).as_uri() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)
    try:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        db.row_factory = sqlite3.Row
        return db
    except Exception:
        db.close()
        raise


def page(db, sql, params, limit, offset, *, decode=()):
    rows = db.execute(sql + " LIMIT ? OFFSET ?", (*params, limit+1, offset)).fetchall()
    result = []
    for row in rows[:limit]:
        item = dict(row)
        for field in decode:
            value = item[field]
            # Large payloads are marked, not silently truncated into invalid JSON.
            item[field] = json.loads(value) if value is not None else None
        if len(json.dumps(item, ensure_ascii=True).encode()) > MAX_ROW_BYTES:
            raise ValueError("inspection row exceeds budget")
        result.append(item)
    return {"items": result, "has_more": len(rows)>limit,
            "next_offset": offset+len(result) if len(rows)>limit else None}


def inspect_world(path, *, after=0, limit=50, view="summary", offset=0,
                  revision=None, library=None):
    if (type(after) is not int or not 0 <= after <= MAX_REVISION or
            type(limit) is not int or not 1 <= limit <= 100 or
            type(offset) is not int or not 0 <= offset <= MAX_OFFSET or
            type(view) is not str or view not in VIEWS or
            (revision is not None and (type(revision) is not int or not 0 <= revision <= MAX_REVISION))):
        raise InvalidInspection("invalid inspection bounds")
    if (view in ("summary", "clock", "ledger") and offset != 0 or
            view not in ("summary", "ledger") and after != 0):
        raise InvalidInspection("unsupported pagination for view")
    db = open_readonly(path)
    try:
        schema, actual = db.execute(
            "SELECT schema_version,revision FROM world_meta WHERE singleton=1").fetchone()
        from .migrations import CURRENT
        if schema != CURRENT:
            raise ValueError("unsupported inspection schema; no migration performed")
        if revision is not None and revision != actual:
            raise StaleInspection("world revision changed; restart inspection")
        common = {"schema": 1, "world_schema": schema, "revision": actual}
        if view == "summary":
            rows = db.execute(
                "SELECT revision,changes FROM events WHERE revision>? ORDER BY revision LIMIT ?",
                (after, limit+1)).fetchall()
            return {**common,
                    "entities": db.execute("SELECT count(*) FROM entities").fetchone()[0],
                    "placements": db.execute("SELECT count(*) FROM spatial_placements").fetchone()[0],
                    "frames": db.execute("SELECT count(*) FROM spatial_frames").fetchone()[0],
                    "events": [{"revision": rev, "change_count": len(json.loads(changes))}
                               for rev, changes in rows[:limit]],
                    "has_more": len(rows)>limit}
        common["view"] = view
        if view == "entities":
            # Full entity bodies may be large or contain private author notes;
            # list semantic identity, kind, pattern and ledger revision only.
            return {**common, **page(db, """SELECT id,
              json_extract(body,'$.kind') AS kind,
              json_extract(body,'$.pattern') AS pattern,
              json_extract(body,'$.aspects.time.properties.modified_revision.value') AS modified_revision
              FROM entities ORDER BY id""", (), limit, offset)}
        if view == "frames":
            fields = ("lower_mm", "upper_mm", "translation_mm", "grid_origin_mm", "tile_mm")
            return {**common, "unit": "mm", **page(db,
                "SELECT id,realm,parent,lower_mm,upper_mm,translation_mm,yaw,grid_origin_mm,tile_mm,provenance FROM spatial_frames ORDER BY id",
                (), limit, offset, decode=fields)}
        if view == "placements":
            return {**common, "unit": "mm", **page(db,
                "SELECT entity,frame,plane,layer,position_mm,dimensions_mm,yaw,solid,provenance FROM spatial_placements ORDER BY entity",
                (), limit, offset, decode=("position_mm","dimensions_mm"))}
        if view == "portals":
            fields = ("source_lower","source_upper","target_lower","target_upper","source_anchor","target_anchor")
            return {**common, "unit": "mm", **page(db,
                "SELECT entity,source,target,plane,source_lower,source_upper,target_lower,target_upper,source_anchor,target_anchor,yaw_delta,bidirectional,provenance FROM spatial_portals ORDER BY entity",
                (), limit, offset, decode=fields)}
        if view == "clock":
            minute = db.execute("SELECT minute FROM simulation_clock WHERE singleton=1").fetchone()[0]
            visit = db.execute("SELECT year,phase,changed_minute FROM period_visit WHERE singleton=1").fetchone()
            return {**common, "minute": minute, "visit": dict(visit) if visit else None}
        if view == "ledger":
            # No raw operation bodies, actors, request identifiers or credentials.
            rows = db.execute("SELECT revision,changes FROM events WHERE revision>? ORDER BY revision LIMIT ?", (after,limit+1)).fetchall()
            items = [{"revision":r["revision"],"operations":[c.get("op") for c in json.loads(r["changes"])]} for r in rows[:limit]]
            return {**common,"items":items,"has_more":len(rows)>limit,
                    "next_after":items[-1]["revision"] if len(rows)>limit else None}
        if library is None:
            return {**common,"library_configured":False,"items":[],"has_more":False,"next_offset":None}
        lib = open_readonly(library)
        try:
            # No asset bytes or filesystem paths; library has no world revision.
            return {**common,"library_configured":True,"library_snapshot":"independent",
                    **page(lib, """SELECT v.pattern,v.signature,v.role,v.style,v.hash,
                       length(a.data) AS bytes,v.provenance,v.license
                       FROM variants v JOIN assets a ON a.hash=v.hash
                       ORDER BY v.pattern,v.signature,v.role,v.style""",
                       (),limit,offset,decode=("signature",))}
        finally:
            lib.close()
    finally:
        db.close()
