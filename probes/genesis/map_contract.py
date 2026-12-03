"""Reviewed native apartment projection. Fixed fixture, not arbitrary world export."""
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
        return {"revision":game.w.revision,"map":mid,"x":x+OX,"y":y+OY,"doors":flags,"book":int(book is not None)}
def move_intent(game,actor,context,direction):
    if direction not in MOVES:raise Invalid("invalid native direction")
    with game.w.tx():
        p=game._body(actor,context)
        if p["frame"] not in ROOMS:raise Invalid("unsupported native map")
        dx,dy=MOVES[direction]
        return {"action":"move","position":[p["position"][0]+dx,p["position"][1]+dy,p["position"][2]]}
def wire(s):
    return "MAP {map} {x} {y} {a} {b} {book}".format(a=s["doors"][0],b=s["doors"][1],**s)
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
    if direction not in MOVES or mode not in ("here","aim"):raise Invalid("invalid directional selection")
    s=snapshot(game,actor,context);room=next(k for k,v in ROOMS.items() if v[0]==s["map"])
    dx,dy=MOVES[direction];x,y=s["x"]-OX,s["y"]-OY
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
