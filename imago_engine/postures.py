"""Ordinary physical postures and reviewed hollow furniture collision primitives.

Integer millimetres; discrete stance transitions, not skeletal animation,
gravity, force simulation or magic. All mutations share the ordinary ledger.
"""
import json
from .ontology import Invalid, identifier
from .geometry import (vector, metres, load, mm, transformed_box, add, sub)

SCHEMA=(
    """CREATE TABLE ordinary_postures(
        body TEXT PRIMARY KEY REFERENCES entities(id),
        stance TEXT NOT NULL CHECK(stance IN ('crouched','seated','lying')),
        support TEXT REFERENCES ordinary_surfaces(entity),
        standing TEXT NOT NULL,
        CHECK((stance='crouched' AND support IS NULL) OR
              (stance IN ('seated','lying') AND support IS NOT NULL)))""",
    "CREATE UNIQUE INDEX ordinary_posture_support ON ordinary_postures(support) WHERE support IS NOT NULL",
    """CREATE TABLE ordinary_clearance(
        entity TEXT PRIMARY KEY REFERENCES ordinary_surfaces(entity),
        top_mm INTEGER NOT NULL CHECK(top_mm>0),
        leg_mm INTEGER NOT NULL CHECK(leg_mm>0))""",
)
REACH={"standing":1000,"crouched":750,"seated":800,"lying":500}

def install(db):
    for sql in SCHEMA:db.execute(sql)

def posture_row(db,body):
    return db.execute("SELECT * FROM ordinary_postures WHERE body=?",(body,)).fetchone()

def stance(db,body):
    row=posture_row(db,body)
    return row["stance"] if row else "standing"

def managed(db,entity):
    return db.execute("""SELECT 1 FROM ordinary_postures WHERE body=? OR support=?
        UNION ALL SELECT 1 FROM ordinary_clearance WHERE entity=? LIMIT 1""",
        (entity,entity,entity)).fetchone() is not None

def clearance(db,entity):
    return db.execute("SELECT top_mm,leg_mm FROM ordinary_clearance WHERE entity=?",
                      (entity,)).fetchone()

def collision_boxes(db,p):
    """A registered table has a top and four legs; otherwise use its AABB."""
    row=clearance(db,p["entity"])
    if row is None:
        return [(tuple(p["min_"+a] for a in "xyz"),
                 tuple(p["max_"+a] for a in "xyz"))]
    x,y,z=load(p["dimensions_mm"])
    top,leg=row["top_mm"],row["leg_mm"]
    if not 0<top<z or not 0<2*leg<min(x,y):
        raise Invalid("invalid registered furniture clearance")
    parts=[((0,0,z-top),(x,y,z))]
    for i in (0,x-leg):
        for j in (0,y-leg):
            parts.append(((i,j,0),(i+leg,j+leg,z-top)))
    return [transformed_box(b,load(p["position_mm"]),p["yaw"]) for b in parts]

