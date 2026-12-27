"""One Subject per entity. Arcana below are closed engine identifiers."""
import json

from .ontology import ARCANA


def install(db):
    columns = []
    for arc in ARCANA:
        db.execute(f"CREATE TABLE {arc}_pattern(pattern_id INTEGER PRIMARY KEY)")
        # SQLite UNIQUE supplies the reverse index and permits multiple NULLs.
        columns.append(f'"{arc}" INTEGER UNIQUE REFERENCES {arc}_pattern(pattern_id)')
    db.execute("CREATE TABLE subjects(subject_id TEXT PRIMARY KEY NOT NULL REFERENCES entities(id),"
               + ",".join(columns) + ")")
    for row in db.execute("SELECT body FROM entities ORDER BY id"):
        register(db, json.loads(row[0]))
    for row in db.execute("""SELECT source FROM relations UNION SELECT target FROM relations
                             UNION SELECT actor FROM character_profiles"""):
        ensure(db, row[0], "space")


def ensure(db, subject, arc):
    if arc not in ARCANA:
        raise ValueError("invalid pattern")
    current = db.execute(f'SELECT "{arc}" FROM subjects WHERE subject_id=?', (subject,)).fetchone()[0]
    if current is None:
        current = db.execute(f"INSERT INTO {arc}_pattern DEFAULT VALUES").lastrowid
        db.execute(f'UPDATE subjects SET "{arc}"=? WHERE subject_id=?', (current, subject))
    return current


def register(db, body):
    db.execute("INSERT INTO subjects(subject_id) VALUES(?)", (body["id"],))
    sync(db, body)


def sync(db, body):
    for arc in ARCANA:
        if any(p["state"] == "known" for p in body["aspects"][arc]["properties"].values()):
            ensure(db, body["id"], arc)
