"""Directed Space links. Authored through World.commit only."""
from .patterns import ensure
from .ontology import Invalid, identifier


def install(db):
    db.execute("""CREATE TABLE space_sympathy(
        id TEXT PRIMARY KEY NOT NULL,
        pattern_id INTEGER NOT NULL REFERENCES space_pattern(pattern_id),
        target TEXT NOT NULL REFERENCES subjects(subject_id),
        kind TEXT NOT NULL CHECK(kind IN ('contact','association')),
        strength INTEGER NOT NULL CHECK(typeof(strength)='integer' AND strength BETWEEN 1 AND 1000),
        visibility TEXT NOT NULL CHECK(visibility IN ('hidden','reviewed')),
        provenance TEXT NOT NULL,
        start_revision INTEGER NOT NULL REFERENCES events(revision) DEFERRABLE INITIALLY DEFERRED,
        end_revision INTEGER REFERENCES events(revision) DEFERRABLE INITIALLY DEFERRED,
        CHECK(end_revision IS NULL OR end_revision>start_revision))""")
    db.execute("""CREATE UNIQUE INDEX sympathy_active ON space_sympathy(pattern_id,target,kind)
                  WHERE end_revision IS NULL""")
    db.execute("CREATE INDEX sympathy_incoming ON space_sympathy(target,pattern_id)")


def apply(world, op, revision):
    db = world.db
    key = identifier(op.get("id"))
    before = None
    if op["op"] == "space.sympathy.add":
        if (set(op) != {"op", "id", "source", "target", "kind", "strength", "visibility", "provenance"}
                or op["kind"] not in ("contact", "association")
                or op["visibility"] not in ("reviewed", "hidden")
                or type(op["strength"]) is not int or not 1 <= op["strength"] <= 1000):
            raise Invalid("invalid sympathy")
        source, target = identifier(op["source"]), identifier(op["target"])
        if source == target:
            raise Invalid("self link")
        world.entity(source)
        world.entity(target)
        result = db.execute("""INSERT INTO space_sympathy VALUES(?,?,?,?,?,?,?,?,NULL)
                               ON CONFLICT DO NOTHING""",
                            (key, ensure(db, source, "space"), target, op["kind"], op["strength"], op["visibility"],
                             identifier(op["provenance"]), revision))
        if not result.rowcount:
            raise Invalid("duplicate sympathy")
    else:
        row = db.execute("SELECT * FROM space_sympathy WHERE id=?", (key,)).fetchone()
        if (set(op) != {"op", "id"} or not row or row["end_revision"] is not None
                or row["start_revision"] >= revision):
            raise Invalid("inactive sympathy")
        before = dict(row)
        source = db.execute("SELECT subject_id FROM subjects WHERE space=?", (row["pattern_id"],)).fetchone()[0]
        target = row["target"]
        db.execute("UPDATE space_sympathy SET end_revision=? WHERE id=?", (revision, key))
    after = dict(db.execute("SELECT * FROM space_sympathy WHERE id=?", (key,)).fetchone())
    return {"op": op["op"], "subjects": [source, target], "before": before, "after": after}
