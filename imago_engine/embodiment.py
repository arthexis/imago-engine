"""Genesis embodiment and progressive component identity.

Only trusted operator operations are wired today. Controller records are
bindings of opaque principals, not accounts, credentials, or magic authority.
No new magic capability is registered by this module.
"""
import hashlib
from .ontology import Invalid,identifier,property_value
from .geometry import Geometry

HUMAN="human.body.v1"
# Reviewed versioned slots; no arbitrary input definition or recursive
# materialization. No implied geometry, organ independence, or spell access.
SLOTS={
    HUMAN:{"heart":"organ","left.hand":"limb","right.hand":"limb","brain":"organ"},
    "book.v1":{f"page.{i}":"page" for i in range(1,33)},
    "oak-door.v1":{"hinge.upper":"hinge","hinge.lower":"hinge"},
}
PATTERN_KINDS={HUMAN:("body",),"book.v1":("book",),"oak-door.v1":("door",)}
SCHEMA=(
    """CREATE TABLE embodiment_actors(
        actor TEXT PRIMARY KEY REFERENCES entities(id),
        body TEXT NOT NULL UNIQUE REFERENCES entities(id),
        mind TEXT UNIQUE REFERENCES entities(id),
        soul TEXT UNIQUE REFERENCES entities(id),
        species TEXT NOT NULL CHECK(species='human'))""",
    """CREATE TABLE initial_minds(
        mind TEXT PRIMARY KEY REFERENCES entities(id),
        origin_actor TEXT NOT NULL UNIQUE REFERENCES embodiment_actors(actor))""",
    """CREATE TABLE natural_souls(
        soul TEXT PRIMARY KEY REFERENCES entities(id),
        origin_actor TEXT NOT NULL UNIQUE REFERENCES embodiment_actors(actor),
        origin_body TEXT NOT NULL REFERENCES entities(id),
        provenance TEXT NOT NULL)""",
    """CREATE TABLE embodiment_controllers(
        id TEXT PRIMARY KEY, mode TEXT NOT NULL CHECK(mode IN ('npc','player')),
        principal TEXT UNIQUE,
        CHECK((mode='npc' AND principal IS NULL) OR (mode='player' AND principal IS NOT NULL)))""",
    """CREATE TABLE actor_control(
        actor TEXT PRIMARY KEY REFERENCES embodiment_actors(actor),
        controller TEXT NOT NULL UNIQUE REFERENCES embodiment_controllers(id),
        generation INTEGER NOT NULL CHECK(generation>=1),
        selectable INTEGER NOT NULL CHECK(selectable IN (0,1)))""",
    """CREATE TABLE component_instances(
        owner TEXT NOT NULL REFERENCES entities(id),
        pattern TEXT NOT NULL, slot TEXT NOT NULL,
        component TEXT NOT NULL UNIQUE REFERENCES entities(id),
        PRIMARY KEY(owner,slot))""",
)
def install(db):
    for sql in SCHEMA:db.execute(sql)

def component_id(owner,pattern,slot):
    # Stable across replay/reopen, scoped to owner and immutable version.
    return "component."+hashlib.sha256("\0".join((owner,pattern,slot)).encode()).hexdigest()

def known(body,arcanum,name,value):
    p=body["aspects"][arcanum]["properties"].get(name,{})
    return p.get("state")=="known" and type(p.get("value")) is type(value) and p["value"]==value

