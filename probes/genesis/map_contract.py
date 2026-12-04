"""Reviewed native apartment projection. Fixed fixture, not arbitrary world export."""
from imago_engine.geometry import Geometry,vector,add,overlaps
from imago_engine.traversal import Traversal
from imago_engine.gameplay import known
from imago_engine.ontology import Invalid
from imago_engine.postures import stance

ROOMS={"bedroom":(1,4,5),"living":(2,5,5),"landing":(3,3,5)}
OX,OY=5,3
WIDTH,HEIGHT=17,13
# Native events: semantic target, logical cell, sprite, through.
EVENTS={
    "bedroom":[("door.bedroom",4,2,"Door",True),("book",2,2,"Book",True),("bed",1,1,"Bed",True)],
    "living":[("door.bedroom",-1,2,"Door",True),("door.entrance",5,2,"Door",True),
              ("neighbor.body",2,3,"Person",False),("table",1,1,"Table",True),("terminal",4,3,"Computer",True),("book",1,1,"Book",True),("chair",3,1,"Chair",True)],
    "landing":[("door.entrance",-1,2,"Door",True),("book",1,1,"Book",True)],
}
for room in ROOMS:
    EVENTS[room].append(("crate",1,3,"Crate",True))
    if room!="living":EVENTS[room].append(("neighbor.body",1,3,"Person",True))
SUPPLIES=("wristwatch","water.bottle","food.packet")
for room in ROOMS:
    for id,sprite in zip(SUPPLIES,("Wristwatch","WaterBottle","FoodPacket")):
        EVENTS[room].append((id,1,3,sprite,True))
EVENTS["landing"].append(("water.dispenser",1,1,"WaterDispenser",True))
PERIOD_ITEMS=("water.glass","neighbor.jug")
PERIOD_FIXED=("apartment.door.1","apartment.door.2","apartment.door.3","apartment.door.4","stairs.exit","lift.broken","stairs.up")
EVENTS["living"].append(("water.dispenser",2,3,"GlassJug",True))
for room in ROOMS:
    EVENTS[room].extend([(id,1,3,sprite,True) for id,sprite in zip(PERIOD_ITEMS,("Glass","GallonJug"))])
EVENTS["landing"].extend([(id,2,i,"Door",True) for i,id in enumerate(PERIOD_FIXED[:4])])
EVENTS["landing"].extend([("stairs.exit",1,4,"Stairs",True),("lift.broken",0,4,"Elevator",True)])
PERIOD_ROOMS={"bedroom":(1,4,8),"living":(2,5,8),"landing":(3,3,18)}
PERIOD_HEIGHT=24
PERIOD_EVENTS={room:list(events) for room,events in EVENTS.items()}
# Preserve legacy event IDs only in the technical build. Production map13
# binds IDs generated from this catalog, never guesses targets by sprite.
PERIOD_EVENTS["landing"]=[e if e[0]!="door.entrance" else ("door.entrance",-1,12,"Door",True)
                          for e in PERIOD_EVENTS["landing"] if e[0] not in PERIOD_FIXED]
PERIOD_EVENTS["landing"].extend([
    ("apartment.door.1",3,12,"Door",True),
    ("apartment.door.2",-1,4,"Door",True),
    ("apartment.door.3",3,4,"Door",True),
    ])
from imago_engine.period1967 import CIRCULATION, CHAIR_POSITION, JUG_POSITION
PERIOD_EVENTS["landing"].extend((id,x,y,sprite,True) for id,x,y,sprite in CIRCULATION)
PERIOD_ART_ANCHORS={"water.dispenser":(*[int(v+.5) for v in JUG_POSITION[:2]],"GlassJug"),
                    "chair":(*[int(v+.5) for v in CHAIR_POSITION[:2]],"Chair")}
PERIOD_EVENTS["living"]=[(e[0],*PERIOD_ART_ANCHORS[e[0]],True) if e[0] in PERIOD_ART_ANCHORS else e
                         for e in PERIOD_EVENTS["living"] if e[0]!="terminal"]
PERIOD_EVENTS["bedroom"].append(("terminal",3,6,"Typewriter",True))
# Both halves of the 2 m mattress are targetable; the second is invisible.
PERIOD_EVENTS["bedroom"].append(("bed",2,1,"",True))
from imago_engine.period1967 import FURNISHINGS
for id,room,pos,dim,label,description in FURNISHINGS:
    # Use the lower corner for the interaction anchor; avoid shared event
    # tiles with the typewriter, other small objects and the doorway.
    sprite={"study.desk":"Desk","study.shelf":"Bookshelf","living.sofa":"Sofa","living.radio":"Radio",
            "kitchen.counter":"Counter","kitchen.stove":"Stove","bath.toilet":"Toilet","bath.sink":"Sink"}[id]
    PERIOD_EVENTS[room].append((id,int(pos[0]+.5),int(pos[1]+.5),sprite,True))
