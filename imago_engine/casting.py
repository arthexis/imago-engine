"""Durable local preview and atomic semantic cast.

Only the trusted operator can save/commit plans. The database is an operator
trust boundary, not a remote authentication mechanism. No arbitrary IR import.
"""
import hashlib
import json
import re
from copy import deepcopy

from . import fraying
from .compiler import classify, _plan, Unresolved
from .ontology import Invalid, identifier, new_aspects, property_value, validate_property
from .world import Conflict, encode
from .representation import verify_crack, ProjectionQueue

PREVIEW = re.compile(r"[0-9a-f]{64}")
PLANNER_VERSION = 4

def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()

def snapshot(world):
    return ({e["id"]: e for e in world.entities()},
            {tuple(r) for r in world.db.execute("SELECT source,kind,target FROM relations")})

def touched(body, revision):
    body["aspects"]["time"]["properties"]["modified_revision"] = property_value("known",revision,"ledger")

def expected_state(before, imago, plan, revision):
    """Independent, capability-specific frame and postcondition verification.

    Construct the expected complete state from the allowed effect, not from
    arbitrary operations. Compare it with the actual result before SQL commit.
    """
    entities, relations = deepcopy(before)
    if imago.classification.rank>5:
        raise Invalid("Imperial Imago cannot enter ordinary execution")
    s = imago.subject
    ops = plan["operations"]
    if imago.capability == "directed_scalar":
        prop = imago.arguments["property"]
        value = imago.arguments["value"]
        old = entities[s]["aspects"]["matter"]["properties"][prop]
        if old["state"] != "known" or old["value"] == value:
            raise Conflict("invalid baseline or no-op")
        p = property_value("known",value,"imago.proposal")
        validate_property("matter",prop,p)
        expected_ops = [{"op":"set","id":s,"arcanum":"matter","property":prop,"value":p}]
        if ops != expected_ops:
            raise Conflict("scalar operation violates frame")
        entities[s]["aspects"]["matter"]["properties"][prop] = p
        touched(entities[s],revision)
    elif imago.capability == "crack_material":
        # Verify the semantic frame independently of the sprite selection.
        verify_crack(entities[s],plan)
        entities[s]["aspects"]["matter"]["properties"]["condition"] = property_value("known","cracked","imago.proposal")
        touched(entities[s],revision)
    elif imago.capability == "redirect":
        entity = entities[s]
        target = imago.arguments["destination"]
        kind = {"door":"destination","iris":"iris_destination"}.get(entity["kind"])
        if not kind or entities[target]["kind"] != "area":
            raise Conflict("invalid destination endpoints")
        old = [r for r in relations if r[:2] == (s,kind)]
        if len(old)>1 or (s,kind,target) in relations:
            raise Conflict("invalid or unchanged destination")
        expected_ops = []
        for r in old:
            expected_ops.append({"op":"unlink","source":r[0],"kind":r[1],"target":r[2]})
            relations.remove(r)
            touched(entities[r[2]],revision)
        expected_ops.append({"op":"link","source":s,"kind":kind,"target":target})
        if ops != expected_ops:
            raise Conflict("redirect operation violates frame")
        relations.add((s,kind,target))
        touched(entity,revision)
        touched(entities[target],revision)
    elif imago.capability == "instantiate_pattern":
        if s in entities or len(ops)!=1:
            raise Conflict("invalid new instance")
        op=ops[0]
        if set(op)!={"op","id","kind","properties","pattern"} or op["op"]!="create" or op["id"]!=s or op["pattern"]!=imago.arguments["pattern"]:
            raise Conflict("pattern operation violates frame")
        aspects=new_aspects(op["properties"])
        aspects["time"]["properties"]["created_revision"]=property_value("known",revision,"ledger")
        body={"id":s,"kind":op["kind"],"pattern":op["pattern"],"aspects":aspects}
        touched(body,revision)
        entities[s]=body
    else:
        raise Invalid("capability not executable")
    return entities,relations

