"""Operator and explicitly granted Matter Fraying pilot. Cost is a per-cast change limit."""
from .ontology import Invalid
from .world import Conflict

SCALE = 1_000_000


def install(db):
    db.execute("""INSERT INTO property_capability VALUES(
        'integrity','matter','door','fraying','directed_scalar','operator')""")
    db.execute("""CREATE TABLE matter_fraying(
        revision INTEGER PRIMARY KEY REFERENCES events(revision),
        pattern_id INTEGER NOT NULL REFERENCES matter_pattern(pattern_id),
        preview TEXT UNIQUE NOT NULL, template TEXT NOT NULL,
        before_units INTEGER NOT NULL CHECK(before_units BETWEEN 1 AND 1000000),
        after_units INTEGER NOT NULL CHECK(after_units BETWEEN 0 AND before_units-1),
        cost INTEGER NOT NULL CHECK(cost=before_units-after_units),
        ceiling INTEGER NOT NULL CHECK(ceiling BETWEEN cost AND 1000000))""")
    db.execute("CREATE INDEX fraying_pattern ON matter_fraying(pattern_id,revision)")


DELTA = """
SELECT u.matter AS pattern_id, CAST(round(m.integrity*1000000) AS INTEGER) AS before_units,
       :units AS after_units
FROM subjects u JOIN matter_property m ON m.pattern_id=u.matter
JOIN entities e ON e.id=u.subject_id
JOIN property_definition d ON d.owner=:arc AND d.property='integrity'
JOIN property_capability c ON c.property=d.property AND c.arcanum=d.owner
JOIN world_meta w ON w.singleton=1
WHERE u.subject_id=:subject AND w.revision=:revision
 AND d.version=1 AND d.cardinality='one' AND d.value_type='number' AND d.unit='normalized'
 AND c.practice=:practice AND c.capability=:capability AND c.visibility=:visibility
 AND c.target_kind=json_extract(e.body,'$.kind') AND c.target_kind='door'
 AND m.integrity_state='known' AND m.integrity BETWEEN 0 AND 1
 AND m.integrity=round(m.integrity,6)
 AND :units BETWEEN 0 AND round(m.integrity*1000000)
"""


def plan(db, imago, *, player=False):
    cls = imago.classification
    proposed = imago.arguments["value"]
    if (cls.principal, cls.practice, cls.supporting, imago.capability) != (
            "matter", "fraying", (), "directed_scalar"):
        raise Invalid("unreviewed Fraying classification")
    units = round(proposed * SCALE)
    if units / SCALE != proposed:
        raise Invalid("integrity exceeds six decimal places")
    row = db.execute(DELTA, dict(arc=cls.principal, practice=cls.practice,
        capability="player_fraying" if player else imago.capability,
        visibility="visible_grant" if player else "operator", subject=imago.subject, units=units,
        revision=imago.expected_world_revision)).fetchone()
    if row is None:
        raise Invalid("unavailable Matter Fraying delta")
    return dict(row, template="matter.fraying.integrity.v1",
                cost=row["before_units"] - row["after_units"])


def authorize(delta, ceiling):
    if type(ceiling) is not int or not delta["cost"] <= ceiling <= SCALE:
        raise Invalid("Fraying exceeds authorized change budget")


def record(db, revision, preview, delta, ceiling):
    db.execute("""INSERT INTO matter_fraying
        VALUES(:revision,:pattern_id,:preview,:template,:before_units,:after_units,:cost,:ceiling)""",
        dict(delta, revision=revision, preview=preview, ceiling=ceiling))
    return receipt(db, revision, preview, delta)


def receipt(db, revision, preview, delta):
    row = db.execute("SELECT * FROM matter_fraying WHERE revision=? AND preview=?",
                     (revision, preview)).fetchone()
    if not row or any(row[k] != v for k, v in delta.items()):
        raise Conflict("Fraying receipt mismatch")
    return dict(row)
