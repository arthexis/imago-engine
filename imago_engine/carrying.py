"""Ordinary inventory and one physically held load, independent of renderer."""
import json
from .ontology import Invalid
from .geometry import vector,metres,transformed_box,add,sub,overlaps
from .postures import stance,REACH

def install(db):
    db.execute("""CREATE TABLE ordinary_hand_load(
        actor TEXT PRIMARY KEY REFERENCES embodiment_actors(actor),
        item TEXT UNIQUE NOT NULL REFERENCES ordinary_carried(item) ON DELETE CASCADE)""")

def held(db,actor):
    row=db.execute("""SELECT c.item,c.placement FROM ordinary_hand_load h
        JOIN ordinary_carried c ON c.item=h.item AND c.actor=h.actor WHERE h.actor=?""",(actor,)).fetchone()
    return (row[0],json.loads(row[1])) if row else None

def held_body(db,body):
    row=db.execute("SELECT actor FROM embodiment_actors WHERE body=?",(body,)).fetchone()
    return held(db,row[0]) if row else None

def load_box(p,q):
    # Center load on torso, at chest height; facing is cosmetic in v1.
    lo,hi=(vector(v) for v in p["bounds"])
    local=transformed_box(((0,0,0),vector(q["dimensions"],positive=True)),(0,0,0),q["yaw"])
    pos=tuple((lo[i]+hi[i]-local[0][i]-local[1][i])//2 for i in range(2))+(lo[2]+(hi[2]-lo[2])//2,)
    return (add(local[0],pos),add(local[1],pos))

def movement_bounds(db,p):
    body=tuple(vector(v) for v in p["bounds"])
    load=held_body(db,p["entity"])
    if load is None:return body
    q=load_box(p,load[1])
    return tuple(min(a,b) for a,b in zip(body[0],q[0])),tuple(max(a,b) for a,b in zip(body[1],q[1]))

def drop_candidate(game,p,id,q,pos):
    from .gameplay import bounds,gap_squared
    d=vector(q["dimensions"],positive=True)
    b=transformed_box(((0,0,0),d),pos,q["yaw"])
    if gap_squared(bounds(p),b)>REACH[stance(game.db,p["entity"])]**2:
        raise Invalid("drop out of reach")
    if stance(game.db,p["entity"]) in ("seated","lying") or pos[2]!=vector(p["position"])[2]:
        raise Invalid("drop requires floor-level posture")
    game.t._clear(p["frame"],p["plane"],b,id)
    visible=game.g.query(p["frame"],p["plane"],metres(b[0]),metres(b[1]),layers=["objects"],limit=128)
    if visible["truncated"] or any(v["entity"]!=id for v in visible["items"]):
        raise Invalid("drop position occupied")

def nearby_drop(game,p,id,q,*,grid_only=False):
    old=vector(p["position"])
    # Deterministic adjacent cells; never overlap the body or teleport the item.
    offsets=((0,1000),(1000,0),(-1000,0),(0,-1000),(0,700),(700,0),(-700,0),(0,-700))
    for dx,dy in (offsets[:4] if grid_only else offsets):
        pos=(old[0]+dx,old[1]+dy,old[2])
        try:drop_candidate(game,p,id,q,pos)
        except Invalid:continue
        return metres(pos)
    raise Invalid("no free nearby floor position")