class Embodiment:
    def __init__(self,world):self.w=world;self.db=world.db
    def _row(self,actor):
        row=self.db.execute("SELECT * FROM embodiment_actors WHERE actor=?",(identifier(actor),)).fetchone()
        if row is None:raise Invalid("unknown embodied actor")
        return row
    def _kind(self,id,kind):
        body=self.w.entity(id)
        if body["kind"]!=kind:raise Invalid("expected "+kind)
        return body
    def control(self,actor):
        self._row(actor)
        row=self.db.execute("""SELECT c.id AS controller,c.mode,c.principal,b.generation,b.selectable
          FROM actor_control b JOIN embodiment_controllers c ON c.id=b.controller WHERE b.actor=?""",(actor,)).fetchone()
        if row is None:raise Invalid("actor has no controller binding")
        return {"controller":row["controller"],"mode":row["mode"],"principal":row["principal"],
                "generation":row["generation"],"selectable":bool(row["selectable"])}
    def actor(self,actor):
        r=dict(self._row(actor));body=self.w.entity(r["body"])
        # State classification, not a simulated AI or promise of magical powers.
        if known(body,"life","alive",False):mode="dead"
        elif not known(body,"life","alive",True):mode="unknown"
        elif r["mind"] is None:mode="instinct"
        elif known(self.w.entity(r["mind"]),"mind","sentient",True):mode="volitional"
        else:mode="unknown"
        return {**r,"autonomy":mode,"control":self.control(actor)}
    def controlled_body(self,actor,*,controller,principal,generation):
        """Resolve a trusted adapter's already-authenticated controller context.

        This is a predicate only, not a remote auth mechanism or write API.
        A caller must revalidate under the same transaction as an action.
        """
        a=self.actor(actor);c=a["control"]
        identifier(controller)
        if principal is not None:identifier(principal)
        if type(generation) is not int or generation<1 or (
            c["controller"],c["principal"],c["generation"])!=(controller,principal,generation):
            raise Invalid("stale or unauthorized controller binding")
        if a["autonomy"]!="volitional":raise Invalid("actor lacks ordinary volitional control")
        return a["body"]
    def selectable(self,*,limit=64,after=None):
        """Trusted metadata query; never return hidden Mind/soul/geometry facts."""
        if type(limit) is not int or not 1<=limit<=128:raise Invalid("invalid selection limit")
        if after is not None:identifier(after)
        rows=list(self.db.execute("""SELECT a.actor FROM actor_control a
           JOIN embodiment_controllers c ON c.id=a.controller
           WHERE a.selectable=1 AND c.mode='npc' AND a.actor>?
           ORDER BY a.actor LIMIT ?""",(after or "",limit+1)))
        # Eligibility may change with physiology/Mind. No hidden facts are returned.
        return {"items":[{"actor":r[0]} for r in rows[:limit] if self.actor(r[0])["autonomy"]=="volitional"],
                "next_after":rows[limit-1][0] if len(rows)>limit else None}
    def component(self,owner,slot):
        body=self.w.entity(owner)
        identifier(slot)
        if body["pattern"] not in SLOTS or body["kind"] not in PATTERN_KINDS[body["pattern"]] or slot not in SLOTS[body["pattern"]]:
            raise Invalid("unknown reviewed component slot")
        row=self.db.execute("SELECT component FROM component_instances WHERE owner=? AND slot=?",(owner,slot)).fetchone()
        return row[0] if row else None
    def managed_component(self,id):
        return self.db.execute("SELECT 1 FROM component_instances WHERE component=?",(id,)).fetchone() is not None
    def _touch(self,ids,revision):
        for id in sorted(set(x for x in ids if x is not None)):
            self.w._touch(self.w.entity(id),revision)
    def _change(self,op,subjects,before,after,**extra):
        return {"op":op,"subjects":sorted(set(x for x in subjects if x is not None)),
                "before":before,"after":after,**extra}
    def apply(self,op,revision):
        if not self.db.in_transaction:raise Invalid("embodiment requires world transaction")
        action=op["op"]
        if action=="embodiment.bind":
            if set(op)!={"op","actor","body","mind","controller","selectable"}:raise Invalid("invalid embodiment binding")
            actor,body,mind,controller=op["actor"],op["body"],op["mind"],identifier(op["controller"])
            self._kind(actor,"actor");b=self._kind(body,"body")
            if b["pattern"]!=HUMAN or not known(b,"life","alive",True) or not known(b,"life","organic_origin","human"):
                raise Invalid("Genesis requires reviewed living human body")
            if mind is not None:
                m=self._kind(mind,"mind")
                if not known(m,"mind","sentient",True):raise Invalid("initial Mind must be sentient")
            if type(op["selectable"]) is not bool or (op["selectable"] and mind is None):
                raise Invalid("invalid selection eligibility")
            if (self.db.execute("SELECT 1 FROM embodiment_actors WHERE actor=? OR body=? OR mind=?",(actor,body,mind)).fetchone()
                or self.db.execute("SELECT 1 FROM initial_minds WHERE mind=?",(mind,)).fetchone()):
                raise Invalid("actor, body or Mind already bound")
            if self.db.execute("SELECT 1 FROM embodiment_controllers WHERE id=?",(controller,)).fetchone():
                raise Invalid("controller already registered")
            self.db.execute("INSERT INTO embodiment_actors VALUES(?,?,?,NULL,'human')",(actor,body,mind))
            if mind is not None:self.db.execute("INSERT INTO initial_minds VALUES(?,?)",(mind,actor))
            self.db.execute("INSERT INTO embodiment_controllers VALUES(?,'npc',NULL)",(controller,))
            self.db.execute("INSERT INTO actor_control VALUES(?,?,1,?)",(actor,controller,int(op["selectable"])))
            self._touch((actor,body,mind),revision)
            return self._change(action,(actor,body,mind),None,self.actor(actor))
        if action=="embodiment.recognize_soul":
            if set(op)!={"op","actor","soul","origin","provenance"}:raise Invalid("invalid natural soul registration")
            actor=op["actor"];soul=identifier(op["soul"]);a=self.actor(actor)
            # Recognize pre-existing natural history, never an ordinary spell or
            # automatic consequence of making/binding a body or creating a Mind.
            prov=op["provenance"]
            if op["origin"]!="natural_development" or not isinstance(prov,str) or not prov.strip() or len(prov)>256 or any(ord(c)<32 for c in prov):
                raise Invalid("documented naturally developed soul required")
            if not known(self.w.entity(a["body"]),"life","alive",True) or a["species"]!="human":
                raise Invalid("natural soul recognition requires living human")
            if a["soul"] is not None or self.db.execute("SELECT 1 FROM natural_souls WHERE origin_actor=? OR soul=?",(actor,soul)).fetchone():
                raise Invalid("soul already recognized; cannot clone or replace")
            created=self.w._apply({"op":"create","id":soul,"kind":"soul"},revision,_embodiment_internal=True)
            self.db.execute("INSERT INTO natural_souls VALUES(?,?,?,?)",(soul,actor,a["body"],prov))
            self.db.execute("UPDATE embodiment_actors SET soul=? WHERE actor=?",(soul,actor))
            self._touch((actor,a["body"]),revision)
            return self._change(action,(actor,a["body"],soul),a,self.actor(actor),created=created["after"],
                                natural_origin={"actor":actor,"body":a["body"],"provenance":prov})
        if action=="embodiment.detach":
            if set(op)!={"op","actor","aspect"} or op["aspect"] not in ("mind","soul"):
                raise Invalid("invalid embodiment detachment")
            actor=op["actor"];aspect=op["aspect"];a=self.actor(actor);old=a[aspect]
            if old is None:return None
            # Existing detached entities and origin records remain intact; no
            # destruction, transfer, replacement, or restoration API yet.
            self.db.execute("UPDATE embodiment_actors SET "+aspect+"=NULL WHERE actor=?",(actor,))
            if aspect=="mind":
                self.db.execute("UPDATE actor_control SET selectable=0,generation=generation+1 WHERE actor=?",(actor,))
            self._touch((actor,a["body"],old),revision)
            return self._change(action,(actor,a["body"],old),a,self.actor(actor),aspect=aspect)
        if action=="embodiment.claim":
            if set(op)!={"op","actor","controller","principal","generation"}:raise Invalid("invalid controller claim")
            actor=op["actor"];controller=identifier(op["controller"]);principal=identifier(op["principal"])
            a=self.actor(actor);c=a["control"]
            if (type(op["generation"]) is not int or op["generation"]!=c["generation"] or c["mode"]!="npc"
                or not c["selectable"] or a["autonomy"]!="volitional"):
                raise Invalid("actor no longer eligible for selection")
            if self.db.execute("SELECT 1 FROM embodiment_controllers WHERE id=? OR principal=?",(controller,principal)).fetchone():
                raise Invalid("controller or principal already registered")
            self.db.execute("INSERT INTO embodiment_controllers VALUES(?,'player',?)",(controller,principal))
            self.db.execute("UPDATE actor_control SET controller=?,generation=generation+1,selectable=0 WHERE actor=?",(controller,actor))
            # No body/Mind/soul/position/stat mutation on claim. Controller change
            # is its own event; only actor ledger revision changes.
            self._touch((actor,),revision)
            return self._change(action,(actor,),c,self.control(actor))
        if action=="embodiment.component":
            if set(op)!={"op","owner","slot","arcanum","practice"}:raise Invalid("invalid component request")
            owner,slot=identifier(op["owner"]),identifier(op["slot"])
            body=self.w.entity(owner);pattern=body["pattern"]
            existing=self.component(owner,slot)
            # This is a reviewed authoring gate, not player spell authorization.
            # Exact tabletop thresholds remain deferred; only explicit advanced
            # Patterning in this prototype can materialize an independent part.
            required="life" if pattern==HUMAN else "matter"
            if op["arcanum"]!=required or op["practice"]!="patterning":
                raise Invalid("advanced reviewed component resolution required")
            if existing is not None:return None
            id=component_id(owner,pattern,slot);kind=SLOTS[pattern][slot]
            created=self.w._apply({"op":"create","id":id,"kind":kind,"pattern":pattern+".component"},revision)
            self.db.execute("INSERT INTO component_instances VALUES(?,?,?,?)",(owner,pattern,slot,id))
            self.db.execute("INSERT INTO relations VALUES(?,?,?)",(id,"part_of",owner))
            self._touch((owner,),revision)
            return self._change(action,(owner,id),None,{"owner":owner,"pattern":pattern,"slot":slot,
                                 "component":created["after"],"relation":[id,"part_of",owner]})
        raise Invalid("unsupported embodiment operation")
