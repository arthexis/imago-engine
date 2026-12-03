"""Reviewed native apartment projection. Fixed fixture, not arbitrary world export."""
import math
import re
from imago_engine.geometry import Geometry,vector,add,overlaps
from imago_engine.traversal import Traversal
from imago_engine.gameplay import known
from imago_engine.ontology import Invalid

ROOMS={"bedroom":(1,4,5),"living":(2,5,5),"landing":(3,3,5)}
OX,OY=5,3
WIDTH,HEIGHT=17,13
# Native events: semantic target, logical cell, sprite, through.
EVENTS={
    "bedroom":[("door.bedroom",4,2,"Door",True),("book",2,2,"Book",True),("bed",1,1,"Bed",True)],
    "living":[("door.bedroom",-1,2,"Door",True),("door.entrance",5,2,"Door",True),
              ("neighbor.body",2,3,"Person",False),("table",1,1,"Table",True),("terminal",4,3,"Computer",True)],
    "landing":[("door.entrance",-1,2,"Door",True)],
}
DOORS=("door.bedroom","door.entrance")
MOVES={"up":(0,-1),"down":(0,1),"left":(-1,0),"right":(1,0)}
ADJACENT={**MOVES,"upleft":(-1,-1),"upright":(1,-1),"downleft":(-1,1),"downright":(1,1)}
def snapshot(game,actor,context):
    with game.w.tx():
        p=game._body(actor,context);room=p["frame"]
        if room not in ROOMS or p["position"][2]!=0:raise Invalid("unsupported native map placement")
        x,y,z=vector(p["position"])
        if x%1000 or y%1000:raise Invalid("native fixture requires grid-aligned actor")
        mid,w,h=ROOMS[room];x//=1000;y//=1000
        if not 0<=x<w or not 0<=y<h:raise Invalid("native position outside room")
        flags=[]
        for id in DOORS:
            value=known(game.w.entity(id),"space","traversable")
            if type(value) is not bool:raise Invalid("native door state unavailable")
            flags.append(int(value))
        book=game.g.placement("book")
        # Fixed book event only supports original bedroom position or carried.
        if book is not None and (book["frame"],book["position"])!=("bedroom",[1.7,2,0]):
            raise Invalid("native fixture book relocation unsupported")
        from imago_engine.posture import state
        return {"posture":state(game.w,p["entity"]),"revision":game.w.revision,"map":mid,"x":x+OX,"y":y+OY,"doors":flags,"book":int(book is not None)}
def move_intent(game,actor,context,direction):
    if direction not in MOVES:raise Invalid("invalid native direction")
    with game.w.tx():
        p=game._body(actor,context)
        if p["frame"] not in ROOMS:raise Invalid("unsupported native map")
        dx,dy=MOVES[direction]
        return {"action":"move","position":[p["position"][0]+dx,p["position"][1]+dy,p["position"][2]]}
def wire(s):
    from imago_engine.posture import POSES
    result="MAP {map} {x} {y} {a} {b} {book}".format(a=s["doors"][0],b=s["doors"][1],**s)
    return result if s.get("posture","standing")=="standing" else result+" "+str(POSES.index(s["posture"]))
def floor_cells(world,room):
    g=Geometry(world);t=Traversal(world);_,w,h=ROOMS[room];result=set()
    d=vector([.6,.6,1.75])
    for y in range(h):
        for x in range(w):
            p=(x*1000,y*1000,0);b=(p,add(p,d))
            # Native terrain derived from authored static geometry, while native
            # events own character collision. Semantic execution remains final.
            from imago_engine.geometry import contains
            if not contains(g._bounds(g._frame(room)),b):continue
            blocked=False
            for id,obstacle in t._obstacles(room,"physical",b,"sleeper.body"):
                if world.entity(id)["kind"] in ("body","door","iris"):continue
                if overlaps(b,obstacle):blocked=True;break
            if not blocked:result.add((x+OX,y+OY))
    return result


def select_tile(game,actor,context,selection,*,survey):
    """Bounded selection on the fixed native projection, not arbitrary raycast.
    Return a reviewed visible ID or generic terrain/ambiguity, never hidden IDs.
    Current room is the visible screen; portals are opaque map boundaries.
    """
    try:direction,mode=selection.split(".")
    except ValueError:raise Invalid("invalid directional selection") from None
    if mode not in ("here","aim"):raise Invalid("invalid directional selection")
    if direction.startswith("ray"):
        if not survey or not re.fullmatch(r"ray(?:0|[1-9][0-9]{0,3})",direction):raise Invalid("invalid sight bearing")
        bearing=int(direction[3:])
        if bearing>=3600:raise Invalid("invalid sight bearing")
        return survey_ray(game,actor,context,bearing,here=mode=="here")
    if direction not in ADJACENT:raise Invalid("invalid directional selection")
    s=snapshot(game,actor,context);room=next(k for k,v in ROOMS.items() if v[0]==s["map"])
    dx,dy=ADJACENT[direction];x,y=s["x"]-OX,s["y"]-OY
    start=1 if mode=="aim" else 0
    stop=max(WIDTH,HEIGHT) if survey else start+1
    _,w,h=ROOMS[room]
    floor=floor_cells(game.w,room) if survey else set()
    for distance in range(start,stop):
        xx,yy=x+dx*distance,y+dy*distance
        if not 0<=xx+OX<WIDTH or not 0<=yy+OY<HEIGHT:break
        ids=[id for id,ex,ey,_,__ in EVENTS[room] if (ex,ey)==(xx,yy) and (id!="book" or s["book"])]
        if ids:
            if len(ids)!=1:return s["revision"],None,distance,"Several objects are there."
            id=ids[0]
            try:
                from imago_engine.interactions import Interactions
                result=Interactions(game).look(actor,id,context=context,role="adapter")
            except Invalid:
                # Do not skip an occluded foreground event and disclose what
                # lies behind it. No hidden entity identity is returned.
                return s["revision"],None,distance,"You cannot see anything clearly there."
            if result["revision"]!=s["revision"]:raise Invalid("selection changed")
            return s["revision"],result["object"],distance,None
        if survey and (not 0<=xx<w or not 0<=yy<h or
                      (distance>0 and (xx+OX,yy+OY) not in floor)):
            return s["revision"],None,distance,"A wall or other obstruction blocks your view."
    return s["revision"],None,None,"Nothing of interest." if survey else "Nothing to interact with."


