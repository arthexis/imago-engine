"""Ordered, transactional world schema migrations; no executescript auto-commit."""
import json
from .ontology import Invalid, identifier
from .dependencies import install, verify

from .geometry import install as install_geometry

from .traversal import install as install_traversal

from .embodiment import install as install_embodiment

from .genesis import install as install_genesis

from .gameplay import install as install_gameplay

from .routines import install as install_routines

from .interactions import install as install_interactions

from .surfaces import install as install_surfaces

from .postures import install as install_postures

from .thoughts import install as install_thoughts, unify as unify_thoughts, seed_self, install_lifetimes
from .physiology import install as install_physiology

from .premonitions import install as install_premonitions

from .postcognition import install as install_postcognition

from .carrying import install as install_carrying

from .carrying import install_manipulation

from .simulation import install as install_simulation

from .consumption import install as install_consumption, install_refills

from .period1967 import install as install_period

CURRENT=28
V1=(
    "CREATE TABLE world_meta(singleton INTEGER PRIMARY KEY CHECK(singleton=1), schema_version INTEGER NOT NULL, revision INTEGER NOT NULL)",
    "INSERT INTO world_meta VALUES(1,1,0)",
    "CREATE TABLE entities(id TEXT PRIMARY KEY, body TEXT NOT NULL)",
    "CREATE TABLE relations(source TEXT NOT NULL REFERENCES entities(id), kind TEXT NOT NULL, target TEXT NOT NULL REFERENCES entities(id), PRIMARY KEY(source,kind,target))",
    "CREATE TABLE events(revision INTEGER PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, actor TEXT NOT NULL, fingerprint TEXT NOT NULL, changes TEXT NOT NULL)",
)
V2=(
    "CREATE INDEX entities_id_fold ON entities(lower(id),id)",
    "CREATE INDEX entities_kind_fold ON entities(lower(json_extract(body,'$.kind')),id)",
    "CREATE INDEX entities_dotted_fold ON entities(lower(replace(id,'.',' ')),id)",
    "CREATE INDEX relations_reverse ON relations(target,kind,source)",
    "CREATE TABLE entity_aliases(alias TEXT NOT NULL, entity TEXT NOT NULL REFERENCES entities(id), PRIMARY KEY(alias,entity))",
    "CREATE TABLE event_subjects(entity TEXT NOT NULL REFERENCES entities(id), revision INTEGER NOT NULL REFERENCES events(revision), PRIMARY KEY(entity,revision))",
    "CREATE INDEX event_subjects_revision ON event_subjects(revision,entity)",
)
def normalize_alias(value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=128 or any(ord(c)<32 for c in value):
        raise Invalid("invalid alias")
    return " ".join(value.casefold().split())

def aliases(values):
    if not isinstance(values,list) or len(values)>32:
        raise Invalid("invalid aliases")
    return sorted(set(normalize_alias(v) for v in values))

def index_subjects(db,revision,changes):
    subjects=set()
    for change in changes:
        if not isinstance(change,dict) or not isinstance(change.get("subjects"),list):
            raise Invalid("invalid historical change")
        subjects.update(identifier(s) for s in change["subjects"])
    db.executemany("INSERT INTO event_subjects VALUES(?,?)",[(s,revision) for s in sorted(subjects)])

def migrate(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if "world_meta" not in names:
            if names:
                raise Invalid("not a recognized world database")
            for sql in V1:db.execute(sql)
        version=db.execute("SELECT schema_version FROM world_meta WHERE singleton=1").fetchone()
        if version is None or version[0] not in (1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,CURRENT):
            raise Invalid("unsupported world schema")
        if version[0]==1:
            db.execute("CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY, name TEXT NOT NULL)")
            db.execute("INSERT INTO schema_migrations VALUES(1,'semantic world baseline')")
            for sql in V2:db.execute(sql)
            for eid,body in db.execute("SELECT id,body FROM entities"):
                doc=json.loads(body)
                if doc["id"]!=eid:raise Invalid("entity document identity mismatch")
                db.executemany("INSERT INTO entity_aliases VALUES(?,?)",[(a,eid) for a in aliases(doc.get("aliases",[]))])
            for revision,changes in db.execute("SELECT revision,changes FROM events ORDER BY revision"):
                index_subjects(db,revision,json.loads(changes))
            db.execute("INSERT INTO schema_migrations VALUES(2,'indexed identity graph and event subjects')")
            db.execute("UPDATE world_meta SET schema_version=2 WHERE singleton=1")
        current=db.execute("SELECT schema_version FROM world_meta").fetchone()[0]
        if [r[0] for r in db.execute("SELECT version FROM schema_migrations ORDER BY version")]!=list(range(1,current+1)):
            raise Invalid("invalid migration history")
        if current==2:
            install(db)
            db.execute("INSERT INTO schema_migrations VALUES(3,'reviewed dependency registry')")
            db.execute("UPDATE world_meta SET schema_version=3 WHERE singleton=1")
        if current<=3:
            verify(db)
            install_geometry(db)
            db.execute("INSERT INTO schema_migrations VALUES(4,'metric geometry and spatial frames')")
            db.execute("UPDATE world_meta SET schema_version=4 WHERE singleton=1")
        if current<=4:
            install_traversal(db)
            db.execute("INSERT INTO schema_migrations VALUES(5,'bounded traversal and portal mappings')")
            db.execute("UPDATE world_meta SET schema_version=5 WHERE singleton=1")
        if current<=5:
            install_embodiment(db)
            db.execute("INSERT INTO schema_migrations VALUES(6,'embodiment identities and progressive components')")
            db.execute("UPDATE world_meta SET schema_version=6 WHERE singleton=1")
        if current<=6:
            install_genesis(db)
            db.execute("INSERT INTO schema_migrations VALUES(7,'Genesis character sheets and approved previews')")
            db.execute("UPDATE world_meta SET schema_version=7 WHERE singleton=1")
        if current<=7:
            install_gameplay(db)
            db.execute("INSERT INTO schema_migrations VALUES(8,'ordinary actions, presentation and carried items')")
            db.execute("UPDATE world_meta SET schema_version=8 WHERE singleton=1")
        if current<=8:
            install_routines(db)
            db.execute("INSERT INTO schema_migrations VALUES(9,'NPC routines and directed home relations')")
            db.execute("UPDATE world_meta SET schema_version=9 WHERE singleton=1")
        if current<=9:
            install_interactions(db)
            db.execute("INSERT INTO schema_migrations VALUES(10,'ordinary contextual interaction descriptions')")
            db.execute("UPDATE world_meta SET schema_version=10 WHERE singleton=1")
        if current<=10:
            install_surfaces(db)
            db.execute("INSERT INTO schema_migrations VALUES(11,'ordinary furniture support surfaces')")
            db.execute("UPDATE world_meta SET schema_version=11 WHERE singleton=1")
        if current<=11:
            install_postures(db)
            db.execute("INSERT INTO schema_migrations VALUES(12,'ordinary postures and hollow furniture')")
            db.execute("UPDATE world_meta SET schema_version=12 WHERE singleton=1")
        if current<=12:
            install_thoughts(db)
            db.execute("INSERT INTO schema_migrations VALUES(13,'known semantic subjects and Mind thought recency')")
            db.execute("UPDATE world_meta SET schema_version=13 WHERE singleton=1")
        if current<=13:
            unify_thoughts(db)
            db.execute("INSERT INTO schema_migrations VALUES(14,'unified Mind stack and ranked freshness')")
            db.execute("UPDATE world_meta SET schema_version=14 WHERE singleton=1")
        if current<=14:
            seed_self(db)
            db.execute("INSERT INTO schema_migrations VALUES(15,'intrinsic self thought')")
            db.execute("UPDATE world_meta SET schema_version=15 WHERE singleton=1")
        if current<=15:
            install_lifetimes(db)
            install_physiology(db)
            db.execute("INSERT INTO schema_migrations VALUES(16,'Life pressure and temporary thought lifetimes')")
            db.execute("UPDATE world_meta SET schema_version=16 WHERE singleton=1")
        if current<=16:
            install_premonitions(db)
            db.execute("INSERT INTO schema_migrations VALUES(17,'contingent Fate premonitions')")
            db.execute("UPDATE world_meta SET schema_version=17 WHERE singleton=1")
        if current<=17:
            install_postcognition(db)
            db.execute("INSERT INTO schema_migrations VALUES(18,'canonical historical occurrence and bounded gap reconstruction')")
            db.execute("UPDATE world_meta SET schema_version=18 WHERE singleton=1")
        if current<=18:
            install_carrying(db)
            db.execute("INSERT INTO schema_migrations VALUES(19,'ordinary hand loads')")
            db.execute("UPDATE world_meta SET schema_version=19 WHERE singleton=1")
        if current<=19:
            install_manipulation(db)
            db.execute("INSERT INTO schema_migrations VALUES(20,'physical manipulation and inventory slots')")
            db.execute("UPDATE world_meta SET schema_version=20 WHERE singleton=1")
        if current<=20:
            install_simulation(db)
            db.execute("INSERT INTO schema_migrations VALUES(21,'shared simulation minute policy')")
            db.execute("UPDATE world_meta SET schema_version=21 WHERE singleton=1")
        if current<=21:
            install_consumption(db)
            db.execute("INSERT INTO schema_migrations VALUES(22,'finite ordinary consumption')")
            db.execute("UPDATE world_meta SET schema_version=22 WHERE singleton=1")
        if current<=22:
            install_refills(db)
            db.execute("INSERT INTO schema_migrations VALUES(23,'water refill and resource routing')")
            db.execute("UPDATE world_meta SET schema_version=23 WHERE singleton=1")
        if current<=23:
            install_period(db)
            db.execute("INSERT INTO schema_migrations VALUES(24,'Genesis 1967 visit')")
            db.execute("UPDATE world_meta SET schema_version=24 WHERE singleton=1")
        if current<=24:
            from .knowing import install as install_knowing
            install_knowing(db)
            db.execute("INSERT INTO schema_migrations VALUES(25,'relational Knowing catalog')")
            db.execute("UPDATE world_meta SET schema_version=25 WHERE singleton=1")
        if current<=25:
            from .resonance import install as install_zones
            install_zones(db)
            db.execute("INSERT INTO schema_migrations VALUES(26,'local Spirit resonance zones')")
            db.execute("UPDATE world_meta SET schema_version=26 WHERE singleton=1")
        if current<=26:
            from .fraying import install as install_fraying
            install_fraying(db)
            db.execute("INSERT INTO schema_migrations VALUES(27,'Matter Fraying receipts')")
            db.execute("UPDATE world_meta SET schema_version=27 WHERE singleton=1")
        if current<=27:
            from .player_magic import install as install_player_magic
            install_player_magic(db)
            db.execute("INSERT INTO schema_migrations VALUES(28,'player Fraying rehearsal and resource holds')")
            db.execute("UPDATE world_meta SET schema_version=28 WHERE singleton=1")
        verify(db)
        db.commit()
    except BaseException:
        db.rollback()
        raise
