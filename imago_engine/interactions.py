"""Versioned ordinary contextual affordances; no executable author text.

Look is read-only, distinct from interaction. Native event/facing selection
supplies a target; no global enumeration or client-provided action definitions.
"""
from .ontology import Invalid,identifier
from .geometry import vector,contains,overlaps
from .genesis import Genesis,effective_dots
from .surfaces import Surfaces
from .postures import Postures,stance,clearance

CATALOG="ordinary.context.v1"
COMMANDS={
    "open":{"label":"Open","parameters":[]},
    "close":{"label":"Close","parameters":[]},
    "traverse":{"label":"Enter","parameters":[]},
    "take":{"label":"Take","parameters":[]},
    "read":{"label":"Read","parameters":[]},
    "eat":{"label":"Eat","parameters":[]},
    "drink":{"label":"Drink","parameters":[]},
    "refill":{"label":"Refill","parameters":[]},
    "talk":{"label":"Talk","parameters":[]},
    "operate":{"label":"Use","parameters":[]},
    "drop":{"label":"Drop","parameters":["position"]},
    "place_on":{"label":"Place on","parameters":["support"]},
    "sit":{"label":"Sit","parameters":[]},
    "lie":{"label":"Lie down","parameters":[]},
}
PROFILES={
    "none":(None,None),
    "book.read.v1":("book","read"),
    "watch.read.v1":("object","read"),
    "person.greeting.v1":("body","talk"),
    "computer.use.v1":("object","operate"),
    "radio.1967.v1":("object","operate"),
    "stove.no_gas.v1":("object","operate"),
}
# Reviewed example of a deterministic ordinary competence check, not a
# tabletop dice resolver or a global rule for all computer use.
CHECKS={"computer.use.v1":{"skill":"computer","minimum_dots":2}}
SCHEMA=(
    """CREATE TABLE ordinary_descriptions(
        entity TEXT PRIMARY KEY REFERENCES ordinary_visible(entity),
        description TEXT NOT NULL, profile TEXT NOT NULL,
        response TEXT, CHECK(length(description) BETWEEN 1 AND 512))""",
)
def install(db):
    for sql in SCHEMA:db.execute(sql)
def bounded_text(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 for c in value):
        raise Invalid("invalid ordinary text")
    return value.strip()
def state(body,a,p):
    field=body["aspects"][a]["properties"].get(p,{})
    return field.get("value") if field.get("state")=="known" else None

