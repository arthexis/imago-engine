"""Reviewed Genesis 1967 scenario, not a general social AI or historical claim."""
import json
from .ontology import Invalid,property_value
from .geometry import vector,contains,dump
from .genesis_fixture import create,place,frame,gate,portal
from .carrying import slot_for,held
from .gameplay import Gameplay,bounds,known,MAX_ITEMS
from .interactions import Interactions
from .consumption import live_items,live_refills

VISITOR="neighbor.actor"
RESIDENT="sleeper.actor"
JUG="neighbor.jug"
DOOR="door.entrance"
SOURCE="water.dispenser"
STAIRS="stairs.exit"
STAIRS_UP="stairs.up"
LIFT="lift.broken"
# Logical tiles at the north end, in left-to-right screen order.
CIRCULATION=((STAIRS,0,1,"StairsDown"),(LIFT,1,1,"Elevator"),(STAIRS_UP,2,1,"StairsUp"))
CHAT_MINUTES=6
WAIT_MINUTES=12
MOTION_PHASES=frozenset(("approaching","entering","filling","leaving"))

def install(db):
    db.execute("""CREATE TABLE period_visit(singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        year INTEGER NOT NULL CHECK(year=1967), phase TEXT NOT NULL, changed_minute INTEGER NOT NULL)""")