def ray_interval(origin,direction,box):
    """Planar ray/AABB slab interval in metres; inclusive face hit."""
    lo,hi=0.0,float("inf")
    for p,d,a,b in zip(origin,direction,*box):
        if abs(d)<1e-12:
            if not a<=p<=b:return None
            continue
        t1,t2=sorted(((a-p)/d,(b-p)/d))
        lo=max(lo,t1);hi=min(hi,t2)
        if hi<lo:return None
    return lo,hi

def survey_ray(game,actor,context,bearing,*,here):
    """Continuous top-down sightline in the fixed native room projection.

    The visible room is the screen, no cross-map disclosure. Candidate
    footprints are canonical physical AABBs, not sprite rectangles. Solid
    foreground geometry blocks even if not registered for presentation.
    """
    from imago_engine.interactions import Interactions
    s=snapshot(game,actor,context);rev=s["revision"]
    room=next(k for k,v in ROOMS.items() if v[0]==s["map"])
    x,y=s["x"]-OX,s["y"]-OY;_,w,h=ROOMS[room]
    events={id:(ex,ey) for id,ex,ey,_,__ in EVENTS[room] if id!="book" or s["book"]}
    if here:
        ids=[id for id,cell in events.items() if cell==(x,y)]
        if len(ids)>1:return rev,None,0,"Several objects are there."
        if ids:
            try:result=Interactions(game).look(actor,ids[0],context=context,role="adapter")
            except Invalid:return rev,None,0,"You cannot see anything clearly there."
            if result["revision"]!=rev:raise Invalid("selection changed")
            return rev,result["object"],0,None
    with game.w.tx():
        if game.w.revision!=rev:raise Invalid("selection changed")
        p=game._body(actor,context)
        origin=tuple((a+b)/2 for a,b in zip(p["bounds"][0][:2],p["bounds"][1][:2]))
        angle=math.radians(bearing/10)
        direction=(math.cos(angle),math.sin(angle))
        boundary=ray_interval(origin,direction,((0,0),(w,h)))
        if not boundary:return rev,None,None,"Nothing of interest."
        limit=min(boundary[1],math.hypot(WIDTH,HEIGHT))
        rows=list(game.db.execute("""SELECT * FROM spatial_placements
            WHERE frame=? AND plane='physical' AND layer<>'overhead' AND entity<>?
            ORDER BY entity LIMIT 129""",(room,p["entity"])))
        if len(rows)>128:raise Invalid("sightline budget exceeded")
        hits=[];same_tile={id for id,cell in events.items() if cell==(x,y)}
        for row in rows:
            id=row["entity"];q=game.g._placement(row)
            if not row["solid"] and id not in events:continue
            # Open door leaves a selectable frame but no opaque blocker.
            opened=game.w.entity(id)["kind"]=="door" and known(game.w.entity(id),"space","traversable") is True
            interval=ray_interval(origin,direction,(q["bounds"][0][:2],q["bounds"][1][:2]))
            if interval is None or interval[0]>limit+1e-9:continue
            selectable=id in events and id not in same_tile
            if selectable or (row["solid"] and not opened):
                hits.append((interval[0],0 if not selectable else 1,id if selectable else None))
        # Reverse-side door is a reviewed projection at the room boundary.
        # Do not expose the remote room or look through its portal.
        for id,(ex,ey) in events.items():
            if id not in DOORS or ex!=-1:continue
            interval=ray_interval(origin,direction,((0,ey),(0,ey+1)))
            if interval and interval[0]<=limit+1e-9:hits.append((interval[0],1,id))
        hits.sort(key=lambda hit:(hit[0],hit[1],hit[2] or ""))
        if not hits:return rev,None,limit,"A wall or other obstruction blocks your view."
        distance,_,id=hits[0]
        if id is None:return rev,None,distance,"A wall or other obstruction blocks your view."
        # Equal-distance candidates are ambiguous, never arbitrarily ordered.
        if len(hits)>1 and abs(hits[1][0]-distance)<1e-9:
            return rev,None,distance,"Several objects overlap your view."
    try:result=Interactions(game).look(actor,id,context=context,role="adapter")
    except Invalid:return rev,None,distance,"You cannot see anything clearly there."
    if result["revision"]!=rev:raise Invalid("selection changed")
    return rev,result["object"],distance,None
