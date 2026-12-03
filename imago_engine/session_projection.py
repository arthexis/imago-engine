"""Durable P1 session projections; one reviewed door, no spell execution.

The canonical world is authoritative. This transport journal records only
rendering evidence, never edits or replays a semantic cast.
"""
import hashlib
import hmac
import json
import re
import secrets
from .ontology import Invalid
from .world import Conflict,encode
from .representation import PATTERN,ProjectionQueue,resolve_sprite,door_sprite

ID=re.compile(r"[0-9a-f]{32}")
MAX=999999999
ENTITY="door.north"
def ident(value):
    if not isinstance(value,str) or not ID.fullmatch(value):raise Invalid("invalid session identity")
    return value

def hash_proof(proof):
    return hashlib.sha256(ident(proof).encode()).hexdigest()

def asset_hash(condition):
    return hashlib.sha256(door_sprite(condition)).hexdigest()

class Sessions:
    def __init__(self,world,library):
        self.w,self.l=world,library
        self.queue=ProjectionQueue(world)
        world.db.executescript("""
        CREATE TABLE IF NOT EXISTS projection_world(singleton INTEGER PRIMARY KEY CHECK(singleton=1), id TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS projection_sessions(
            launch TEXT PRIMARY KEY, proof_hash TEXT NOT NULL, generation INTEGER NOT NULL DEFAULT 0,
            state TEXT NOT NULL CHECK(state IN ('offline','ready','blocked','retired')));
        CREATE UNIQUE INDEX IF NOT EXISTS one_live_projection_session ON projection_sessions((1)) WHERE state!='retired';
        CREATE TABLE IF NOT EXISTS session_frames(
            launch TEXT NOT NULL REFERENCES projection_sessions(launch), sequence INTEGER NOT NULL,
            revision INTEGER NOT NULL REFERENCES events(revision), kind TEXT NOT NULL CHECK(kind IN ('snapshot','delta')),
            condition TEXT NOT NULL CHECK(condition IN ('intact','cracked')), asset_hash TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('pending','applied','superseded')),
            PRIMARY KEY(launch,sequence));
        CREATE UNIQUE INDEX IF NOT EXISTS one_pending_session_frame ON session_frames(launch) WHERE state='pending';
        """)
        with world.tx():
            world.db.execute("INSERT OR IGNORE INTO projection_world VALUES(1,?)",(secrets.token_hex(16),))
            world.db.execute("UPDATE projection_sessions SET state='offline' WHERE state='ready'")
        self.world_id=world.db.execute("SELECT id FROM projection_world").fetchone()[0]
        ident(self.world_id)
    def active(self):
        row=self.w.db.execute("SELECT launch,generation,state FROM projection_sessions WHERE state!='retired'").fetchone()
        return dict(row) if row else None
    def _session(self,launch):
        row=self.w.db.execute("SELECT * FROM projection_sessions WHERE launch=?",(ident(launch),)).fetchone()
        if not row or row["state"]=="retired":raise Conflict("unknown or retired launch")
        return row
    def _frame(self,launch,state):
        row=self.w.db.execute("SELECT * FROM session_frames WHERE launch=? AND state=? ORDER BY sequence DESC LIMIT 1",(launch,state)).fetchone()
        return dict(row) if row else None
    def _receipt(self,row):
        if row is None:return "-"
        return "{sequence}:{revision}:{condition}:{asset_hash}".format(**row)
    def _insert(self,launch,seq,revision,kind,condition):
        if not 1<=seq<=MAX or not 1<=revision<=MAX:raise Conflict("projection counter exhausted")
        representation=resolve_sprite(self.l,condition)
        self.w.db.execute("INSERT INTO session_frames VALUES(?,?,?,?,?,?,'pending')",
            (launch,seq,revision,kind,condition,representation["hash"]))
        return self._frame(launch,"pending")
    def _snapshot(self,launch):
        body=self.w.entity(ENTITY)
        p=body["aspects"]["matter"]["properties"]
        if body.get("pattern")!=PATTERN or p["material"]["state"]!="known" or p["material"]["value"]!="oak" or p.get("condition",{}).get("state")!="known":
            raise Conflict("unsupported canonical snapshot")
        return self._insert(launch,1,self.w.revision,"snapshot",p["condition"]["value"])
    def enroll(self,launch,proof_hash,*,retire=None):
        """Explicit trusted local authorization, not implicit reconnect.
        Retire only after operator confirms old launch stopped/abandoned.
        Outstanding frames remain superseded, never falsely marked applied.
        """
        ident(launch)
        if not re.fullmatch(r"[0-9a-f]{64}",proof_hash):raise Invalid("invalid proof digest")
        with self.w.tx():
            old=self.active()
            if old:
                if retire!=old["launch"]:raise Conflict("explicit prior launch retirement required")
                self.w.db.execute("UPDATE session_frames SET state='superseded' WHERE launch=? AND state='pending'",(retire,))
                self.w.db.execute("UPDATE projection_sessions SET state='retired' WHERE launch=?",(retire,))
            elif retire is not None:raise Conflict("no prior launch to retire")
            if self.w.db.execute("SELECT 1 FROM projection_sessions WHERE launch=?",(launch,)).fetchone():
                raise Conflict("launch identity already used")
            self.w.db.execute("INSERT INTO projection_sessions VALUES(?,?,0,'offline')",(launch,proof_hash))
            return self._snapshot(launch)
    def authenticate(self,launch,digest):
        try:r=self._session(launch)
        except Conflict:return False
        return hmac.compare_digest(r["proof_hash"],digest)
    def reconnect(self,launch,digest,receipt):
        with self.w.tx():
            r=self._session(launch)
            if not hmac.compare_digest(r["proof_hash"],digest):raise Conflict("invalid launch proof")
            self.w.db.execute("UPDATE projection_sessions SET generation=generation+1 WHERE launch=?",(launch,))
            if r["state"]=="blocked":return self.active()
            pending=self._frame(launch,"pending");last=self._frame(launch,"applied")
            if pending and receipt==self._receipt(pending):
                self.w.db.execute("UPDATE session_frames SET state='applied' WHERE launch=? AND sequence=?",(launch,pending["sequence"]))
            elif receipt!=self._receipt(last):
                self.w.db.execute("UPDATE projection_sessions SET state='blocked' WHERE launch=?",(launch,))
                return self.active()
            self.w.db.execute("UPDATE projection_sessions SET state='ready' WHERE launch=?",(launch,))
            return self.active()
    def disconnect(self,launch,generation):
        with self.w.tx():
            self.w.db.execute("UPDATE projection_sessions SET state='offline' WHERE launch=? AND generation=? AND state='ready'",(launch,generation))
    def _ready(self,launch,generation):
        r=self._session(launch)
        if r["generation"]!=generation or r["state"]!="ready":raise Conflict("stale or inactive generation")
    def next(self,launch,generation):
        with self.w.tx():
            self._ready(launch,generation)
            pending=self._frame(launch,"pending")
            if pending:return pending
            last=self._frame(launch,"applied")
            if last is None:raise Conflict("snapshot missing")
            row=self.w.db.execute("SELECT revision,entity FROM sprite_projections WHERE revision>? ORDER BY revision LIMIT 1",(last["revision"],)).fetchone()
            if row is None:return None
            if row["entity"]!=ENTITY:raise Conflict("unbound projection target")
            current=self.w.entity(ENTITY)["aspects"]["matter"]["properties"]
            if current.get("condition",{}).get("state")!="known" or current["condition"]["value"]!="cracked" or current["material"]["state"]!="known" or current["material"]["value"]!="oak":
                raise Conflict("canonical condition diverged from reviewed projection; explicit snapshot required")
            p=self.queue.for_revision(row["revision"])
            if p["representation"]!=resolve_sprite(self.l,"cracked") or self.queue.bytes_for(row["revision"])!=door_sprite("cracked"):
                raise Conflict("unreviewed delta")
            return self._insert(launch,last["sequence"]+1,row["revision"],"delta","cracked")
    def acknowledge(self,launch,generation,receipt):
        with self.w.tx():
            self._ready(launch,generation)
            last=self._frame(launch,"applied");p=self._frame(launch,"pending")
            if last is not None and receipt==self._receipt(last):return last
            if p is None or receipt!=self._receipt(p):
                self.w.db.execute("UPDATE projection_sessions SET state='blocked' WHERE launch=?",(launch,))
                return None
            self.w.db.execute("UPDATE session_frames SET state='applied' WHERE launch=? AND sequence=?",(launch,p["sequence"]))
            return self._frame(launch,"applied")
    def frames(self,launch):
        return [dict(r) for r in self.w.db.execute("SELECT * FROM session_frames WHERE launch=? ORDER BY sequence",(ident(launch),))]
    def command(self,row,generation):
        return "IMAGOP2 FRAME {} {} {} {} {} {} {} {}".format(self.world_id,row["launch"],generation,row["sequence"],row["revision"],row["kind"],row["condition"],row["asset_hash"])