def state(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='period_visit'").fetchone():return None
    row=db.execute("SELECT year,phase,changed_minute FROM period_visit").fetchone()
    return dict(row) if row else None

def minute(db):return db.execute("SELECT minute FROM simulation_clock").fetchone()[0]

# The technical seed is immutable after play begins. This one-time authoring
# expansion is deliberately restricted to the exact fresh seed dimensions.
LAYOUT_HEIGHTS={"building":18,"bedroom":8,"living":8,"landing":18}
APARTMENT_OFFSET=10
OUR_DOOR_Y=12
OTHER_DOOR_Y=4
CHAIR_POSITION=[2.35,.66,0]
JUG_POSITION=[2.18,6.05,0]
GLASS_POSITION=[1.69,7.10,.85]
BASE_BOUNDS={"building":[12,6,3],"bedroom":[4,5,3],"living":[5,5,3],"landing":[3,5,3]}
# Door coordinates are metric lower corners; event anchors follow these.
DOOR_POSITIONS=((2.8,OUR_DOOR_Y),(0,OTHER_DOOR_Y),(2.8,OTHER_DOOR_Y))
# Furnishings are canonical objects, not decorative collision mismatches.
FURNISHINGS=(
    ("study.desk","bedroom",[2,6,0],[1.6,.7,.75],"Desk","A modest wooden writing desk."),
    ("study.shelf","bedroom",[.3,6,0],[.5,1.4,1.7],"Bookshelf","A tall wooden bookshelf with academic books, journals and paper folders."),
    ("living.sofa","living",[.25,3.4,0],[.65,1.1,.8],"Sofa","A small upholstered sofa."),
    ("living.radio","living",[3.7,3.5,0],[.4,.3,.4],"Radio","A wooden-cased tabletop radio."),
    ("kitchen.counter","living",[.55,7,0],[2.08,.63,.85],"Kitchen counter","An enamel sink and a worktop. The tap is dry."),
    ("kitchen.stove","living",[.27,6.05,0],[.73,.72,.85],"Stove","An enamel gas stove. The gas supply has failed; it will not light."),
    ("bath.toilet","living",[4.12,7,0],[.65,.68,.75],"Toilet","A white porcelain toilet; the cistern is empty."),
    ("bath.sink","living",[4.13,5.78,0],[.63,.55,.85],"Washbasin","A porcelain basin with a dry tap."),
)

# Original fictional broadcasts. The station reports plans, never world mutations.
APPLIANCES={
    "kitchen.stove":("stove.no_gas.v1","There is no gas. The stove will not light."),
    "living.radio":("radio.1967.v1","Water main broken. A tanker is due at ten."),
}

def radio_report(db,opening):
    now=minute(db)
    if now<550:
        return opening
    if now<600:
        return "Correction: the tanker is delayed. Save your water."
    return "No word yet on water deliveries. Keep your pails handy."

def expand_layout(w,revision):
    from .geometry import Geometry
    g=Geometry(w)
    if w.revision!=1 or any(g.frame(id)["upper"]!=upper for id,upper in BASE_BOUNDS.items()):
        raise Invalid("1967 layout requires the exact fresh apartment seed")
    effects=[]
    for id,h in LAYOUT_HEIGHTS.items():
        before=g.frame(id);upper=[before["upper"][0],h,3]
        translation=before["translation"][:]
        if id in ("bedroom","living"):translation[1]=APARTMENT_OFFSET
        w.db.execute("UPDATE spatial_frames SET upper_mm=?,translation_mm=?,provenance=? WHERE id=?",
                     (dump(vector(upper)),dump(vector(translation)),"genesis.1967.layout.v3",id))
        g._sync(w.entity(id),{"dimensions":upper},revision,adopt=False)
        effects.append({"op":"geometry.frame.expand","subjects":[id],"before":before,"after":g.frame(id)})
    return effects

def layout_operations():
    ops=[]
    for room,width,h in (("bedroom",4,8),("living",5,8),("landing",3,18)):
        ops.extend([place(room+".wall.north",room,[0,h-.2,0],[width,.2,2.8],layer="architecture"),
                    place(room+".ceiling",room,[0,0,2.8],[width,h,.2],layer="overhead")])
    for room,x in (("bedroom",0),("bedroom",3.8),("living",4.8)):
        ops.append(place(f"{room}.wall.{int(x*10)}.b",room,[x,3,0],[.2,4.8,2.8],layer="architecture"))
    def wall(id,room,pos,dim):
        ops.extend([create(id,"wall"),place(id,room,pos,dim,layer="architecture")])
    # The technical seed leaves a west-side notch at y=2 with no portal.
    # Close it in canonical space so the visible facade also blocks movement.
    wall("bedroom.wall.west.infill","bedroom",[0,2,0],[.2,1,2.8])
    # Interior partitions: openings one tile wide, no fictitious door portals.
    wall("study.partition.left","bedroom",[.2,4.8,0],[.8,.2,2.8])
    wall("study.partition.right","bedroom",[2,4.8,0],[1.8,.2,2.8])
    wall("kitchen.partition.left","living",[0,4.8,0],[1,.2,2.8])
    wall("kitchen.partition.middle","living",[2,4.8,0],[1,.2,2.8])
    wall("bath.partition.right","living",[4,4.8,0],[.8,.2,2.8])
    wall("bath.partition.side","living",[2.8,5,0],[.2,2.8,2.8])
    wall("living.shared.wall","living",[0,5,0],[.2,2.8,2.8])
    # Two eight-metre apartment footprints flank the corridor, with only
    # four entrances. The bath exterior stays a continuous solid wall.
    for x,side in ((0,"west"),(2.8,"east")):
        for i,(y,h) in enumerate(((.2,.8),(2,2),(5,7),(13,4.8))):
            wall("landing."+side+"."+str(i),"landing",[x,y,0],[.2,h,2.8])
    for id,room,pos,dim,label,description in FURNISHINGS:
        profile,response=APPLIANCES.get(id,("none",None))
        ops.extend([create(id,"object"),place(id,room,pos,dim,solid=id!="living.radio"),
                    {"op":"ordinary.present","id":id,"label":label,"portable":False},
                    {"op":"ordinary.describe","id":id,"description":description,
                     "profile":profile,"response":response}])
    ops.append(portal("door.entrance","living","landing",[4,2,0],[5,3,2.2],[0,OUR_DOOR_Y,0],[1,OUR_DOOR_Y+1,2.2]))
    # Set the production mattress on two whole floor cells, with a clear foot aisle.
    ops.append(place("bed","bedroom",[1,1,0],[2,1,.6]))
    # Leave the two-metre circulation axis clear, with the seat beside the table.
    ops.append(place("chair","living",CHAIR_POSITION[:],[.7,.7,.45],size=400))
    ops.append(place("terminal","bedroom",[2.8,6.1,0],[.3,.3,.25],solid=False,size=100))
    # Typewriter sits on desk at the true surface height.
    ops[-1]["position"][2]=.75
    return ops

def setup(w,op,revision):
    if set(op)!={"op","actor","context"} or op["actor"]!=RESIDENT or state(w.db):
        raise Invalid("invalid period setup")
    # Only a fresh technical fixture can be authored into the period demo.
    # Never rewrite a played map12 world or its water stocks.
    if minute(w.db)!=0 or w.db.execute("SELECT 1 FROM entities WHERE id='wristwatch'").fetchone():
        raise Invalid("1967 demo requires a fresh world")
    game=Gameplay(w);game._body(RESIDENT,op["context"])
    effects=expand_layout(w,revision)
    ops=layout_operations()+live_items(game,RESIDENT,op["context"])
    # One authored public resonance across the domestic interior.
    ops.extend({"op":"set","id":room,"arcanum":"spirit","property":"resonance",
                "value":property_value("known","home","genesis.1967.public_soundscape.v1")}
               for room in ("bedroom","living"))
    for v in ops:
        if v.get("id")=="water.bottle" and v["op"]=="ordinary.present":v["label"]="Thermos"
        if v.get("id")=="water.bottle" and v["op"]=="ordinary.describe":v["description"]="An old plastic thermos, with a screw cap."
        if v.get("id")=="wristwatch" and v["op"]=="ordinary.describe":v["description"]="A mechanical wristwatch with hands and a winding crown."
    extra=live_refills(game)
    for v in extra:
        if v.get("id")==SOURCE and v["op"]=="geometry.place":v.update(frame="living",position=JUG_POSITION[:],dimensions=[.45,.45,.8],solid=False)
        if v.get("id")==SOURCE and v["op"]=="ordinary.present":v["label"]="Glass water jug"
        if v.get("id")==SOURCE and v["op"]=="ordinary.describe":v["description"]="A large glass water jug in a tilting metal cradle. There is no running water."
        if v.get("id")==SOURCE and v["op"]=="ordinary.water_source":v["units"]=72
    # Neighbor is a guest; no authoring of unrestricted access to the resident's supplies.
    ops.extend(v for v in extra if v["op"]!="mind.knowledge")
    ops.extend([
        place("neighbor.body","landing",[2,OUR_DOOR_Y,0],[.6,.6,1.75],layer="inhabitants"),
        place("crate","bedroom",[2,3,0],[.65,.5,.6],size=300),
        {"op":"ordinary.describe","id":"terminal","description":"A manual typewriter with a sheet of paper in its carriage.","profile":"none","response":None},
        {"op":"ordinary.describe","id":"neighbor.body","description":"A neighbor from one of the apartments along the corridor.","profile":"person.greeting.v1","response":"Did you hear anything unusual last night?"},
        {"op":"mind.knowledge","mind":"sleeper.mind","subject":"sleeper.mind","label":"Yo",
         "facts":[{"property":"occupation","value":"I am an assistant professor at a public university."},{"property":"today","value":"Today is my day off."}]},
        {"op":"mind.knowledge","mind":"sleeper.mind","subject":"living","label":"Apartment",
         "facts":[{"property":"water","value":"The building pipes have been failing. I keep drinking water in a glass jug in the kitchen. There is no gas."}]},
        {"op":"unlink","source":"neighbor.actor","kind":"home","target":"bedroom"},
        create("stairs.lower","area"),frame("stairs.lower",None,[0,0,0],[3,2,3]),
        gate(STAIRS,True),place(STAIRS,"landing",[0,1,0],[1,1,2.2],layer="architecture",solid=False),
        {"op":"link","source":STAIRS,"kind":"destination","target":"stairs.lower"},
        portal(STAIRS,"landing","stairs.lower",[0,1,0],[1,2,2.2],[0,0,0],[1,1,2.2],bidirectional=False),
        {"op":"ordinary.present","id":STAIRS,"label":"Downstairs","portable":False},
        {"op":"ordinary.describe","id":STAIRS,"description":"A flight of concrete stairs descends to the floor below.","profile":"none","response":None},
        create(STAIRS_UP,"object"),place(STAIRS_UP,"landing",[2,1,0],[1,1,2.2],layer="architecture",solid=False),
        {"op":"ordinary.present","id":STAIRS_UP,"label":"Upstairs","portable":False},
        {"op":"ordinary.describe","id":STAIRS_UP,"description":"A narrow flight of concrete stairs rises to the floor above.","profile":"none","response":None},
        create(LIFT,"object"),place(LIFT,"landing",[1,1,0],[1,1,2.2],layer="architecture",solid=True),
        {"op":"ordinary.present","id":"lift.broken","label":"Elevator","portable":False},
        {"op":"ordinary.describe","id":"lift.broken","description":"An out-of-service elevator. A paper notice is taped to its metal doors.","profile":"none","response":None},
    ])
    for i,(x,y) in enumerate(DOOR_POSITIONS,1):
        id="apartment.door."+str(i)
        ops.extend([gate(id),place(id,"landing",[x,y,0],[.2,1,2.2],layer="architecture",solid=True),
            {"op":"ordinary.present","id":id,"label":"Apartment door","portable":False},
            {"op":"ordinary.describe","id":id,"description":"The neighbor's apartment." if i==1 else "A closed apartment door.","profile":"none","response":None}])
    for id,label,mass,pos,dim,capacity,room in (
        ("water.glass","Drinking glass",.15,GLASS_POSITION[:],[.08,.08,.12],1,"living"),
        (JUG,"Gallon jug",.25,[2,OUR_DOOR_Y,0],[.2,.2,.3],15,"landing")):
        ops.extend([create(id,"object",properties={"matter":{"mass":property_value("known",mass,"fixture")}}),
            place(id,room,pos,dim,solid=False,size=200 if id==JUG else 50),
            {"op":"ordinary.present","id":id,"label":label,"portable":True},
            {"op":"ordinary.describe","id":id,"description":"An empty plastic gallon jug." if id==JUG else "A plain drinking glass.","profile":"none","response":None},
            {"op":"ordinary.consumable","id":id,"need":"thirst","portions":0,"relief":35},
            {"op":"ordinary.refillable","id":id,"capacity":capacity}])
    ops.extend([{"op":"mind.knowledge","mind":"neighbor.mind","subject":"apartment.door.1","label":"Home",
                 "facts":[{"property":"identity","value":"My apartment is across the corridor."}]},
                {"op":"ordinary.action","actor":VISITOR,"context":npc_context(game),"intent":{"action":"take","target":JUG},"version":1}])
    for v in ops:
        c=w._apply(v,revision)
        if c:effects.append(c)
    w.db.execute("UPDATE ordinary_visible SET label='Typewriter' WHERE entity='terminal'")
    # Authored starting time, not elapsed gameplay.
    w.db.execute("UPDATE simulation_clock SET minute=540")
    w.db.execute("INSERT INTO period_visit VALUES(1,1967,'approaching',540)")
    return {"op":"period.setup","subjects":sorted({s for c in effects for s in c["subjects"]}),
            "before":None,"after":state(w.db),"effects":effects}

def npc_context(game):
    c=game.e.control(VISITOR)
    if c["mode"]!="npc":raise Invalid("visitor not autonomous")
    return {k:c[k] for k in ("controller","principal","generation")}

def set_phase(db,phase,at=None):
    db.execute("UPDATE period_visit SET phase=?,changed_minute=? WHERE singleton=1",
               (phase,minute(db) if at is None else at))

def doorway(game,p):
    gate,_,_=Interactions(game).gate_check(p,DOOR)
    if p["frame"]!="living":raise Invalid("answer from inside apartment")
    return gate

def handoff(game,p,source,dest):
    gate=doorway(game,p)
    npc=game.g.placement("neighbor.body")
    if npc["frame"]!="landing" or not contains((vector(gate["target_lower"]),vector(gate["target_upper"])),bounds(npc)) or not contains((vector(gate["source_lower"]),vector(gate["source_upper"])),bounds(p)):
        raise Invalid("both parties must be at doorway")
    if not known(game.w.entity(DOOR),"space","traversable"):raise Invalid("open door for handoff")
    row=game.db.execute("SELECT placement FROM ordinary_carried WHERE item=? AND actor=?",(JUG,source)).fetchone()
    if row is None or held(game.db,dest):raise Invalid("jug unavailable or hands occupied")
    q=json.loads(row[0]);items=game.inventory(dest)
    if len(items)>=MAX_ITEMS or game._mass_grams(JUG)+sum(game._mass_grams(v["id"]) for v in items)>game._capacity(dest):
        raise Invalid("recipient capacity")
    slot=slot_for(game,dest,JUG,q)
    game.db.execute("UPDATE ordinary_carried SET actor=? WHERE item=?",(dest,JUG))
    game.db.execute("UPDATE ordinary_item_slots SET slot=? WHERE item=?",(slot,JUG))
    return {"op":"ordinary.handoff","subjects":[JUG,source,dest],"before":{"owner":source},"after":{"owner":dest}}

def options(game,actor,p,target):
    st=state(game.db)
    if not st or actor!=RESIDENT:return []
    phase=st["phase"]
    if target==DOOR:
        try:doorway(game,p)
        except Invalid:return []
        if phase=="knocking":return ["visit_request"]
        if phase=="waiting_fetch" and game.db.execute("SELECT 1 FROM ordinary_carried WHERE item=? AND actor=?",(JUG,RESIDENT)).fetchone():
            return ["visit_return"]
    if target==SOURCE:
        from .consumption import refill_check
        try:
            game._near(p,SOURCE)
            _,source=refill_check(game,actor,p,"water.glass")
            if source["item"]==SOURCE:return ["pour_glass"]
        except Invalid:pass
    if target=="neighbor.body" and phase=="chatting":
        try:game._near(p,target)
        except Invalid:return []
        return ["visit_dismiss"]
    return []

def choose(game,actor,p,context,action,target,revision):
    st=state(game.db)
    if st is None or actor!=RESIDENT:raise Invalid("visit unavailable")
    phase=st["phase"];effects=[];message=None
    if action in ("visit_invite","visit_fetch","visit_refuse") and phase=="knocking" and target==DOOR:
        doorway(game,p)
        if action!="visit_refuse" and not known(game.w.entity(DOOR),"space","traversable"):
            effects.append(game.apply({"op":"ordinary.action","actor":actor,"context":context,"intent":{"action":"open","target":DOOR},"version":1},revision))
        if action=="visit_invite":next_phase="entering";message="Thank you. I'll fill it myself."
        elif action=="visit_fetch":
            effects.append(handoff(game,p,VISITOR,RESIDENT));next_phase="waiting_fetch";message="Thank you. I'll wait here."
        else:next_phase="leaving";message="Oh, I see. Sorry to bother you."
    elif action=="visit_return" and phase=="waiting_fetch" and target==DOOR:
        doorway(game,p)
        if not known(game.w.entity(DOOR),"space","traversable"):
            effects.append(game.apply({"op":"ordinary.action","actor":actor,"context":context,"intent":{"action":"open","target":DOOR},"version":1},revision))
        effects.append(handoff(game,p,RESIDENT,VISITOR));next_phase="leaving"
        message="Thank you. Have a good day."
    elif action=="visit_dismiss" and phase=="chatting" and target=="neighbor.body":
        game._near(p,target);next_phase="leaving";message="Of course. Thanks again."
    else:raise Invalid("visit choice unavailable")
    set_phase(game.db,next_phase)
    effect={"op":action,"subjects":[RESIDENT,VISITOR,JUG,DOOR],"before":st,"after":state(game.db),"effects":effects}
    if action=="visit_refuse":effect["utterance"]="I'm out of water."
    return effect,message

def realtime_operation(world,op,revision):
    """Only the reviewed 1967 scene has a separate, half-metre motion beat."""
    if set(op)!={"op"}:raise Invalid("invalid 1967 cadence operation")
    from .simulation import Simulation
    sim=Simulation(world)
    st=state(world.db)
    if not st or not sim.enabled():raise Invalid("1967 live cadence unavailable")
    now=sim.minute()
    mobile=st["phase"] in MOTION_PHASES
    if op["op"]=="period.minute":
        # Preserve minute-based needs and deadlines; never double-step locomotion.
        change=sim.step({"op":"simulation.step","minute":now+1},revision,
                        exclude=(VISITOR,) if mobile else (),quiet_period=True)
        return {**change,"op":"period.minute"}
    if op["op"]!="period.walk" or not mobile:return None
    from .routines import Routines
    game=sim.game;routines=Routines(game)
    control=routines.e.control(VISITOR)
    if control["mode"]!="npc":raise Invalid("visit cadence cannot control a player")
    context={k:control[k] for k in ("controller","principal","generation")}
    change=tick(routines,VISITOR,game._body(VISITOR,context),context,now,revision,motion_only=True)
    return {**change,"op":"period.walk"} if change else None

def kitchen_step(routines,actor,p,context,revision,*,enter):
    # The kitchen has a single physical opening x=1..2 at y=4.8.
    # Align before crossing it, rather than greedily cutting through walls.
    x,y,_=vector(p["position"])
    if enter and y<5000:
        target=(1000,4000,0) if x!=1000 else (1000,5000,0)
    elif not enter and y>=4000:
        target=(1000,y,0) if x!=1000 else (1000,3500,0)
    else:return None
    return routines._approach(actor,p,context,target,revision)

def tick(routines,actor,p,context,at,revision,*,motion_only=False):
    st=state(routines.db)
    if actor!=VISITOR or st is None:return None
    phase=st["phase"];effect=None;outcome={"state":phase}
    if phase=="approaching":
        if p["frame"]=="landing" and vector(p["position"])[:2]==(0,OUR_DOOR_Y*1000):
            set_phase(routines.db,"knocking",at);outcome={"state":"knocking"}
        else:effect=routines._approach(actor,p,context,(0,OUR_DOOR_Y*1000,0),revision)
    elif phase=="knocking" and at-st["changed_minute"]>=WAIT_MINUTES:
        set_phase(routines.db,"leaving",at)
    elif phase=="entering":
        if p["frame"]=="living":set_phase(routines.db,"filling",at)
        # The guest waits if the resident shuts the door or blocks the aperture.
        elif known(routines.w.entity(DOOR),"space","traversable"):
            outcome,effect=routines._travel(actor,p,context,"living",revision)
    elif phase=="filling":
        in_kitchen=vector(p["position"])[1]>=5000
        if in_kitchen:effect=routines._act(actor,context,{"action":"refill","target":JUG},revision)
        else:effect=kitchen_step(routines,actor,p,context,revision,enter=True)
        if in_kitchen and effect:
            set_phase(routines.db,"chatting",at);outcome={"state":"refill","target":JUG}
        elif in_kitchen:
            q=routines.g.placement(SOURCE)
            if q and q["frame"]==p["frame"]:
                from .gameplay import center
                effect=routines._approach(actor,p,context,center(bounds(q)),revision)
            if not effect or at-st["changed_minute"]>=WAIT_MINUTES:set_phase(routines.db,"chatting",at)
        elif at-st["changed_minute"]>=WAIT_MINUTES*3:set_phase(routines.db,"chatting",at)
    elif phase=="chatting" and at-st["changed_minute"]>=CHAT_MINUTES:
        set_phase(routines.db,"leaving",at)
    elif phase=="leaving":
        if p["frame"]=="stairs.lower":set_phase(routines.db,"departed",at)
        elif p["frame"]=="living" and vector(p["position"])[1]>=4000:
            effect=kitchen_step(routines,actor,p,context,revision,enter=False)
        elif p["frame"]=="landing" and vector(p["position"])[1]>=2000:
            # Stay clear of the facade, then approach the left-hand stair.
            x,y,_=vector(p["position"])
            target=(200,y,0) if x!=200 else (200,1200,0)
            effect=routines._approach(actor,p,context,target,revision)
        else:outcome,effect=routines._travel(actor,p,context,"stairs.lower",revision)
    # waiting_fetch does not confiscate the player's borrowed jug or time out
    # into a contradictory departure. The player must return it.
    after=state(routines.db)
    if motion_only and effect is None and after==st:return None
    if effect is None:outcome={"state":after["phase"]}
    row=routines.db.execute("SELECT last_minute,state FROM npc_routines WHERE actor=?",(actor,)).fetchone()
    routines.db.execute("UPDATE npc_routines SET last_minute=?,state=? WHERE actor=?",(at,outcome["state"],actor))
    routines.w._touch(routines.w.entity(actor),revision)
    subjects={actor,JUG,DOOR}
    if effect:subjects.update(effect["subjects"])
    return {"op":"ordinary.routine","subjects":sorted(subjects),"before":{"minute":row[0],"state":row[1],"visit":st},
            "after":{"minute":at,**outcome,"visit":after},"action_effect":effect,"thought_effect":None}
