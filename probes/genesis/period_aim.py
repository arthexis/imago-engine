"""Bounded read-only map13 floor descriptions and analogue observations."""
import math
import re
from imago_engine.gameplay import bounds,center,MAX_VIEW
from imago_engine.geometry import add,sub,overlaps
from imago_engine.ontology import Invalid
from imago_engine.postures import eye,stance
from imago_engine.traversal import envelope,swept_overlap
from probes.genesis.period_art import material
from probes.genesis.map_contract import PERIOD_ROOMS

GROUND={"here":(0,0),"right":(1,0),"down":(0,1),"left":(-1,0),"up":(0,-1),
        "ur":(1,-1),"ul":(-1,-1),"dr":(1,1),"dl":(-1,1)}
MATERIAL=("parquet","wood boards","terrazzo","linoleum","glazed tile","exposed aggregate")
LOOK_LIMIT=3500


def _context(game,actor,context):
    body=game._body(actor,context)
    if body["frame"] not in PERIOD_ROOMS:
        raise Invalid("unsupported period frame")
    return body


def _visible(game,p):
    rows=game.db.execute("""SELECT p.entity FROM spatial_placements p JOIN ordinary_visible v
                            ON p.entity=v.entity AND p.frame=? WHERE p.plane='physical'
                            ORDER BY p.entity LIMIT ?""",(p["frame"],MAX_VIEW+1)).fetchall()
    if len(rows)>MAX_VIEW:raise Invalid("ordinary view budget exceeded")
    for (name,) in rows:
        if name==p["entity"]:continue
        try: q,label=game._view_target(p,name)
        except Invalid:continue
        yield name,q,label["label"]


def _ray_hit(origin,direction,box):
    # Intersect the horizontal projection of a real world object, not an
    # oversized sprite rectangle. _view_target already fences physical LOS.
    near,far=0.,LOOK_LIMIT
    for a in range(2):
        if abs(direction[a])<1e-12:
            if not box[0][a]<=origin[a]<=box[1][a]:
                return None
            continue
        edge=sorted((box[i][a]-origin[a])/direction[a] for i in range(2))
        near=max(near,edge[0]);far=min(far,edge[1])
        if near>far or far<=0:return None
    return near


def ray(game,actor,context,target):
    m=re.fullmatch(r"aim\.ray(0|[1-9][0-9]{0,3})",target)
    if not m or int(m[1])>=3600:raise Invalid("invalid aim bearing")
    p=_context(game,actor,context)
    a=int(m[1])*math.pi/1800
    direction=math.cos(a),math.sin(a)
    origin=eye(game.db,p)
    hits=[]
    for name,q,_ in _visible(game,p):
        distance=_ray_hit(origin,direction,bounds(q))
        if distance is not None:
            hits.append((distance,name))
    if not hits:return None
    distance,name=min(hits)
    return name,max(1,round(distance/1000))


def ground(game,actor,context,target):
    key=target.removeprefix("ground.")
    if key not in GROUND:raise Invalid("invalid ground direction")
    p=_context(game,actor,context)
    room=p["frame"]
    x,y,_=center(bounds(p));dx,dy=GROUND[key]
    cx,cy=x//1000+dx,y//1000+dy
    _,w,h=PERIOD_ROOMS[room]
    if not (0<=cx<w and 0<=cy<h):
        return "You cannot see the floor that way."
    dest=(cx*1000+500,cy*1000+500,40)
    start=(x,y,40)
    point=(start,add(start,(1,1,1))); end=(dest,add(dest,(1,1,1)))
    for id,box in game.t._obstacles(room,"physical",envelope(point,end),p["entity"]):
        if game.g.placement(id)["layer"]=="architecture" and swept_overlap(point,sub(dest,start),box):
            return "You cannot see the floor that way."
    names=[]
    cell=((cx*1000,cy*1000,0),((cx+1)*1000,(cy+1)*1000,60))
    for _,q,label in _visible(game,p):
        if q["layer"]=="objects" and overlaps(cell,bounds(q)) and label not in names:
            names.append(label)
    description="The floor is "+MATERIAL[material(room,cx,cy)]+"."
    if names:
        description+=" Above it: "+", ".join(names[:2])+"."
    if key=="here":
        description+="\nYou are "+("standing over it." if stance(game.db,p["entity"])=="standing" else "above it.")
    return description
