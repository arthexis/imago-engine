"""Reviewed SQL target for operator rehearsals of perspective-bound Knowing."""
import json
import re

from .ontology import Invalid, Classification

# Property, owner, type, unit, canonical source. Reserved definitions have
# neither storage bindings nor permissions until their semantics are reviewed.
DEFINITIONS = (
    ("name", "space", "text", None, "profile"),
    ("relationship", "space", "edge", None, "relations"),
    ("sympathy", "space", "edge", None, "space_sympathy"),
    ("traversable", "space", "boolean", None, "aspect"),
    ("dimensions", "space", "vector3", "m", "aspect"),
    ("material", "matter", "text", None, "aspect"),
    ("mass", "matter", "number", "kg", "aspect"),
    ("integrity", "matter", "number", "normalized", "aspect"),
    ("velocity", "forces", "vector3", "engine-local", "aspect"),
    ("temperature", "forces", "number", None, "reserved"),
    ("physical_energy", "forces", "number", None, "reserved"),
)
# Explicit operation grants. Describing a property grants no access.
GRANTS = (
    ("traversable", "space", "door"),
    ("dimensions", "space", "door"),
    ("material", "matter", "door"),
    ("mass", "matter", "book"),
    ("velocity", "forces", "door"),
)


def install(db):
    from .sympathy import install as install_links
    from .patterns import install as install_patterns
    install_patterns(db)
    install_links(db)
    db.execute("""CREATE TABLE property_definition(
        property TEXT PRIMARY KEY, owner TEXT NOT NULL, value_type TEXT NOT NULL,
        unit TEXT, source TEXT NOT NULL, version INTEGER NOT NULL CHECK(version=1),
        cardinality TEXT NOT NULL CHECK(cardinality IN ('one','many')))""")
    db.executemany("INSERT INTO property_definition VALUES(?,?,?,?,?,1,?)",
                   [(*d, "many" if d[2] == "edge" else "one") for d in DEFINITIONS])
    db.execute("""CREATE TABLE property_capability(
        property TEXT NOT NULL REFERENCES property_definition(property),
        arcanum TEXT NOT NULL, target_kind TEXT NOT NULL, practice TEXT NOT NULL,
        capability TEXT NOT NULL, visibility TEXT NOT NULL,
        PRIMARY KEY(property, arcanum, target_kind, practice, capability))""")
    db.executemany("""INSERT INTO property_capability VALUES(
        ?,?,?, 'knowing','query_property','operator_visible')""", GRANTS)
    db.execute("""INSERT INTO property_capability VALUES(
        'sympathy','space','book','knowing','query_sympathy','both_visible')""")
    # Typed projections over existing scalar envelopes. Only fixed catalog
    # constants are used to generate identifiers during schema installation.
    for arc in ("space", "matter", "forces"):
        fields = [name for name, owner, _, _, source in DEFINITIONS
                  if owner == arc and source == "aspect"]
        columns = ", ".join(
            f"json_extract(e.body,'$.aspects.{arc}.properties.{name}.{key}') AS {name}{suffix}"
            for name in fields
            for key, suffix in (("value", ""), ("state", "_state"), ("provenance", "_provenance")))
        db.execute(f"""CREATE VIEW {arc}_property AS
            SELECT a.pattern_id, {columns}
            FROM {arc}_pattern a JOIN subjects u ON u.{arc}=a.pattern_id
            JOIN entities e ON e.id=u.subject_id""")
    db.execute("""CREATE VIEW space_name AS
        SELECT u.space AS pattern_id, p.display_name, p.provenance
        FROM character_profiles p JOIN subjects u ON u.subject_id=p.actor""")
    db.execute("""CREATE VIEW relationship AS
        SELECT u.space AS pattern_id, r.kind, r.target
        FROM relations r JOIN subjects u ON u.subject_id=r.source""")


