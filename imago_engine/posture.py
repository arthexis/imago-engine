"""Body occupancy postures. Abstract Size and biological identity are unchanged."""
import json
from .ontology import Invalid
from .geometry import vector,metres,transformed_box,contains

POSES=("standing","crouching","sitting","lying")
LABELS={"standing":"Stand up","crouching":"Crouch","sitting":"Sit on the floor","lying":"Lie down"}
IMMOBILE=("sitting","lying")

def install(db):
    db.execute("""CREATE TABLE body_postures(
        body TEXT PRIMARY KEY REFERENCES entities(id),
        pose TEXT NOT NULL CHECK(pose IN ('crouching','sitting','lying')),
        standing_mm TEXT NOT NULL)""")

def state(world,id):
    row=world.db.execute("SELECT pose,standing_mm FROM body_postures WHERE body=?",(id,)).fetchone()
    return row["pose"] if row else "standing"

def shape(standing,pose):
    w,d,h=standing
    if pose=="standing":return standing
    if pose=="crouching":return w,d,(h*60+99)//100
    if pose=="sitting":return w,d,(h*50+99)//100
    if pose=="lying":return h,d,(h*20+99)//100
    raise Invalid("unknown posture")

class Postures:
    def __init__(self,game):self.game=game;self.w=game.w;self.db=game.db
    def proposal(self,p,pose):
        from .embodiment import HUMAN
        from .gameplay import known,bounds
        from .traversal import envelope
        if not isinstance(pose,str) or pose not in POSES:raise Invalid("unknown posture")
        id=p["entity"];body=self.w.entity(id)
        if body["pattern"]!=HUMAN or known(body,"life","alive") is not True or p["layer"]!="inhabitants" or not p["solid"]:
            raise Invalid("living human posture required")
        old=self.db.execute("SELECT pose,standing_mm FROM body_postures WHERE body=?",(id,)).fetchone()
        current=old["pose"] if old else "standing"
        if pose==current:raise Invalid("already in requested posture")
        standing=tuple(json.loads(old["standing_mm"])) if old else vector(p["dimensions"],positive=True)
        if vector(p["dimensions"])!=shape(standing,current):
            raise Invalid("posture geometry changed")
        if (pose=="lying" or current=="lying") and p["yaw"]!=0:
            raise Invalid("horizontal pose currently requires zero frame yaw")
        dimensions=shape(standing,pose)
        pos=vector(p["position"]);new=transformed_box(((0,0,0),dimensions),pos,p["yaw"])
        # Conservative transition volume includes both old and new occupied
        # envelopes. A failed rise cannot clip into a ceiling.
        self.game.t._clear(p["frame"],p["plane"],envelope(bounds(p),new),id)
        support=None
        if pose!="standing":
            # Require a single authored, level, non-solid floor surface below
            # the entire footprint. No unsupported floating or bed climbing.
            rows=list(self.db.execute("""SELECT entity FROM spatial_placements
                WHERE frame=? AND plane=? AND layer='terrain' AND solid=0
                AND min_x<=? AND min_y<=? AND max_x>=? AND max_y>=?
                AND min_z<=? AND max_z>=? ORDER BY entity LIMIT 129""",
                (p["frame"],p["plane"],new[0][0],new[0][1],new[1][0],new[1][1],new[0][2],new[0][2])))
            if len(rows)>128:raise Invalid("support budget exceeded")
            floors=[r[0] for r in rows if self.w.entity(r[0])["kind"]=="floor"]
            if len(floors)!=1:raise Invalid("level floor support required")
            support=floors[0]
        return current,standing,dimensions,support
    def available(self,p):
        choices=[]
        for pose in POSES:
            try:self.proposal(p,pose)
            except Invalid:continue
            choices.append(pose)
        return choices
    def apply(self,p,pose,revision):
        current,standing,dimensions,support=self.proposal(p,pose)
        id=p["entity"]
        effect=self.game.g.apply({"op":"geometry.place","id":id,"frame":p["frame"],
            "plane":p["plane"],"layer":p["layer"],"position":p["position"],
            "dimensions":metres(dimensions),"yaw":p["yaw"],"size_scaled":p["size_scaled"],
            "solid":p["solid"],"provenance":p["provenance"]},revision)
        if pose=="standing":self.db.execute("DELETE FROM body_postures WHERE body=?",(id,))
        else:self.db.execute("""INSERT INTO body_postures VALUES(?,?,?)
            ON CONFLICT(body) DO UPDATE SET pose=excluded.pose""",(id,pose,json.dumps(standing)))
        return {"op":"ordinary.posture","subjects":sorted(set([id,p["frame"]]+([support] if support else []))),
                "before":current,"after":pose,"support":support,"geometry":effect}
