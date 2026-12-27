"""Canonical historical lookup and bounded, endpoint-constrained gap filling.

Only trusted engine operations may establish history. Occurrence minute and
recording revision are separate. No speculative current-world mutation.
"""
import hashlib
import json
import sqlite3
from .ontology import Invalid,identifier
from .embodiment import Embodiment
from .premonitions import Premonitions,MAX_ACTORS,MAX_ACTOR_TICKS
from .physiology import Physiology

POLICY="time.reconstruction.v1"
MAX_GAP=2880
PREHISTORY=60
MAX_SEED_BYTES=4*1024*1024
MAX_TRACE_BYTES=8*1024*1024
TABLES=("time_history_points","time_gap_anchors","time_past_slices")
DIVINATIONS={"time.postcognition","fate.premonition","fate.compare"}

def encode(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)

def install(db):
    db.execute("""CREATE TABLE time_history_points(
        revision INTEGER NOT NULL REFERENCES events(revision), ordinal INTEGER NOT NULL,
        minute INTEGER NOT NULL, subject TEXT NOT NULL REFERENCES entities(id),
        PRIMARY KEY(revision,ordinal,subject))""")
    db.execute("CREATE INDEX time_history_subject ON time_history_points(subject,minute,revision,ordinal)")
    db.execute("CREATE INDEX time_history_minute ON time_history_points(minute)")
    db.execute("""CREATE TABLE time_gap_anchors(
        start INTEGER NOT NULL,end INTEGER NOT NULL,seed TEXT NOT NULL,
        endpoint TEXT NOT NULL,origin_revision INTEGER NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('gap','prehistory')),
        PRIMARY KEY(start,end),CHECK(start<end))""")
    db.execute("""CREATE TABLE time_past_slices(
        minute INTEGER PRIMARY KEY, start INTEGER NOT NULL,end INTEGER NOT NULL,
        established_revision INTEGER NOT NULL,
        states TEXT NOT NULL, events TEXT NOT NULL,
        FOREIGN KEY(start,end) REFERENCES time_gap_anchors(start,end))""")
    # Old event timestamps are generally unknown. Only explicit authored
    # occurrence times are backfilled; recording revision is never a date.
    for row in db.execute("SELECT revision,changes FROM events ORDER BY revision"):
        for i,c in enumerate(json.loads(row[1])):
            minute=explicit_minute(c)
            if minute is not None:
                index_change(db,row[0],i,c,minute)

def explicit_minute(change):
    op=change["op"]
    if op=="time.advance":return change["after"]
    if op in ("life.tick","simulation.step"):return change["minute"]
    if op=="ordinary.action" and isinstance(change.get("effect"),dict) and change["effect"].get("op")=="ordinary.routine":
        return change["effect"]["after"]["minute"]
    return None

def index_change(db,revision,ordinal,change,minute):
    if change["op"] in DIVINATIONS:return
    if db.execute("SELECT 1 FROM time_past_slices WHERE minute=?",(minute,)).fetchone():
        raise Invalid("canonical historical slice already established")
    db.executemany("INSERT INTO time_history_points VALUES(?,?,?,?)",
        [(revision,ordinal,minute,subject) for subject in sorted(set(change["subjects"]))])

def _clock(db):
    return db.execute("SELECT minute FROM simulation_clock").fetchone()[0]

def _seed(db):
    # SQL is produced only by SQLite's own dump of trusted canonical data.
    # Exclude recursively growing history/anchor rows, retaining the schema.
    prefixes=tuple('INSERT INTO "'+name+'"' for name in TABLES)
    parts=[];size=0
    for line in db.iterdump():
        if line.startswith(prefixes):continue
        size+=len(line.encode("utf-8"))+1
        if size>MAX_SEED_BYTES:return None
        parts.append(line)
    return "\n".join(parts)