class Interactions:
    def __init__(self,game):self.game=game;self.w=game.w;self.db=game.db
    def details(self,id):
        return self.db.execute("SELECT description,profile,response FROM ordinary_descriptions WHERE entity=?",(id,)).fetchone()
    def configure(self,op,revision):
        if set(op)!={"op","id","description","profile","response"}:raise Invalid("invalid description definition")
        id=identifier(op["id"]);body=self.w.entity(id);profile=op["profile"]
        if not isinstance(profile,str) or profile not in PROFILES or not self.game._label(id):
            raise Invalid("unreviewed ordinary profile")
        kind,action=PROFILES[profile]
        if kind is not None and body["kind"]!=kind:raise Invalid("profile incompatible with object kind")
        description=bounded_text(op["description"],512)
        response=bounded_text(op["response"],512) if action else None
        if action is None and op["response"] is not None:raise Invalid("description-only profile cannot execute")
        after={"description":description,"profile":profile,"response":response}
        row=self.details(id);before=dict(row) if row else None
        if before==after:return None
        self.db.execute("""INSERT INTO ordinary_descriptions VALUES(?,?,?,?)
          ON CONFLICT(entity) DO UPDATE SET description=excluded.description,profile=excluded.profile,response=excluded.response""",
          (id,description,profile,response))
        self.w._touch(body,revision)
        return {"op":"ordinary.describe","subjects":[id],"before":before,"after":after}
    def target(self,actor,p,id):
        """Perceptible map object or item actually carried by this actor."""
        identifier(id)
        if id==p["entity"]:raise Invalid("target unavailable")
        label=self.game._label(id)
        if not label:raise Invalid("target unavailable")
        if self.db.execute("SELECT 1 FROM ordinary_carried WHERE item=? AND actor=?",(id,actor)).fetchone():
            return self.w.entity(id),label,None,True
        try:q,_=self.game._view_target(p,id)
        except Invalid:
            # The reverse face of a door is an authored affordance; no remote
            # target or destination is revealed by the Look result.
            try:_,q=self.game._gate_near(p,id)
            except Invalid:raise Invalid("target unavailable") from None
        return self.w.entity(id),label,q,False
    def look(self,actor,id,*,context,role):
        if role!="adapter":raise Invalid("trusted gameplay adapter required")
        with self.w.tx():
            p=self.game._body(actor,context)
            body,label,_,carried=self.target(actor,p,id);d=self.details(id)
            result={"id":id,"label":label["label"],"kind":body["kind"],
                    "description":d["description"] if d else label["label"],
                    "carried":carried}
            if d and d["profile"]=="watch.read.v1":
                from .consumption import watch_text
                if carried:result["description"]+=" It reads "+watch_text(self.w)+"."
                else:
                    try:self.game._near(p,id)
                    except Invalid:pass
                    else:result["description"]+=" It reads "+watch_text(self.w)+"."
            supply=self.db.execute("SELECT portions FROM ordinary_consumables WHERE item=?",(id,)).fetchone()
            source=self.db.execute("SELECT units FROM ordinary_water_sources WHERE item=?",(id,)).fetchone()
            if source:result["description"]+=" It has water." if source[0] else " It is empty."
            if supply:result["description"]+=" Empty." if not supply[0] else " Portions remaining: "+str(supply[0])+"."
            profile=Surfaces(self.game).profile(id)
            if profile is not None:result["surface"]=profile
            if clearance(self.db,id) is not None:result["has_clearance"]=True
            if body["kind"]=="door" and id!="stairs.exit":
                opened=state(body,"space","traversable")
                result["door_state"]="open" if opened is True else "closed" if opened is False else "unknown"
                # Reviewed visible condition vocabulary, no numeric integrity,
                # hidden arcana, internal relations or exact physical values.
                condition=state(body,"matter","condition")
                if condition in ("intact","cracked","broken"):result["condition"]=condition
            return {"revision":self.w.revision,"object":result}
    def take_check(self,actor,p,id):
        q,label=self.game._near(p,id)
        if not label["portable"] or q["layer"]!="objects" or q["size_scaled"] is None or q["size_scaled"]>300:
            raise Invalid("item not portable")
        from .carrying import held,load_box
        load=held(self.db,actor)
        if load:raise Invalid("hands occupied")
        if q["size_scaled"]>200:
            if stance(self.db,p["entity"])!="standing":raise Invalid("stand to lift a hand load")
            # Ignore the item being lifted itself, but not other solid objects.
            from .gameplay import bounds
            from .geometry import contains
            b=load_box(p,q)
            if not contains(self.game.g._bounds(self.game.g._frame(p["frame"])),b):raise Invalid("hand load outside frame")
            for eid,obstacle in self.game.t._obstacles(p["frame"],p["plane"],b,p["entity"]):
                if eid!=id and overlaps(b,obstacle):raise Invalid("hand load obstructed")
        if q["size_scaled"]<=200:
            from .carrying import slot_for
            slot_for(self.game,actor,id,q)
        items=self.game.inventory(actor);mass=self.game._mass_grams(id)
        from .gameplay import MAX_ITEMS
        if len(items)>=MAX_ITEMS or mass+sum(self.game._mass_grams(v["id"]) for v in items)>self.game._capacity(actor):
            raise Invalid("carrying capacity exceeded")
        return q
    def gate_check(self,p,id):
        gate,placed=self.game._gate_near(p,id)
        from .gameplay import bounds
        if not overlaps(bounds(placed),(vector(gate["source_lower"]),vector(gate["source_upper"]))):
            raise Invalid("door mapping unavailable")
        opened=state(self.w.entity(id),"space","traversable")
        if type(opened) is not bool:raise Invalid("unknown door state")
        return gate,placed,opened
    def profile_action(self,actor,p,id,action):
        body,_,_,carried=self.target(actor,p,id);d=self.details(id)
        if not d or PROFILES.get(d["profile"])!=(body["kind"],action):
            raise Invalid("interaction unavailable")
        if not carried:
            self.game._near(p,id)
        elif action!="read":raise Invalid("interaction unavailable while carried")
        if d["profile"]=="watch.read.v1":
            from .consumption import watch_text
            return {"message":watch_text(self.w)}
        if action=="talk":
            if state(body,"life","alive") is not True:raise Invalid("person unavailable")
            # A greeting is a reviewed, literal fixture line, not Mind access.
            row=self.db.execute("SELECT actor FROM embodiment_actors WHERE body=?",(id,)).fetchone()
            if row is None or self.game.e.actor(row[0])["autonomy"]!="volitional":
                raise Invalid("person unavailable")
        if d["profile"]=="stove.no_gas.v1":return {"result":"failure","message":d["response"]}
        if d["profile"]=="radio.1967.v1":
            from .period1967 import radio_report,state as visit_state
            if id!="living.radio" or not visit_state(self.db):
                raise Invalid("station unavailable")
            return {"result":"success","message":radio_report(self.db,d["response"])}
        if action=="operate":
            sheet=Genesis(self.w).sheet(actor)
            if sheet is None:raise Invalid("character sheet required")
            check=CHECKS[d["profile"]]
            success=effective_dots(sheet["skills"][check["skill"]],scale=sheet["scale"])>=check["minimum_dots"]
            return {"result":"success" if success else "failure",
                    "message":d["response"] if success else "You cannot work out how to use it."}
        return {"message":d["response"]}
    def menu(self,actor,id,*,context,role):
        if role!="adapter":raise Invalid("trusted gameplay adapter required")
        with self.w.tx():
            p=self.game._body(actor,context)
            body,label,_,carried=self.target(actor,p,id);available=[]
            if carried:
                if stance(self.db,p["entity"]) not in ("seated","lying"):available.append("drop")
                # Only expose placement if an actual nearby surface is usable.
                rows=self.db.execute("""SELECT s.entity FROM ordinary_surfaces s
                    JOIN spatial_placements p ON p.entity=s.entity
                    WHERE p.frame=? AND s.profile=\'tabletop\' ORDER BY s.entity LIMIT 129""",(p["frame"],)).fetchall()
                if len(rows)>128:raise Invalid("surface search budget exceeded")
                for row in rows:
                    try:Surfaces(self.game).candidate(actor,p,id,row[0])
                    except Invalid:continue
                    available.append("place_on");break
            elif body["kind"]=="door":
                try:
                    gate,_,opened=self.gate_check(p,id)
                    if id!="stairs.exit":available.append("close" if opened else "open")
                    if id!="stairs.exit" and opened and stance(self.db,p["entity"])=="standing":
                        side="source" if p["frame"]==gate["source"] else "target"
                        from .gameplay import bounds
                        if contains((vector(gate[side+"_lower"]),vector(gate[side+"_upper"])),bounds(p)):
                            # Do not disclose the destination or its occupancy.
                            # Execution may still fail on current geometry.
                            available.append("traverse")
                except Invalid:pass
            elif label["portable"]:
                try:self.take_check(actor,p,id)
                except Invalid:pass
                else:available.append("take")
            if not carried:
                action={"seat":"sit","bed":"lie"}.get(Surfaces(self.game).profile(id))
                if action:
                    try:Postures(self.game).candidate(p,action,id)
                    except Invalid:pass
                    else:available.append(action)
            from .consumption import available as consumable_available
            for action in ("eat","drink"):
                try:consumable_available(self.game,actor,p,id,action)
                except Invalid:pass
                else:available.insert(0,action)
            from .consumption import refill_check
            try:refill_check(self.game,actor,p,id)
            except Invalid:pass
            else:available.insert(0,"refill")
            d=self.details(id)
            if d:
                _,action=PROFILES.get(d["profile"],(None,None))
                if action:
                    try:self.profile_action(actor,p,id,action)
                    except Invalid:pass
                    else:available.insert(0,action)
            return {"revision":self.w.revision,"catalog":CATALOG,"target":{"id":id,"label":label["label"]},
                    "commands":[{"id":CATALOG+"."+a,"label":COMMANDS[a]["label"],
                        "intent":{"action":a,"target":id},"parameters":COMMANDS[a]["parameters"][:]} for a in available]}