class Casting:
    def __init__(self,world,library=None,*,fraying_limit=fraying.SCALE):
        self.fraying_limit = fraying_limit
        self.world=world
        self.library=library
        self.projections=ProjectionQueue(world)
        world.db.execute("""CREATE TABLE IF NOT EXISTS imago_previews(
          id TEXT PRIMARY KEY, actor TEXT NOT NULL, body TEXT NOT NULL,
          committed_revision INTEGER REFERENCES events(revision)
        )""")

    @staticmethod
    def _authorize(actor,role):
        if role!="operator":
            raise Invalid("only trusted operator may preview or cast")
        identifier(actor)

    def preview(self,intent,*,actor,role):
        self._authorize(actor,role)
        w=self.world
        with w.tx():
            try:
                i=classify(w,intent)
                plan=_plan(w,i,self.library)
            except Unresolved as exc:
                return {"status":"clarify","reason":str(exc),"candidates":exc.candidates,"committed":False}
            except Invalid as exc:
                return {"status":"rejected","reason":str(exc),"committed":False}
            plan["expected_world_revision"]=w.revision
            plan["committed"]=False
            if plan["status"]!="planned":
                return plan
            if "fraying" in plan:
                fraying.authorize(plan["fraying"], self.fraying_limit)
            expected_state(snapshot(w),i,plan,w.revision+1)
            body={"version":PLANNER_VERSION,"actor":actor,"intent":intent,"plan":plan}
            serialized=encode(body)
            if len(serialized.encode())>262144:
                raise Invalid("preview too large")
            pid=digest(body)
            w.db.execute("INSERT OR IGNORE INTO imago_previews(id,actor,body) VALUES(?,?,?)",(pid,actor,serialized))
            stored=w.db.execute("SELECT actor,body FROM imago_previews WHERE id=?",(pid,)).fetchone()
            if stored["actor"]!=actor or stored["body"]!=serialized:
                raise Conflict("preview collision")
            return {**plan,"preview_id":pid}

    def cast(self,preview_id,*,actor,role):
        self._authorize(actor,role)
        if not isinstance(preview_id,str) or not PREVIEW.fullmatch(preview_id):
            raise Invalid("invalid preview ID")
        w=self.world
        with w.tx():
            row=w.db.execute("SELECT * FROM imago_previews WHERE id=?",(preview_id,)).fetchone()
            if not row or row["actor"]!=actor:
                raise Invalid("unknown or unauthorized preview")
            body=json.loads(row["body"])
            if digest(body)!=preview_id or body["actor"]!=actor:
                raise Conflict("preview integrity failure")
            request="imago."+preview_id
            if row["committed_revision"] is not None:
                event=w.db.execute("SELECT request_id,actor FROM events WHERE revision=?",(row["committed_revision"],)).fetchone()
                if not event or (event["request_id"],event["actor"])!=(request,actor):
                    raise Conflict("receipt integrity failure")
                extra = {}
                if "fraying" in body["plan"]:
                    extra["fraying"] = fraying.receipt(w.db, row["committed_revision"],
                                                        preview_id, body["plan"]["fraying"])
                projection=self.projections.for_revision(row["committed_revision"])
                return {"status":"committed","revision":row["committed_revision"],"preview_id":preview_id,
                        "duplicate":True, **extra, "manifestation":"pending_projection" if projection else "not_integrated",
                        **({"projection":projection} if projection else {})}
            if body["version"]!=PLANNER_VERSION:
                raise Conflict("planner changed; prepare a new preview")
            approved=body["plan"]
            if approved["expected_world_revision"]!=w.revision:
                raise Conflict("stale preview; prepare a new preview")
            i=classify(w,body["intent"])
            fresh=_plan(w,i,self.library)
            fresh["expected_world_revision"]=w.revision
            fresh["committed"]=False
            if fresh["status"]!="planned" or encode(fresh)!=encode(approved):
                raise Conflict("plan changed; prepare a new preview")
            if "fraying" in fresh:
                fraying.authorize(fresh["fraying"], self.fraying_limit)
            before=snapshot(w)
            base=w.revision
            expected=expected_state(before,i,fresh,base+1)
            ops=fresh["operations"]
            fingerprint=digest({"actor":actor,"base":base,"ops":ops})
            # An earlier raw event must never be accepted as an approved cast.
            if w.db.execute("SELECT 1 FROM events WHERE request_id=?",(request,)).fetchone():
                raise Conflict("request ID already occupied")
            receipt=w._commit_locked(request,actor,base,ops,fingerprint)
            if snapshot(w)!=expected or receipt["revision"]!=base+1 or w.revision!=base+1:
                raise Conflict("postcondition or preservation invariant failed")
            if "fraying" in fresh:
                receipt["fraying"] = fraying.record(w.db, receipt["revision"], preview_id,
                                                    fresh["fraying"], self.fraying_limit)
            projection=None
            if i.capability=="crack_material":
                projection=self.projections.enqueue(receipt["revision"],i.subject,fresh["representation"],self.library)
            w.db.execute("UPDATE imago_previews SET committed_revision=? WHERE id=?",(receipt["revision"],preview_id))
            return {**receipt,"status":"committed","preview_id":preview_id,
                    "manifestation":"pending_projection" if projection else "not_integrated",
                    **({"projection":projection} if projection else {})}