DOORS=("door.bedroom","door.entrance")

def walk_portals(traversal):
    """Reviewed map13 east/west apertures; all traversal checks stay in the engine."""
    for id in DOORS:
        gate=traversal.portal(id)
        for a,b,direction,native in (("source","target","right",6),("target","source","left",4)):
            if a=="target" and not gate["bidirectional"]:continue
            room=gate[a];other=gate[b]
            x,y,z=vector(gate[a+"_lower"])
            nx,ny,nz=vector(gate[b+"_lower"])
            if any(n%1000 for n in (x,y,nx,ny)) or z!=0 or nz!=0 or gate["yaw_delta"]!=0:
                raise Invalid("unsupported walk-through aperture")
            yield id,room,(x//1000,y//1000),direction,native,other,(nx//1000,ny//1000)

MOVES={"up":(0,-1),"down":(0,1),"left":(-1,0),"right":(1,0)}
STANCES=("standing","crouched","seated","lying")
def snapshot(game,actor,context,*,extended=False,carrying=False,manipulation=False,live=False,supplies=False,refills=False,period=False):
    rooms=PERIOD_ROOMS if period else ROOMS;events=PERIOD_EVENTS if period else EVENTS
    with game.w.tx():
        p=game._body(actor,context);room=p["frame"]
        posture=stance(game.db,p["entity"])
        if not extended and posture!="standing":raise Invalid("native fixture posture unsupported")
        if room not in rooms or (posture in ("standing","crouched") and p["position"][2]!=0):raise Invalid("unsupported native map placement")
        x,y,z=vector(p["position"])
        if posture in ("standing","crouched") and (x%1000 or y%1000):raise Invalid("native fixture requires grid-aligned actor")
        mid,w,h=rooms[room]
        if posture in ("seated","lying"):
            from imago_engine.postures import Postures
            support=Postures(game).state(p)["support"]
            anchors=[(ex,ey) for eid,ex,ey,sprite,_ in events[room] if eid==support and sprite]
            if manipulation and support=="chair":
                q=game.g.placement("chair");sx,sy,_=vector(q["position"]);anchors=[((sx+500)//1000,(sy+500)//1000)]
            if len(anchors)!=1:raise Invalid("unsupported native posture anchor")
            x,y=anchors[0]
        else:x//=1000;y//=1000
        if not 0<=x<w or not 0<=y<h:raise Invalid("native position outside room")
        flags=[]
        for id in DOORS:
            value=known(game.w.entity(id),"space","traversable")
            if type(value) is not bool:raise Invalid("native door state unavailable")
            flags.append(int(value))
        book=game.g.placement("book")
        # Fixed book event only supports original bedroom position or carried.
        if not extended and book is not None and (book["frame"],book["position"])!=("bedroom",[1.7,2,0]):
            raise Invalid("native fixture book relocation unsupported")
        result={"revision":game.w.revision,"map":mid,"x":x+OX,"y":y+OY,"doors":flags,"book":int(book is not None)}
        if extended:
            from imago_engine.surfaces import Surfaces
            location=[0,0,0,0]
            if book is not None:
                if book["frame"] not in rooms:raise Invalid("unsupported native book frame")
                bm,bw,bh=rooms[book["frame"]];bx,by,bz=vector(book["position"])
                bx=(bx+500)//1000;by=(by+500)//1000
                if not 0<=bx<bw or not 0<=by<bh:raise Invalid("unsupported native book cell")
                support=Surfaces(game).support("book")
                if support not in (None,"table") or (bz!=0 and support is None):raise Invalid("unsupported native book elevation")
                location=[bm,bx+OX,by+OY,int(support is not None)]
            result["extension"]=[STANCES.index(posture),*location]
        if carrying:
            from imago_engine.carrying import held
            load=held(game.db,actor)
            if load and load[0]!="crate":raise Invalid("unsupported native hand sprite")
            crate=game.g.placement("crate") if game._label("crate") else None
            loc=[0,0,0]
            if crate is not None:
                if crate["frame"] not in rooms:raise Invalid("unsupported native crate frame")
                cm,cw,ch=rooms[crate["frame"]];cx,cy,cz=vector(crate["position"])
                cx=(cx+500)//1000;cy=(cy+500)//1000
                if not 0<=cx<cw or not 0<=cy<ch or cz!=0:raise Invalid("unsupported native crate location")
                loc=[cm,cx+OX,cy+OY]
            result["extension"].extend([int(load is not None),*loc])
        if manipulation:
            chair=game.g.placement("chair")
            if chair is None or chair["frame"]!="living":raise Invalid("unsupported native chair frame")
            cx,cy,cz=vector(chair["position"]);cx=(cx+500)//1000;cy=(cy+500)//1000
            if not 0<=cx<rooms["living"][1] or not 0<=cy<rooms["living"][2] or cz!=0:raise Invalid("unsupported native chair location")
            result["extension"].extend([cx+OX,cy+OY])
        if live:
            from imago_engine.simulation import Simulation
            npc=game.g.placement("neighbor.body")
            local=[0,0,0,0]
            if npc and npc["frame"]==room and npc["plane"]=="physical":
                nx,ny,_=vector(npc["position"])
                local=[mid,nx+OX*1000,ny+OY*1000,STANCES.index(stance(game.db,npc["entity"]))]
            result["extension"].extend([Simulation(game.w).minute(),*local])
        if supplies:
            for id in SUPPLIES:
                q=game.g.placement(id);loc=[0,0,0]
                if q and q["frame"]==room and q["plane"]=="physical":
                    sx,sy,_=vector(q["position"]);sx=(sx+500)//1000;sy=(sy+500)//1000
                    if not 0<=sx<w or not 0<=sy<h:raise Invalid("unsupported supply position")
                    loc=[mid,sx+OX,sy+OY]
                result["extension"].extend(loc)
        if refills:
            source=game.g.placement("water.dispenser");loc=[0,0,0]
            if source and source["frame"]==room and source["plane"]=="physical":
                sx,sy,_=vector(source["position"]);loc=[mid,(sx+500)//1000+OX,(sy+500)//1000+OY]
            action=0
            if result["extension"][12]==mid:
                row=game.db.execute("SELECT state FROM npc_routines WHERE actor='neighbor.actor'").fetchone()
                if row:action={"eat":1,"drink":2,"refill":3}.get(row[0],0)
            result["extension"].extend([*loc,action])
        if period:
            for id in PERIOD_ITEMS:
                q=game.g.placement(id);loc=[0,0,0]
                if q and q["frame"]==room and q["plane"]=="physical":
                    sx,sy,_=vector(q["position"]);sx=(sx+500)//1000;sy=(sy+500)//1000
                    if not 0<=sx<w or not 0<=sy<h:raise Invalid("unsupported period object cell")
                    loc=[mid,sx+OX,sy+OY]
                result["extension"].extend(loc)
            carrying_jug=result["extension"][12]==mid and game.db.execute("SELECT 1 FROM ordinary_carried WHERE item='neighbor.jug' AND actor='neighbor.actor'").fetchone()
            result["extension"].append(int(bool(carrying_jug)))
        return result
def move_intent(game,actor,context,direction,*,period=False):
    if direction not in MOVES:raise Invalid("invalid native direction")
    with game.w.tx():
        p=game._body(actor,context)
        if p["frame"] not in ROOMS:raise Invalid("unsupported native map")
        if period:
            for id,room,(x,y),outward,_,_,_ in walk_portals(game.t):
                if p["frame"]==room and direction==outward and p["position"]==[x,y,0]:
                    return {"action":"traverse","target":id}
        dx,dy=MOVES[direction]
        return {"action":"move","position":[p["position"][0]+dx,p["position"][1]+dy,p["position"][2]]}
def wire(s):
    base="MAP {map} {x} {y} {a} {b} {book}".format(a=s["doors"][0],b=s["doors"][1],**s)
    return base+(" "+" ".join(map(str,s["extension"])) if "extension" in s else "")
def floor_cells(world,room,*,period=False,architecture_only=False):
    g=Geometry(world);t=Traversal(world);_,w,h=(PERIOD_ROOMS if period else ROOMS)[room];result=set()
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
                if architecture_only and g.placement(id)["layer"]!="architecture":continue
                if world.db.execute("SELECT 1 FROM ordinary_visible WHERE entity=? AND portable=1",(id,)).fetchone() or world.db.execute("SELECT 1 FROM ordinary_mobility WHERE item=?",(id,)).fetchone():continue
                if overlaps(b,obstacle):blocked=True;break
            if not blocked:result.add((x+OX,y+OY))
    return result