def eye(db,p):
    from .gameplay import bounds,center
    lo,hi=bounds(p)
    x,y,_=center((lo,hi))
    ratio=70 if stance(db,p["entity"])=="lying" else 85
    return (x,y,lo[2]+(hi[2]-lo[2])*ratio//100)

class Postures:
    def __init__(self,game):
        self.game=game;self.w=game.w;self.db=game.db

    def state(self,p):
        row=posture_row(self.db,p["entity"])
        current=row["stance"] if row else "standing"
        return {"stance":current,"support":row["support"] if row else None,
                "eye_height":(eye(self.db,p)[2]-vector(p["position"])[2])/1000,
                "eye_z":eye(self.db,p)[2]/1000,"reach":REACH[current]/1000}

    def configure(self,op,revision):
        from .surfaces import Surfaces
        if set(op)!={"op","id","top","leg"}:raise Invalid("invalid clearance definition")
        id=identifier(op["id"]);p=self.game.g.placement(id)
        if Surfaces(self.game).profile(id)!="tabletop" or not p or not p["solid"]:
            raise Invalid("clearance requires solid registered tabletop")
        x,y,z=vector(p["dimensions"],positive=True)
        top,leg=mm(op["top"]),mm(op["leg"])
        if not 0<top<z or not 0<2*leg<min(x,y):
            raise Invalid("clearance dimensions invalid")
        old=clearance(self.db,id)
        if old:
            if tuple(old)==(top,leg):return None
            raise Invalid("clearance immutable")
        self.db.execute("INSERT INTO ordinary_clearance VALUES(?,?,?)",(id,top,leg))
        self.w._touch(self.w.entity(id),revision)
        return {"op":"ordinary.clearance","subjects":[id],"before":None,
                "after":{"top":top/1000,"leg":leg/1000}}

    def _shape(self,p,position,dimensions,yaw):
        from .gameplay import bounds
        b=transformed_box(((0,0,0),dimensions),position,yaw)
        self.game.t._clear(p["frame"],p["plane"],b,p["entity"])
        return {"position":metres(position),"dimensions":metres(dimensions),"yaw":yaw}

    def candidate(self,p,action,target=None):
        from .gameplay import bounds,gap_squared
        from .surfaces import Surfaces
        row=posture_row(self.db,p["entity"])
        current=row["stance"] if row else "standing"
        original=json.loads(row["standing"]) if row else {
            k:p[k] for k in ("position","dimensions","yaw","frame")}
        if action=="stand":
            if current=="standing" or target is not None:raise Invalid("already standing or invalid target")
            pos=vector(p["position"] if current=="crouched" else original["position"])
            if p["frame"]!=original["frame"]:raise Invalid("posture frame changed")
            shape=self._shape(p,pos,vector(original["dimensions"]),original["yaw"])
            return "standing",None,original,shape
        if current!="standing":raise Invalid("stand before changing posture")
        if p["layer"]!="inhabitants" or not p["solid"]:
            raise Invalid("posture requires physical solid body")
        if p["position"][2]!=self.game.g.frame(p["frame"])["lower"][2]:
            raise Invalid("posture requires floor-level body")
        x,y,z=vector(p["dimensions"],positive=True)
        if action=="crouch" and target is None:
            shape=self._shape(p,vector(p["position"]),(x,y,max(1,z*40//100)),p["yaw"])
            return "crouched",None,original,shape
        if action not in ("sit","lie") or target is None:raise Invalid("unsupported posture")
        target=identifier(target)
        wanted="seat" if action=="sit" else "bed"
        if Surfaces(self.game).profile(target)!=wanted:
            raise Invalid("incompatible furniture")
        if self.db.execute("SELECT 1 FROM ordinary_postures WHERE support=?",(target,)).fetchone():
            raise Invalid("furniture occupied")
        q,_=self.game._near(p,target)
        if not q["solid"] or q["layer"]!="objects":
            raise Invalid("furniture unavailable")
        lo,hi=bounds(q)
        if action=="sit":
            d=(x,y,max(1,z*55//100));angle=p["yaw"]
            if not 200<=hi[2]-vector(p["position"])[2]<=800:
                raise Invalid("seat height incompatible")
        else:
            d=(z,max(x,y),max(1,z*25//100))
            angle=0 if hi[0]-lo[0]>=hi[1]-lo[1] else 90
            if not 100<=hi[2]-vector(p["position"])[2]<=1000:
                raise Invalid("bed height incompatible")
        local=transformed_box(((0,0,0),d),(0,0,0),angle)
        pos=tuple((lo[i]+hi[i]-local[0][i]-local[1][i])//2 for i in range(2))+(hi[2],)
        b=transformed_box(((0,0,0),d),pos,angle)
        if any(b[0][i]<lo[i] or b[1][i]>hi[i] for i in range(2)):
            raise Invalid("body does not fit furniture")
        if gap_squared(bounds(p),b)>REACH["standing"]**2:
            raise Invalid("posture anchor out of reach")
        shape=self._shape(p,pos,d,angle)
        # Non-solid portable items are still physical obstructions to resting.
        items=self.game.g.query(p["frame"],p["plane"],metres(b[0]),metres(b[1]),
                                layers=["objects"],limit=128)
        if items["truncated"] or any(v["entity"]!=target for v in items["items"]):
            raise Invalid("posture anchor occupied")
        return ("seated" if action=="sit" else "lying"),target,original,shape

    def apply(self,actor,p,action,target,revision):
        current=self.state(p)
        new,support,standing,shape=self.candidate(p,action,target)
        changed=self.game.g.apply({"op":"geometry.place","id":p["entity"],
            "frame":p["frame"],"plane":p["plane"],"layer":p["layer"],
            "size_scaled":p["size_scaled"],"solid":p["solid"],
            "provenance":p["provenance"],**shape},revision)
        if new=="standing":
            self.db.execute("DELETE FROM ordinary_postures WHERE body=?",(p["entity"],))
        else:
            self.db.execute("INSERT INTO ordinary_postures VALUES(?,?,?,?)",
                            (p["entity"],new,support,json.dumps(standing,sort_keys=True)))
        subjects={actor,p["entity"],p["frame"]}
        for id in (current["support"],support):
            if id is not None:
                subjects.add(id);self.w._touch(self.w.entity(id),revision)
        self.w._touch(self.w.entity(actor),revision)
        return {"op":"ordinary.posture","subjects":sorted(subjects),"before":current,
                "after":self.state(self.game.g.placement(p["entity"])),"geometry":changed}

    def options(self,actor,*,context,role):
        if role!="adapter":raise Invalid("trusted gameplay adapter required")
        with self.w.tx():
            p=self.game._body(actor,context)
            action="crouch" if stance(self.db,p["entity"])=="standing" else "stand"
            intents=[]
            try:self.candidate(p,action)
            except Invalid:pass
            else:intents.append({"action":action})
            return {"revision":self.w.revision,"posture":self.state(p),"intents":intents}

    def look_under(self,actor,target,*,context,role):
        from .gameplay import bounds
        if role!="adapter":raise Invalid("trusted gameplay adapter required")
        with self.w.tx():
            p=self.game._body(actor,context)
            if stance(self.db,p["entity"])!="crouched":raise Invalid("crouch to inspect underneath")
            q,_=self.game._near(p,target)
            row=clearance(self.db,target)
            if row is None:raise Invalid("no reviewed underside")
            lo,hi=bounds(q);upper=(hi[0],hi[1],hi[2]-row["top_mm"])
            items=self.game.g.query(p["frame"],p["plane"],metres(lo),metres(upper),
                                    layers=["objects","inhabitants"],limit=128)
            if items["truncated"]:raise Invalid("underside search budget exceeded")
            visible=[]
            for v in items["items"]:
                id=v["entity"]
                if id in (target,p["entity"]):continue
                try:_,label=self.game._view_target(p,id)
                except Invalid:continue
                visible.append({"id":id,"label":label["label"]})
            return {"revision":self.w.revision,"target":target,
                    "clearance_height":(upper[2]-lo[2])/1000,"visible":visible}