SQL = """
WITH perspective(entity) AS (SELECT :visible_id)
SELECT p.{field} AS value, d.unit, d.value_type, d.version
FROM perspective v JOIN subjects u ON u.subject_id=v.entity
JOIN entities e ON e.id=u.subject_id
JOIN {arc}_property p ON p.pattern_id=u.{arc}
JOIN property_definition d ON d.property=:property
JOIN property_capability c ON c.property=d.property AND c.target_kind=json_extract(e.body,'$.kind')
WHERE c.arcanum=:arcanum AND d.owner=c.arcanum
  AND c.practice=:practice AND c.capability=:capability
  AND c.visibility='operator_visible' AND d.version=1 AND d.source='aspect'
  AND p.{field}_state='known' AND d.cardinality='one'
"""


# No request text can become an identifier or SQL fragment.
QUERIES = {(arc, field): SQL.format(arc=arc, field=field) for field, arc, _ in GRANTS}


LINK_SQL = """
SELECT s.kind, s.strength FROM space_sympathy s
JOIN subjects u ON u.space=s.pattern_id
JOIN entities e ON e.id=u.subject_id
JOIN property_definition d ON d.source='space_sympathy' AND d.property='sympathy'
JOIN property_capability c ON c.property=d.property AND c.target_kind=json_extract(e.body,'$.kind')
WHERE u.subject_id=:visible_id AND s.target=:visible_target AND s.end_revision IS NULL
  AND s.visibility='reviewed' AND d.owner='space' AND c.arcanum=d.owner
  AND d.version=1 AND d.cardinality='many'
  AND c.practice='knowing' AND c.capability='query_sympathy' AND c.visibility='both_visible'
ORDER BY s.kind
"""


def rehearse(world, actor, context, intent, revision, *, role):
    """Trusted local operator only. Never route raw player text to operator inspect."""
    from .compiler import Imago, Factors, TOKEN
    from .gameplay import Gameplay

    if role != "operator":
        raise Invalid("operator rehearsal required")
    denied = {"status": "unavailable", "operations": []}
    if not isinstance(intent, str) or len(intent) > 256:
        return denied
    match = re.fullmatch(r"know (" + TOKEN + r") ([a-z]+)\.([a-z_]+)", intent)
    link = re.fullmatch(r"know (" + TOKEN + r") space\.sympathy to (" + TOKEN + r")", intent)
    if not match and not link:
        return denied
    subject, arcanum, prop = (link[1], "space", "sympathy") if link else match.groups()
    world.db.execute("BEGIN")
    try:
        if type(revision) is not int or revision != world.revision:
            raise Invalid("stale world revision")
        game = Gameplay(world)
        try:
            body = game._body(actor, context)
            placement, _ = game._view_target(body, subject)
            if link:
                target, _ = game._view_target(body, link[2])
        except Invalid:
            return denied
        params = dict(visible_id=placement["entity"], property=prop, arcanum=arcanum,
                      practice="knowing", capability="query_property")
        args = {"arcanum": arcanum, "property": prop}
        if link:
            args["target"] = target["entity"]
            params.update(visible_target=target["entity"], capability="query_sympathy")
            values = [dict(row) for row in world.db.execute(LINK_SQL, params)]
            if not values:
                return denied
            result = dict(value=values, type="directed_edges", unit=None)
        else:
            query = QUERIES.get((arcanum, prop))
            if query is None:
                return denied
            row = world.db.execute(query, params).fetchone()
            if row is None:
                return denied
            value = row["value"]
            if row["value_type"] == "vector3":
                value = json.loads(value)
            elif row["value_type"] == "boolean":
                value = bool(value)
            result = dict(value=value, type=row["value_type"], unit=row["unit"])
        imago = Imago(intent, Classification("knowing", arcanum), subject,
                      params["capability"], args, Factors(range="visible"), revision)
        return {"status": "read_only", "imago": imago.as_dict(), "operations": [],
                "template": "knowing.visible.v1", "catalog_version": 1, **result}
    finally:
        world.db.rollback()
