"""Ordinary local gameplay, canonical actions and restricted presentation.

Trusted adapters resolve authenticated controller context outside this module.
No user-supplied role or principal is proof of authentication. Native RPG Maker
can present these actions without reimplementing its movement/UI systems.
"""
import hashlib
import json
from decimal import Decimal
from .ontology import Invalid,identifier,property_value
from .embodiment import Embodiment
from .genesis import Genesis,effective_dots
from .geometry import Geometry,vector,metres,add,sub,overlaps,transformed_box
from .traversal import Traversal,swept_overlap
from .routines import Routines
from .interactions import Interactions
from .surfaces import Surfaces
from .postures import Postures,stance,eye,REACH
from .carrying import held,drop_candidate,nearby_drop,slot_for,mobility,slide,inventory_slots

VERSION=1
REACH_MM=1000
MAX_ITEMS=16
MAX_VIEW=128
SCHEMA=(
    """CREATE TABLE ordinary_visible(
        entity TEXT PRIMARY KEY REFERENCES entities(id), label TEXT NOT NULL,
        portable INTEGER NOT NULL CHECK(portable IN (0,1)))""",
    """CREATE TABLE ordinary_carried(
        item TEXT PRIMARY KEY REFERENCES ordinary_visible(entity),
        actor TEXT NOT NULL REFERENCES embodiment_actors(actor),
        placement TEXT NOT NULL)""",
    "CREATE INDEX ordinary_carried_actor ON ordinary_carried(actor,item)",
)
def install(db):
    for sql in SCHEMA:db.execute(sql)