def _signature(db):
    # Compare world facts, not bookkeeping timestamps or hypothetical
    # revisions. Mind rank is normalized so repeated recall is comparable.
    entities=[]
    for row in db.execute("SELECT body FROM entities ORDER BY id"):
        entity=json.loads(row[0]);entity["aspects"].pop("time",None)
        entities.append(entity)
    stack=[tuple(r) for r in db.execute("""SELECT mind,subject,label,facts,temporary
            FROM mind_stack ORDER BY mind,position DESC""")]
    tables={}
    for table in ("relations","spatial_placements","ordinary_postures","ordinary_carried","ordinary_supported",
                  "mind_influences","embodiment_actors","actor_control","ordinary_hand_load","ordinary_item_slots","ordinary_mobility"):
        # All these tables are typed canonical simulation state.
        rows=[list(r) for r in db.execute("SELECT * FROM "+table)]
        tables[table]=sorted(rows,key=encode)
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='spirit_resonance_zone'").fetchone():
        zones = [tuple(r) for r in db.execute("""SELECT u.subject_id,z.id,z.source,z.quality,
            z.plane,z.visibility,z.strength,z.x0,z.y0,z.x1,z.y1 FROM spirit_resonance_zone z
            JOIN subjects u ON u.spirit=z.pattern_id ORDER BY u.subject_id,z.id""")]
        if zones:
            tables["spirit_resonance_zone"] = zones
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='space_sympathy'").fetchone():
        links = [tuple(r) for r in db.execute("""SELECT u.subject_id,s.target,s.kind,s.strength,
            s.visibility,s.id,s.provenance FROM space_sympathy s JOIN subjects u
            ON u.space=s.pattern_id WHERE s.end_revision IS NULL ORDER BY s.id""")]
        if links:
            tables["space_sympathy"] = links
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='simulation_profile'").fetchone():
        enabled=db.execute("SELECT enabled FROM simulation_profile").fetchone()[0]
        if enabled:tables["simulation_profile"]=[[1,1]]
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='ordinary_consumables'").fetchone():
        rows=[list(r) for r in db.execute("SELECT * FROM ordinary_consumables ORDER BY item")]
        if rows:tables["ordinary_consumables"]=rows
    for table in ("ordinary_refillable","ordinary_water_sources","period_visit"):
        if db.execute("SELECT 1 FROM sqlite_master WHERE name=?",(table,)).fetchone():
            rows=[list(r) for r in db.execute("SELECT * FROM "+table+" ORDER BY 1")]
            if rows:tables[table]=rows
    return hashlib.sha256(encode([entities,stack,tables]).encode()).hexdigest()

def before_advance(db,minute):
    old=_clock(db)
    if type(minute) is not int or not 1<minute-old<=MAX_GAP:return None
    seed=_seed(db)
    return (old,seed) if seed is not None else None

def after_advance(db,anchor,minute,revision):
    if anchor is None:return
    old,seed=anchor
    db.execute("INSERT INTO time_gap_anchors VALUES(?,?,?,?,?,'gap')",
               (old,minute,seed,_signature(db),revision))

def bootstrap(db,revision):
    # First authored world state is the right-hand constraint for a small
    # pre-origin interval. No invented birth date or backward physics.
    if revision!=1 or _clock(db)!=0:return
    seed=_seed(db)
    if seed is not None:
        db.execute("INSERT INTO time_gap_anchors VALUES(?,?,?,?,?,'prehistory')",
                   (-PREHISTORY,0,seed,_signature(db),revision))

