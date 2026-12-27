"""Frame-local Spirit contributions, authored through World.commit."""
from .geometry import Geometry
from .ontology import Invalid, identifier, string
from .patterns import ensure


def install(db):
    db.execute("""CREATE TABLE spirit_resonance_zone(
        pattern_id INTEGER NOT NULL REFERENCES spirit_pattern(pattern_id),
        id TEXT NOT NULL, source TEXT NOT NULL, quality TEXT NOT NULL,
        plane TEXT NOT NULL CHECK(plane='physical'),
        visibility TEXT NOT NULL CHECK(visibility IN ('hidden','public')),
        strength INTEGER NOT NULL CHECK(typeof(strength)='integer' AND strength BETWEEN 1 AND 1000),
        x0 INTEGER NOT NULL, y0 INTEGER NOT NULL, x1 INTEGER NOT NULL, y1 INTEGER NOT NULL,
        CHECK(x0<x1 AND y0<y1), PRIMARY KEY(pattern_id,id))""")
    db.execute("""INSERT INTO property_definition VALUES
        ('resonance','spirit','text',NULL,'aspect',1,'one'),
        ('resonance_zone','spirit','region','mm','spirit_resonance_zone',1,'many')""")


def apply(world, op, revision):
    frame = identifier(op.get("frame"))
    key = identifier(op.get("id"))
    Geometry(world).frame(frame)
    db = world.db
    pattern = ensure(db, frame, "spirit")
    where = " WHERE pattern_id=? AND id=?"
    args = (pattern, key)

    def current():
        row = db.execute("SELECT * FROM spirit_resonance_zone" + where, args).fetchone()
        return dict(row) if row else None

    before = current()
    if op["op"] == "spirit.zone.remove":
        if not before or set(op) != {"op", "frame", "id"}:
            raise Invalid("unknown resonance zone")
        db.execute("DELETE FROM spirit_resonance_zone" + where, args)
    else:
        if (set(op) != {"op", "frame", "id", "source", "quality", "visibility",
                        "plane", "strength", "rect_mm"}
                or not string(op["quality"]) or op["plane"] != "physical"
                or op["visibility"] not in ("hidden", "public")
                or type(op["strength"]) is not int or not 1 <= op["strength"] <= 1000):
            raise Invalid("invalid resonance zone")
        rect = op["rect_mm"]
        if (not isinstance(rect, list) or len(rect) != 4
                or not all(type(n) is int and abs(n) <= 10**9 for n in rect)
                or rect[0] >= rect[2] or rect[1] >= rect[3]):
            raise Invalid("invalid resonance region")
        if not before and db.execute(
                "SELECT count(*) FROM spirit_resonance_zone WHERE pattern_id=?",
                (pattern,)).fetchone()[0] >= 32:
            raise Invalid("too many zones")
        db.execute("""INSERT INTO spirit_resonance_zone VALUES(?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(pattern_id,id) DO UPDATE SET source=excluded.source,
            quality=excluded.quality, visibility=excluded.visibility, strength=excluded.strength,
            x0=excluded.x0,y0=excluded.y0,x1=excluded.x1,y1=excluded.y1""",
            (*args, identifier(op["source"]), op["quality"], op["plane"],
             op["visibility"], op["strength"], *rect))
    after = current()
    if after == before:
        return None
    world._touch(world.entity(frame), revision)
    return {"op": op["op"], "subjects": [frame], "before": before, "after": after}


def audible(db, frame, listener_mm):
    x, y, _ = listener_mm
    return db.execute("""SELECT z.quality, sum(z.strength)
        FROM subjects u JOIN spirit_resonance_zone z ON z.pattern_id=u.spirit
        WHERE u.subject_id=? AND z.visibility='public' AND z.plane='physical'
          AND z.x0<=? AND ?<z.x1 AND z.y0<=? AND ?<z.y1
        GROUP BY z.quality""", (frame, x, x, y, y))
