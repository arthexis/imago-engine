"""One canonical world per SQLite DB; atomic typed operations and Time history."""
import contextlib
import hashlib
import json
import sqlite3
from . import patterns
from .migrations import migrate, aliases, index_subjects, normalize_alias
from .geometry import Geometry
from .traversal import Traversal
from .embodiment import Embodiment
from .genesis import Genesis
from .gameplay import Gameplay
from .surfaces import Surfaces
from .postures import managed as posture_managed
from .ontology import Invalid, identifier, new_aspects, property_value, validate_property, RELATIONS

def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",",":"), ensure_ascii=False, allow_nan=False)

class Conflict(Invalid):
    pass

class World:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=5)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA foreign_keys=ON")
            migrate(self.db)
        except BaseException:
            self.db.close()
            raise
    def close(self):
        self.db.close()
    @contextlib.contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
    @property
    def revision(self):
        return self.db.execute("SELECT revision FROM world_meta").fetchone()[0]
    def entity(self, entity_id):
        row = self.db.execute("SELECT body FROM entities WHERE id=?", (identifier(entity_id),)).fetchone()
        if not row:
            raise Invalid("unknown entity")
        return json.loads(row[0])
    def entities(self):
        return [json.loads(r[0]) for r in self.db.execute("SELECT body FROM entities ORDER BY id")]
    def relations(self, entity_id):
        self.entity(entity_id)
        return [dict(r) for r in self.db.execute("SELECT * FROM relations WHERE source=? OR target=? ORDER BY source,kind,target",(entity_id,entity_id))]
    def candidates(self, phrase, kinds=None, limit=64):
        term=normalize_alias(phrase)
        if type(limit) is not int or not 1<=limit<=128:
            raise Invalid("invalid candidate limit")
        params=[]
        restriction=""
        if kinds is not None:
            kinds=sorted(set(identifier(k) for k in kinds))
            if not kinds:return []
            restriction=" AND lower(json_extract(body,'$.kind')) IN ("+",".join("?" for _ in kinds)+")"
            params=[k.lower() for k in kinds]
        exact=[r[0] for r in self.db.execute("SELECT id FROM entities WHERE lower(id)=?"+restriction+" ORDER BY id LIMIT ?",[term,*params,limit+1])]
        if exact:
            return exact
        # Explicit aliases and derived kind/dotted names are candidate discovery, not identity.
        sql="""SELECT id FROM entities WHERE id IN (
            SELECT id FROM entities WHERE lower(json_extract(body,'$.kind'))=?
            UNION SELECT id FROM entities WHERE lower(replace(id,'.',' '))=?
            UNION SELECT entity FROM entity_aliases WHERE alias=?
        )"""+restriction+" ORDER BY id LIMIT ?"
        return [r[0] for r in self.db.execute(sql,[term,term,term,*params,limit+1])]
    def history(self, entity_id=None, *, after=0, limit=None):
        if entity_id is not None:
            self.entity(entity_id)
        if type(after) is not int or after<0 or (limit is not None and (type(limit) is not int or not 1<=limit<=1000)):
            raise Invalid("invalid history pagination")
        if entity_id is None:
            sql="SELECT revision,request_id,actor,changes FROM events WHERE revision>? ORDER BY revision"
            params=[after]
        else:
            sql="""SELECT e.revision,e.request_id,e.actor,e.changes FROM event_subjects s
                JOIN events e ON e.revision=s.revision WHERE s.entity=? AND s.revision>? ORDER BY s.revision"""
            params=[entity_id,after]
        if limit is not None:
            sql+=" LIMIT ?";params.append(limit)
        result=[]
        for r in self.db.execute(sql,params):
            event=dict(r);event["changes"]=json.loads(event["changes"])
            result.append(event)
        return result
    def _save(self, body):
        patterns.sync(self.db, body)
        self.db.execute("UPDATE entities SET body=? WHERE id=?", (encode(body),body["id"]))
    def _touch(self, body, revision):
        body["aspects"]["time"]["properties"]["modified_revision"] = property_value("known",revision,"ledger")
        self._save(body)
    def _apply(self, op, revision, *, _embodiment_internal=False):
        if not isinstance(op,dict):
            raise Invalid("invalid operation")
        action = op.get("op")
        if action in ("magic.fixture_account", "magic.grant_fraying", "magic.revoke_fraying"):
            from .player_magic import configure
            return configure(self, op, revision)
        if action in ("spirit.zone.set", "spirit.zone.remove"):
            from .resonance import apply
            return apply(self, op, revision)
        if action in ("space.sympathy.add", "space.sympathy.end"):
            from .sympathy import apply
            return apply(self, op, revision)
        if action=="period.setup":
            from .period1967 import setup
            return setup(self,op,revision)
        if action in ("period.minute","period.walk"):
            from .period1967 import realtime_operation
            return realtime_operation(self,op,revision)
        if action in ("simulation.enable","simulation.step"):
            from .simulation import Simulation
            service=Simulation(self)
            return service.enable(op,revision) if action=="simulation.enable" else service.step(op,revision)
        if action=="time.postcognition":
            from .postcognition import Postcognition
            return Postcognition(self).apply(op,revision)
        if action in ("fate.premonition","fate.compare"):
            from .premonitions import Premonitions
            return Premonitions(self).apply(op,revision)
        if action in ("time.advance","life.tick"):
            from .physiology import Physiology
            service=Physiology(self)
            if action=="time.advance":
                from .postcognition import before_advance,after_advance
                anchor=before_advance(self.db,op.get("minute"))
                change=service.advance(op,revision)
                after_advance(self.db,anchor,op["minute"],revision)
                return change
            return service.tick(op,revision)
        if action in ("mind.knowledge","mind.think","mind.influence","mind.release"):
            from .thoughts import Thoughts
            return Thoughts(self).apply(op,revision)
        if action in ("ordinary.refillable","ordinary.water_source","ordinary.consumable","ordinary.mobility","ordinary.present","ordinary.action","ordinary.schedule","ordinary.describe","ordinary.surface","ordinary.clearance"):
            return Gameplay(self).apply(op,revision)
        if action=="genesis.sheet":
            return Genesis(self).apply(op,revision)
        if action in ("embodiment.bind","embodiment.recognize_soul","embodiment.detach","embodiment.claim","embodiment.component"):
            return Embodiment(self).apply(op,revision)
        if action in ("geometry.move","geometry.portal","geometry.traverse"):
            return Traversal(self).apply(op,revision)
        if action in ("geometry.frame","geometry.place"):
            if action=="geometry.place" and Gameplay(self).carried(op.get("id")):
                raise Invalid("carried object requires ordinary drop or reviewed transfer")
            if action=="geometry.place" and Surfaces(Gameplay(self)).managed(op.get("id")):
                raise Invalid("supported item or loaded furniture requires ordinary transfer")
            if action=="geometry.place" and posture_managed(self.db,op.get("id")):
                raise Invalid("posture or clearance geometry requires reviewed transition")
            return Geometry(self).apply(op,revision)
        if action == "create" and set(op) <= {"op","id","kind","properties","pattern","aliases"} and {"id","kind"} <= set(op):
            eid, kind = identifier(op["id"]),identifier(op["kind"])
            if kind.casefold()=="soul" and not _embodiment_internal:
                raise Invalid("soul creation prohibited; recognize natural development through Genesis")
            if self.db.execute("SELECT 1 FROM entities WHERE id=?",(eid,)).fetchone():
                raise Conflict("entity exists")
            aspects = new_aspects(op.get("properties"))
            for name in ("created_revision","modified_revision"):
                aspects["time"]["properties"][name] = property_value("known",revision,"ledger")
            pattern = op.get("pattern")
            if pattern is not None:
                identifier(pattern)
            body = {"id":eid,"kind":kind,"pattern":pattern,"aspects":aspects}
            if "aliases" in op:
                body["aliases"]=aliases(op["aliases"])
            self.db.execute("INSERT INTO entities VALUES(?,?)",(eid,encode(body)))
            patterns.register(self.db, body)
            if kind=="mind":
                from .thoughts import ensure_self
                ensure_self(self.db,eid)
            self.db.executemany("INSERT INTO entity_aliases VALUES(?,?)",[(a,eid) for a in body.get("aliases",[])])
            return {"op":"create","subjects":[eid],"before":None,"after":body}
        if action == "set" and set(op) == {"op","id","arcanum","property","value"}:
            body = self.entity(op["id"])
            a,p = op["arcanum"],op["property"]
            if a=="space" and p in ("position","dimensions","orientation") and (Geometry(self).managed(body["id"]) or Gameplay(self).carried(body["id"])):
                raise Invalid("geometry-managed Space property; use typed geometry operation")
            value = validate_property(a,p,op["value"])
            before = body["aspects"][a]["properties"].get(p,property_value("unknown"))
            if before == value:
                return None
            body["aspects"][a]["properties"][p] = value
            self._touch(body,revision)
            return {"op":"set","subjects":[body["id"]],"arcanum":a,"property":p,"before":before,"after":value}
        if action in ("link","unlink") and set(op) == {"op","source","kind","target"}:
            source,target = self.entity(op["source"]),self.entity(op["target"])
            kind = op["kind"]
            if kind=="part_of" and Embodiment(self).managed_component(source["id"]):
                raise Invalid("managed component relation is immutable")
            if kind not in RELATIONS or source["id"] == target["id"]:
                raise Invalid("invalid relationship")
            if kind=="home" and (source["kind"]!="actor" or not self.db.execute("SELECT 1 FROM spatial_frames WHERE id=?",(target["id"],)).fetchone()):
                raise Invalid("home requires actor and spatial frame")
            if kind=="sleep_place" and (not self.db.execute("SELECT 1 FROM spatial_frames WHERE id=?",(source["id"],)).fetchone() or target["kind"]!="furniture"):
                raise Invalid("sleep place requires frame and furniture")
            relation = (source["id"],kind,target["id"])
            exists = self.db.execute("SELECT 1 FROM relations WHERE source=? AND kind=? AND target=?",relation).fetchone()
            if action == "link":
                if exists:
                    return None
                if kind in ("destination","iris_destination","home","sleep_place") and self.db.execute("SELECT 1 FROM relations WHERE source=? AND kind=?",relation[:2]).fetchone():
                    raise Conflict("remove previous destination explicitly")
                patterns.ensure(self.db, source["id"], "space")
                patterns.ensure(self.db, target["id"], "space")
                self.db.execute("INSERT INTO relations VALUES(?,?,?)",relation)
            else:
                if not exists:
                    return None
                self.db.execute("DELETE FROM relations WHERE source=? AND kind=? AND target=?",relation)
            self._touch(source,revision)
            self._touch(target,revision)
            return {"op":action,"subjects":[source["id"],target["id"]],"kind":kind,"before":list(relation) if exists else None,"after":list(relation) if action=="link" else None}
        raise Invalid("unsupported operation")
    def commit(self, request_id, actor, expected_revision, operations, *, role):
        # Local trusted caller supplies role; remote auth belongs to a future adapter.
        if role != "operator":
            raise Invalid("only trusted operator may mutate")
        identifier(request_id); identifier(actor)
        if type(expected_revision) is not int or expected_revision < 0 or not isinstance(operations,list) or not 1 <= len(operations) <= 128:
            raise Invalid("invalid transaction")
        payload = encode({"actor":actor,"base":expected_revision,"ops":operations})
        if len(payload.encode()) > 262144:
            raise Invalid("transaction too large")
        fingerprint = hashlib.sha256(payload.encode()).hexdigest()
        with self.tx():
            return self._commit_locked(request_id, actor, expected_revision, operations, fingerprint)

    def _commit_locked(self, request_id, actor, expected_revision, operations, fingerprint):
        """Internal primitive; caller owns the write transaction and authority check."""
        previous = self.db.execute("SELECT revision,fingerprint FROM events WHERE request_id=?",(request_id,)).fetchone()
        if previous:
            if previous["fingerprint"] != fingerprint:
                raise Conflict("request ID reused with different intent")
            return {"revision":previous["revision"],"duplicate":True}
        if self.revision != expected_revision:
            raise Conflict("stale world revision")
        revision = expected_revision+1
        changes = []; occurrence_minutes=[]
        from .postcognition import explicit_minute,index_change,bootstrap
        for op in operations:
            change = self._apply(op,revision)
            if change is not None:
                changes.append(change)
                minute=explicit_minute(change)
                if minute is None:minute=self.db.execute("SELECT minute FROM simulation_clock").fetchone()[0]
                occurrence_minutes.append(minute)
        # Record even a no-op request for durable idempotency; no entities touched.
        self.db.execute("INSERT INTO events VALUES(?,?,?,?,?)",(revision,request_id,actor,fingerprint,encode(changes)))
        index_subjects(self.db,revision,changes)
        self.db.execute("UPDATE world_meta SET revision=?",(revision,))
        for ordinal,(change,minute) in enumerate(zip(changes,occurrence_minutes)):
            index_change(self.db,revision,ordinal,change,minute)
        bootstrap(self.db,revision)
        return {"revision":revision,"duplicate":False,"changes":changes}