class Postcognition:
    def __init__(self,w):
        self.w=w;self.db=w.db;self.e=Embodiment(w)

    def _known(self,target,minute):
        a=self.e.actor(target)
        subjects=[target,a["body"]]+([a["mind"]] if a["mind"] else [])
        marks=",".join("?" for _ in subjects)
        rows=self.db.execute("""SELECT DISTINCT p.revision,p.ordinal,e.changes
            FROM time_history_points p JOIN events e ON p.revision=e.revision
            WHERE p.minute=? AND p.subject IN ("""+marks+""")
            ORDER BY p.revision,p.ordinal LIMIT 129""",[minute,*subjects]).fetchall()
        if len(rows)>128:raise Invalid("historical event budget exceeded")
        if rows:
            return {"status":"established","source":"ledger","minute":minute,
                    "events":[{"revision":r[0],"change":json.loads(r[2])[r[1]]} for r in rows]}
        row=self.db.execute("SELECT * FROM time_past_slices WHERE minute=?",(minute,)).fetchone()
        if row:
            state=json.loads(row["states"]).get(target)
            if state is None:return {"status":"indeterminate","minute":minute}
            events=[c for c in json.loads(row["events"]) if c["actor"]==target]
            return {"status":"established","source":"reconstructed","minute":minute,
                    "state":state,"events":events,"established_revision":row["established_revision"]}
        return None

    def _reconstruct(self,anchor,revision):
        start,end=anchor["start"],anchor["end"]
        # Any canonical event in the interior forbids this simple gap model.
        # Established history is never replaced by a speculative resolver.
        if self.db.execute("SELECT 1 FROM time_history_points WHERE minute>? AND minute<? LIMIT 1",(start,end)).fetchone():
            return False
        if self.db.execute("SELECT 1 FROM time_past_slices WHERE minute>=? AND minute<? LIMIT 1",(start,end)).fetchone():
            return False
        from .world import World
        clone=object.__new__(World)
        clone.db=sqlite3.connect(":memory:",isolation_level=None)
        clone.db.row_factory=sqlite3.Row
        trace=[];size=0
        try:
            clone.db.executescript(anchor["seed"])
            clone.db.execute("PRAGMA foreign_keys=ON")
            if clone.db.execute("PRAGMA foreign_key_check").fetchone():return False
            # Historical seeds retain their original schema. Upgrade the
            # disposable clone before running current world operations.
            from .migrations import CURRENT, migrate
            if clone.db.execute("SELECT schema_version FROM world_meta").fetchone()[0] < CURRENT:
                migrate(clone.db)
            service=Premonitions(clone)
            actors=[]
            rows=clone.db.execute("SELECT actor,last_minute FROM npc_routines ORDER BY actor LIMIT ?",(MAX_ACTORS+1,)).fetchall()
            if len(rows)>MAX_ACTORS:return False
            for row in rows:
                a=service.e.actor(row["actor"]);c=a["control"]
                if c["mode"]!="npc" or a["autonomy"]!="volitional":continue
                if row["last_minute"] is not None and row["last_minute"]>start:return False
                actors.append((row["actor"],{k:c[k] for k in ("controller","principal","generation")}))
            if not actors or (end-start)*len(actors)>MAX_ACTOR_TICKS:return False
            # Pre-origin ticks use a whole-day offset to preserve schedule
            # phase with the existing nonnegative ordinary clock contract.
            shift=0
            if start<0:
                if clone.db.execute("SELECT 1 FROM mind_influences LIMIT 1").fetchone():return False
                shift=(((-start)+1439)//1440)*1440
            with clone.tx():
                clone.db.execute("UPDATE simulation_clock SET minute=?",(start+shift,))
                def capture(minute,events):
                    nonlocal size
                    states=encode({a:service._snapshot(a) for a,_ in actors})
                    changes=encode(events);size+=len(states.encode())+len(changes.encode())
                    if size>MAX_TRACE_BYTES:raise Invalid("historical trace budget exceeded")
                    trace.append((minute,states,changes))
                if start<0:capture(start,[])
                for minute in range(start+1,end+1):
                    rev=revision+minute-start
                    from .simulation import Simulation
                    tick=Simulation(clone).step({"op":"simulation.step","minute":minute+shift},rev)
                    events=[]
                    for change in tick["effects"]:
                        if change["op"]!="ordinary.action":continue
                        actor=next((a for a,_ in actors if a in change["subjects"]),None)
                        if actor is None:continue
                        # Shifted prehistory minute is only a simulator detail.
                        # Keep semantic event outcome and actual occurrence minute.
                        outcome=change["outcome"]["routine"].copy();outcome["minute"]=minute
                        effect=change["effect"]
                        events.append({"actor":actor,"minute":minute,"outcome":outcome,
                            "action_effect":effect["action_effect"],"thought_effect":effect.get("thought_effect")})
                    if minute<end:capture(minute,events)
                if _signature(clone.db)!=anchor["endpoint"]:return False
        except Invalid:
            return False
        finally:
            clone.close()
        self.db.executemany("INSERT INTO time_past_slices VALUES(?,?,?,?,?,?)",
            [(minute,start,end,revision,states,events) for minute,states,events in trace])
        return True

    def apply(self,op,revision):
        if set(op)!={"op","owner","target","minute"}:raise Invalid("invalid postcognition")
        owner,target=identifier(op["owner"]),identifier(op["target"])
        self.e.actor(owner);self.e.actor(target)
        minute=op["minute"]
        if type(minute) is not int or not -10**12<=minute<_clock(self.db):
            raise Invalid("postcognition requires a past minute")
        from .period1967 import state as period_state
        if period_state(self.db) and minute<540:
            return {"op":"time.postcognition","subjects":sorted({owner,target}),"before":None,
                    "after":{"status":"indeterminate","minute":minute},"policy":POLICY}
        result=self._known(target,minute)
        if result is None:
            anchor=self.db.execute("""SELECT * FROM time_gap_anchors
                WHERE (start<? OR (kind='prehistory' AND start=?)) AND end>?
                ORDER BY start DESC LIMIT 1""",(minute,minute,minute)).fetchone()
            if anchor is not None and self._reconstruct(anchor,revision):
                result=self._known(target,minute)
        if result is None:result={"status":"indeterminate","minute":minute}
        return {"op":"time.postcognition","subjects":sorted({owner,target}),"before":None,
                "after":result,"policy":POLICY}
