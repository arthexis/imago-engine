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


SLOTS=16
SMALL_STACK=4

def install_manipulation(db):
    db.execute("""CREATE TABLE ordinary_item_slots(
        item TEXT PRIMARY KEY REFERENCES ordinary_carried(item) ON DELETE CASCADE,
        slot INTEGER NOT NULL CHECK(slot>=0))""")
    db.execute("""CREATE TABLE ordinary_mobility(
        item TEXT PRIMARY KEY REFERENCES ordinary_visible(entity),
        friction INTEGER NOT NULL CHECK(friction BETWEEN 1 AND 2000))""")
    # Preserve existing ownership and hand loads; assign old inventory unique
    # slots without guessing equivalence or silently losing objects.
    for actor, in db.execute("SELECT DISTINCT actor FROM ordinary_carried ORDER BY actor"):
        rows=db.execute("""SELECT item FROM ordinary_carried WHERE actor=? AND item NOT IN
            (SELECT item FROM ordinary_hand_load) ORDER BY item""",(actor,)).fetchall()
        db.executemany("INSERT INTO ordinary_item_slots VALUES(?,?)",[(r[0],i) for i,r in enumerate(rows)])

def slot_for(game,actor,id,q):
    rows=game.db.execute("""SELECT s.slot,c.item,c.placement,v.label FROM ordinary_item_slots s
        JOIN ordinary_carried c ON c.item=s.item JOIN ordinary_visible v ON v.entity=c.item
        WHERE c.actor=? ORDER BY s.slot,c.item""",(actor,)).fetchall()
    occupied={}
    for row in rows:occupied.setdefault(row["slot"],[]).append(row)
    if q["size_scaled"]<=100:
        label=game._label(id)["label"]
        kind=game.w.entity(id)["kind"]
        for slot,group in occupied.items():
            if len(group)<SMALL_STACK and all(row["label"]==label and game.w.entity(row["item"])["kind"]==kind
                    and json.loads(row["placement"])["size_scaled"]<=100 for row in group):
                return slot
    for slot in range(SLOTS):
        if slot not in occupied:return slot
    raise Invalid("no inventory slot")

def mobility(game,op,revision):
    if set(op)!={"op","id","friction"}:raise Invalid("invalid mobility profile")
    from .ontology import identifier
    id=identifier(op["id"]);friction=op["friction"]
    if type(friction) is not int or not 1<=friction<=2000:raise Invalid("invalid friction")
    if not game._label(id) or game.w.entity(id)["kind"] not in ("object","item","furniture","book","key"):
        raise Invalid("object not movable")
    game._mass_grams(id)
    old=game.db.execute("SELECT friction FROM ordinary_mobility WHERE item=?",(id,)).fetchone()
    game.db.execute("INSERT INTO ordinary_mobility VALUES(?,?) ON CONFLICT(item) DO UPDATE SET friction=excluded.friction",(id,friction))
    return {"op":"ordinary.mobility","subjects":[id],"before":old[0] if old else None,"after":friction}

def slide(game,actor,p,id,position,revision):
    from .gameplay import bounds,gap_squared
    from .geometry import contains
    from .traversal import envelope,swept_overlap
    from .surfaces import Surfaces
    q,label=game._near(p,id)
    if held(game.db,actor) or stance(game.db,p["entity"])!="standing":raise Invalid("free hands and standing required")
    if q["size_scaled"] is None or q["size_scaled"]<=300 or q["layer"]!="objects" or not q["solid"]:
        raise Invalid("not a floor load")
    profile=game.db.execute("SELECT friction FROM ordinary_mobility WHERE item=?",(id,)).fetchone()
    if profile is None and not label["portable"]:raise Invalid("anchored or unreviewed object")
    friction=profile[0] if profile else 500
    mass=game._mass_grams(id)
    if mass*friction>game._capacity(actor)*1000:raise Invalid("insufficient force")
    if Surfaces(game).support(id) or game.db.execute("SELECT 1 FROM ordinary_supported WHERE support=?",(id,)).fetchone() or game.db.execute("SELECT 1 FROM ordinary_postures WHERE support=?",(id,)).fetchone():
        raise Invalid("occupied or supported object")
    if vector(q["position"])[2]!=vector(p["position"])[2]:raise Invalid("floor load required")
    new=vector(position);delta=sub(new,vector(p["position"]))
    if delta[2] or sum(abs(v) for v in delta)!=1000 or sum(v!=0 for v in delta)!=1:
        raise Invalid("one cardinal tile required")
    pb,qb=bounds(p),bounds(q)
    if overlaps(pb,qb) or gap_squared(pb,qb)>REACH["standing"]**2:raise Invalid("grip unavailable")
    # Both translate by exactly the same displacement. Relative positions
    # remain unchanged; exclude only the pair from each other's sweep.
    for obj,b,other in ((p,pb,id),(q,qb,p["entity"])):
        end=(add(b[0],delta),add(b[1],delta))
        if not contains(game.g._bounds(game.g._frame(p["frame"])),end):raise Invalid("slide outside frame")
        for eid,obstacle in game.t._obstacles(p["frame"],p["plane"],envelope(b,end),obj["entity"]):
            if eid!=other and swept_overlap(b,delta,obstacle):raise Invalid("slide obstructed")
        # Also reject non-solid loose objects at the destination.
        if obj is q:
            items=game.g.query(p["frame"],p["plane"],metres(end[0]),metres(end[1]),layers=["objects"],limit=128)
            if items["truncated"] or any(v["entity"]!=id for v in items["items"]):raise Invalid("slide destination occupied")
    changes=[]
    for obj in (q,p):
        change=game.t._relocate(obj,p["frame"],add(vector(obj["position"]),delta),obj["yaw"],revision,"ordinary.slide")
        if change:changes.append(change)
    return {"op":"ordinary.slide","subjects":[actor,p["entity"],id,p["frame"]],
            "effects":changes,"friction":friction,"mass_grams":mass}


def inventory_slots(game,actor):
    """Trusted projection; stable slot positions and per-item identities."""
    rows=game.db.execute("""SELECT s.slot,c.item,v.label FROM ordinary_item_slots s
        JOIN ordinary_carried c ON c.item=s.item JOIN ordinary_visible v ON v.entity=c.item
        WHERE c.actor=? ORDER BY s.slot,c.item""",(actor,)).fetchall()
    result={}
    for row in rows:
        result.setdefault(row["slot"],[]).append({"id":row["item"],"label":row["label"]})
    return [{"slot":slot,"items":items} for slot,items in result.items()]