def encode(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
def digest(v):return hashlib.sha256(encode(v).encode()).hexdigest()
def gap_squared(a,b):
    return sum(max(0,p-y,x-q)**2 for x,y,p,q in zip(*a,*b))
def center(bounds):
    return tuple((x+y)//2 for x,y in zip(*bounds))
def bounds(p):return tuple(vector(v) for v in p["bounds"])
def known(body,a,p):
    value=body["aspects"][a]["properties"].get(p,{})
    return value.get("value") if value.get("state")=="known" else None

class Gameplay:
    def __init__(self,world):
        self.w=world;self.db=world.db;self.g=Geometry(world);self.t=Traversal(world);self.e=Embodiment(world)
    def carried(self,id):
        return self.db.execute("SELECT 1 FROM ordinary_carried WHERE item=?",(id,)).fetchone() is not None
    def _label(self,id):
        return self.db.execute("SELECT * FROM ordinary_visible WHERE entity=?",(identifier(id),)).fetchone()
    def _body(self,actor,context):
        if not isinstance(context,dict) or set(context)!={"controller","principal","generation"}:raise Invalid("invalid controller context")
        id=self.e.controlled_body(actor,**context)
        p=self.g.placement(id)
        if not p or p["plane"]!="physical":raise Invalid("ordinary physical body required")
        return p
    def _view_target(self,p,id):
        label=self._label(id)
        if not label:raise Invalid("target unavailable")
        other=self.g.placement(id)
        if not other or other["plane"]!="physical" or other["layer"]=="overhead" or other["frame"]!=p["frame"]:
            raise Invalid("target unavailable")
        # Conservative same-frame line from body center to visible target center.
        # Exact physical occlusion uses the semantic broad phase; no Twilight or
        # hidden blocker identity is returned by this adapter.
        origin=eye(self.db,p);dest=center(bounds(other))
        ray=(origin,add(origin,(1,1,1)));delta=sub(dest,origin)
        end=(dest,add(dest,(1,1,1)))
        from .traversal import envelope
        for eid,obstacle in self.t._obstacles(p["frame"],p["plane"],envelope(ray,end),p["entity"]):
            if eid!=id and swept_overlap(ray,delta,obstacle):raise Invalid("target unavailable")
        return other,label
    def _near(self,p,id):
        other,label=self._view_target(p,id)
        if gap_squared(bounds(p),bounds(other))>REACH[stance(self.db,p["entity"])]**2:raise Invalid("target out of reach")
        return other,label
    def _gate_near(self,p,id):
        label=self._label(id)
        if not label or self.w.entity(id)["kind"]!="door":raise Invalid("door unavailable")
        gate=self.t.portal(id);self.t._gate(id,gate["target"],open_required=False)
        placed=self.g.placement(id)
        if not placed or placed["frame"]!=gate["source"] or placed["plane"]!=p["plane"]:
            raise Invalid("door unavailable")
        if p["frame"]==gate["source"]:
            self._near(p,id)
        elif p["frame"]==gate["target"] and gate["bidirectional"]:
            # Reverse-side interaction requires standing in the authored
            # approach volume, not a remote action anywhere in the room.
            from .geometry import contains
            if not contains((vector(gate["target_lower"]),vector(gate["target_upper"])),bounds(p)):
                raise Invalid("door out of reach")
        else:raise Invalid("door unavailable")
        return gate,placed
    def _mass_grams(self,id):
        mass=known(self.w.entity(id),"matter","mass")
        if type(mass) not in (int,float):raise Invalid("portable item requires known kg mass")
        grams=Decimal(str(mass))*1000
        if not grams.is_finite() or grams<0 or grams>1000000 or grams!=grams.to_integral_value():
            raise Invalid("invalid portable mass")
        return int(grams)
    def inventory(self,actor):
        rows=list(self.db.execute("""SELECT c.item,v.label,s.slot FROM ordinary_carried c JOIN ordinary_visible v
            ON v.entity=c.item LEFT JOIN ordinary_item_slots s ON s.item=c.item
            WHERE c.actor=? ORDER BY s.slot IS NULL,s.slot,c.item LIMIT ?""",(actor,MAX_ITEMS+1)))
        if len(rows)>MAX_ITEMS:raise Invalid("inventory limit exceeded")
        return [{"id":r["item"],"label":r["label"]} for r in rows]
    def slots(self,actor,*,context,role):
        if role!="adapter":raise Invalid("trusted gameplay adapter required")
        with self.w.tx():
            self._body(actor,context)
            return inventory_slots(self,actor)
    def _capacity(self,actor):
        s=Genesis(self.w).sheet(actor)
        if not s:raise Invalid("character sheet required")
        # Provisional coarse capacity, not finalized Strength/encumbrance rules.
        return effective_dots(s["attributes"]["strength"])*10000
    def view(self,actor,*,context,role):
        if role!="adapter":raise Invalid("trusted gameplay adapter required")
        with self.w.tx():
            p=self._body(actor,context)
            frame=self.g.frame(p["frame"])
            rows=list(self.db.execute("""SELECT p.entity FROM spatial_placements p JOIN ordinary_visible v
                ON v.entity=p.entity WHERE p.frame=? AND p.plane='physical' AND p.layer<>'overhead'
                ORDER BY p.entity LIMIT ?""",(p["frame"],MAX_VIEW+1)))
            if len(rows)>MAX_VIEW:raise Invalid("ordinary view budget exceeded")
            visible=[]
            for r in rows:
                if r[0]==p["entity"]:continue
                try:q,label=self._view_target(p,r[0])
                except Invalid:continue
                item={"id":r[0],"label":label["label"],"kind":self.w.entity(r[0])["kind"],
                      "tile":self.g.tile(q["frame"],q["position"])}
                if item["kind"]=="door":
                    item["open"]=known(self.w.entity(r[0]),"space","traversable") is True
                visible.append(item)
            # Reverse-side portal is an event affordance, not disclosure of its
            # remote destination or any hidden semantic properties.
            gates=list(self.db.execute("""SELECT entity FROM spatial_portals WHERE target=? AND plane='physical'
                AND bidirectional=1 ORDER BY entity LIMIT ?""",(p["frame"],MAX_VIEW+1)))
            if len(gates)>MAX_VIEW:raise Invalid("ordinary portal view budget exceeded")
            for r in gates:
                try:gate,_=self._gate_near(p,r[0])
                except Invalid:continue
                if not any(v["id"]==r[0] for v in visible):
                    label=self._label(r[0]);visible.append({"id":r[0],"label":label["label"],"kind":"door",
                        "tile":self.g.tile(p["frame"],gate["target_lower"]),
                        "open":known(self.w.entity(r[0]),"space","traversable") is True})
            return {"revision":self.w.revision,"actor":actor,"frame":p["frame"],
                    "tile":self.g.tile(p["frame"],p["position"]),"grid":frame["tile"],
                    "visible":visible,"inventory":self.inventory(actor),"posture":Postures(self).state(p)}
    def apply(self,op,revision):
        """Called only inside a World ledger transaction."""
        if not self.db.in_transaction:raise Invalid("gameplay requires world transaction")
        if op.get("op") in ("ordinary.refillable","ordinary.water_source"):
            from .consumption import configure_refill
            return configure_refill(self,op,revision)
        if op.get("op")=="ordinary.consumable":
            from .consumption import configure
            return configure(self,op,revision)
        if op.get("op")=="ordinary.mobility":return mobility(self,op,revision)
        if op.get("op")=="ordinary.schedule":return Routines(self).configure(op,revision)
        if op.get("op")=="ordinary.describe":return Interactions(self).configure(op,revision)
        if op.get("op")=="ordinary.surface":return Surfaces(self).configure(op,revision)
        if op.get("op")=="ordinary.clearance":return Postures(self).configure(op,revision)
        if op.get("op")=="ordinary.present":
            if set(op)!={"op","id","label","portable"}:raise Invalid("invalid presentation registration")
            id=identifier(op["id"]);body=self.w.entity(id);label=op["label"]
            if not isinstance(label,str) or not label.strip() or len(label)>80 or any(ord(c)<32 for c in label) or type(op["portable"]) is not bool:
                raise Invalid("invalid public presentation")
            if body["kind"] not in ("body","character","door","wall","furniture","object","book","key","item"):
                raise Invalid("unsupported ordinary presentation kind")
            p=self.g.placement(id)
            if not p or p["plane"]!="physical" or p["layer"]=="overhead":raise Invalid("ordinary placement required")
            if op["portable"]:
                if body["kind"] not in ("object","book","key","item") or p["layer"]!="objects":raise Invalid("nonportable kind")
                self._mass_grams(id)
                if p["size_scaled"] is None or p["size_scaled"]>400:raise Invalid("portable size exceeds hand limit")
            old=self._label(id)
            if old:
                if (old["label"],bool(old["portable"]))==(label,op["portable"]):return None
                raise Invalid("presentation registration immutable in v1")
            self.db.execute("INSERT INTO ordinary_visible VALUES(?,?,?)",(id,label,int(op["portable"])))
            self.w._touch(body,revision)
            return {"op":"ordinary.present","subjects":[id],"before":None,"after":{"label":label,"portable":op["portable"]}}
        if op.get("op")!="ordinary.action" or set(op)!={"op","actor","context","intent","version"} or op["version"]!=VERSION:
            raise Invalid("invalid ordinary action envelope")
        actor=identifier(op["actor"]);p=self._body(actor,op["context"]);intent=op["intent"]
        if not isinstance(intent,dict):raise Invalid("invalid ordinary intent")
        action=intent.get("action")
        subjects={actor,p["entity"]};effect=None;outcome={"action":action,"status":"ok"}
        if action=="routine" and set(intent)=={"action","minute"}:
            effect=Routines(self).step(actor,p,op["context"],intent["minute"],revision)
            outcome["routine"]=effect["after"]
            if effect["action_effect"]:subjects.update(effect["action_effect"]["subjects"])
        elif ((action in ("crouch","stand") and set(intent)=={"action"}) or
              (action in ("sit","lie") and set(intent)=={"action","target"})):
            if held(self.db,actor):raise Invalid("release hand load before posture change")
            effect=Postures(self).apply(actor,p,action,intent.get("target"),revision)
            outcome["posture"]=effect["after"]
        elif action=="slide" and set(intent)=={"action","target","position"}:
            effect=slide(self,actor,p,identifier(intent["target"]),intent["position"],revision)
        elif action=="move" and set(intent)=={"action","position"}:
            effect=self.t.apply({"op":"geometry.move","id":p["entity"],"position":intent["position"]},revision)
        elif action in ("visit_invite","visit_fetch","visit_refuse","visit_return","visit_dismiss") and set(intent)=={"action","target"}:
            from .period1967 import choose
            effect,message=choose(self,actor,p,op["context"],action,intent["target"],revision)
            outcome["message"]=message
        elif action in ("open","close","traverse") and set(intent)=={"action","target"}:
            id=identifier(intent["target"]);gate,placed,current=Interactions(self).gate_check(p,id);subjects.add(id)
            if id=="stairs.exit" and action in ("open","close"):raise Invalid("stairs are not a door")
            if action=="traverse":
                if id=="stairs.exit" and actor=="sleeper.actor":raise Invalid("lower floors outside demo")
                effect=self.t.apply({"op":"geometry.traverse","id":p["entity"],"portal":id},revision)
            else:
                wanted=action=="open"
                if current==wanted:raise Invalid("door already in requested state")
                # Door model initially has no lock/key or hinge swing simulation.
                # A closed door must not be created inside a solid occupant.
                if current and not wanted:
                    for eid,obstacle in self.t._obstacles(placed["frame"],placed["plane"],bounds(placed),id):
                        if overlaps(bounds(placed),obstacle):raise Invalid("door obstructed")
                effect=self.w._apply({"op":"set","id":id,"arcanum":"space","property":"traversable",
                    "value":property_value("known",wanted,"ordinary.door.v1")},revision)
                outcome["open"]=wanted
        elif action=="inspect" and set(intent)=={"action","target"}:
            id=identifier(intent["target"]);q,label=self._near(p,id);subjects.add(id)
            outcome["object"]={"id":id,"label":label["label"],"kind":self.w.entity(id)["kind"]}
            if self.w.entity(id)["kind"]=="door":outcome["object"]["open"]=known(self.w.entity(id),"space","traversable") is True
        elif action=="pour_glass" and set(intent)=={"action","target"}:
            from .period1967 import options,SOURCE
            from .consumption import refill
            if intent["target"]!=SOURCE or "pour_glass" not in options(self,actor,p,SOURCE):raise Invalid("glass or jug unavailable")
            effect=refill(self,actor,p,"water.glass",revision)
            outcome.update({"item":"water.glass","message":"You tilt the jug and fill the glass.","portions":effect["after"]["portions"]})
        elif action=="refill" and set(intent)=={"action","target"}:
            from .consumption import refill
            id=identifier(intent["target"]);effect=refill(self,actor,p,id,revision)
            outcome.update({"item":id,"message":"You refill the bottle.","portions":effect["after"]["portions"]})
        elif action in ("eat","drink") and set(intent)=={"action","target"}:
            from .consumption import consume
            id=identifier(intent["target"]);effect=consume(self,actor,p,id,action,revision)
            outcome.update({"item":id,"message":"You drink." if action=="drink" else "You eat.","portions":effect["after"]["portions"]})
        elif action in ("read","talk","operate") and set(intent)=={"action","target"}:
            id=identifier(intent["target"]);subjects.add(id)
            outcome.update(Interactions(self).profile_action(actor,p,id,action))
            if action=="talk" and id=="neighbor.body":
                from .period1967 import state,set_phase
                visit=state(self.db)
                if visit:
                    if visit["phase"]!="chatting":raise Invalid("neighbor not available for chitchat")
                    set_phase(self.db,"chatting")
        elif action=="take" and set(intent)=={"action","target"}:
            id=identifier(intent["target"]);q=Interactions(self).take_check(actor,p,id);subjects.add(id)
            support=Surfaces(self).release(id,revision)
            if support is not None:subjects.add(support)
            self.db.execute("INSERT INTO ordinary_carried VALUES(?,?,?)",(id,actor,encode(q)))
            self.db.execute("DELETE FROM spatial_placements WHERE entity=?",(id,))
            mode="hands" if q["size_scaled"]>200 else "inventory"
            if mode=="hands":self.db.execute("INSERT INTO ordinary_hand_load VALUES(?,?)",(actor,id))
            else:self.db.execute("INSERT INTO ordinary_item_slots VALUES(?,?)",(id,slot_for(self,actor,id,q)))
            body=self.w.entity(id)
            body["aspects"]["space"]["properties"]["position"]=property_value("unknown",provenance="ordinary.carried.v1")
            self.w._touch(body,revision)
            effect={"op":"ordinary.take","subjects":[id,actor,q["frame"]],"before":q,"after":{"carried_by":actor,"mode":mode}}
            if support is not None:effect["previous_support"]=support
            outcome.update({"item":id,"mode":mode})
        elif action=="place_on" and set(intent)=={"action","target","support"}:
            id=identifier(intent["target"]);support=identifier(intent["support"])
            effect=Surfaces(self).place_on(actor,p,id,support,revision)
            outcome.update({"item":id,"support":support})
        elif ((action=="drop" and set(intent)=={"action","target","position"}) or
              (action=="drop_auto" and set(intent)=={"action","target"}) or
              (action=="drop_held" and set(intent)=={"action"})):
            load=held(self.db,actor) if action=="drop_held" else None
            if action=="drop_held" and load is None:raise Invalid("nothing held")
            id=identifier(load[0] if load else intent["target"]);subjects.add(id)
            row=self.db.execute("SELECT placement FROM ordinary_carried WHERE item=? AND actor=?",(id,actor)).fetchone()
            if row is None:raise Invalid("item not carried")
            q=json.loads(row[0]);pos=vector(intent["position"] if action=="drop" else nearby_drop(self,p,id,q))
            drop_candidate(self,p,id,q,pos)
            self.db.execute("DELETE FROM ordinary_carried WHERE item=?",(id,))
            effect=self.g.apply({"op":"geometry.place","id":id,"frame":p["frame"],"plane":p["plane"],
                "layer":q["layer"],"position":metres(pos),"dimensions":q["dimensions"],"yaw":q["yaw"],
                "size_scaled":q["size_scaled"],"solid":q["solid"],"provenance":q["provenance"]},revision)
            outcome["item"]=id
        else:raise Invalid("unsupported ordinary action")
        if effect:subjects.update(effect["subjects"])
        return {"op":"ordinary.action","subjects":sorted(subjects),"version":VERSION,"outcome":outcome,
                "effect":effect}
    def execute(self,request,actor,expected_revision,intent,*,context,role):
        if role!="adapter":raise Invalid("trusted gameplay adapter required")
        identifier(request);identifier(actor)
        if type(expected_revision) is not int or expected_revision<0 or not isinstance(intent,dict):
            raise Invalid("invalid ordinary request")
        op={"op":"ordinary.action","actor":actor,"context":context,"intent":intent,"version":VERSION}
        payload={"actor":actor,"base":expected_revision,"ops":[op]}
        if len(encode(payload).encode())>8192:raise Invalid("ordinary request too large")
        key="ordinary."+hashlib.sha256((actor+"\0"+request).encode()).hexdigest()
        with self.w.tx():
            self._body(actor,context)
            try:
                r=self.w._commit_locked(key,actor,expected_revision,[op],digest(payload))
            except Invalid:
                # The trusted ledger may contain semantic details, but player
                # error responses must not identify hidden blockers or entities.
                raise Invalid("ordinary action unavailable or stale") from None
            row=self.db.execute("SELECT actor,request_id,changes FROM events WHERE revision=?",(r["revision"],)).fetchone()
            changes=json.loads(row["changes"])
            if row["actor"]!=actor or row["request_id"]!=key or len(changes)!=1 or changes[0]["op"]!="ordinary.action":
                raise Invalid("ordinary receipt integrity failure")
            return {"revision":r["revision"],"duplicate":r["duplicate"],"outcome":changes[0]["outcome"]}
