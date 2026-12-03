"""Deterministic two-room apartment fixture with optional embodiment."""
from .ontology import property_value
from .embodiment import HUMAN
from .genesis import generate

def create(id,kind,**kw):return {"op":"create","id":id,"kind":kind,**kw}
def frame(id,parent,translation,upper):
    return {"op":"geometry.frame","id":id,"realm":"realm","parent":parent,"lower":[0,0,0],
        "upper":upper,"translation":translation,"yaw":0,"grid_origin":[0,0,0],
        "tile":[1,1,1],"provenance":"genesis.apartment.v1"}
def place(id,frame,position,dimensions,*,layer="objects",plane="physical",solid=True,size=500):
    return {"op":"geometry.place","id":id,"frame":frame,"position":position,"dimensions":dimensions,
        "layer":layer,"plane":plane,"solid":solid,"size_scaled":size,"yaw":0,"provenance":"genesis.apartment.v1"}
def gate(id,opened=False):
    return create(id,"door",properties={"space":{"traversable":property_value("known",opened,"fixture")}})
def portal(id,source,target,sl,su,tl,tu,*,angle=0,source_anchor=None,target_anchor=None,bidirectional=True):
    return {"op":"geometry.portal","id":id,"source":source,"target":target,"plane":"physical",
        "source_lower":sl,"source_upper":su,"target_lower":tl,"target_upper":tu,
        "source_anchor":source_anchor or sl,"target_anchor":target_anchor or tl,"yaw_delta":angle,
        "bidirectional":bidirectional,"provenance":"genesis.apartment.v1"}
def human_body(id):
    return create(id,"body",pattern=HUMAN,properties={"life":{"alive":property_value("known",True,"fixture"),"organic_origin":property_value("known","human","fixture")}})
def apartment_operations():
    ops=[create("realm","realm"),create("building","building"),create("bedroom","area"),
        create("living","area"),create("landing","area"),human_body("sleeper.body"),
        human_body("neighbor.body"),create("bed","furniture"),create("table","furniture"),
        gate("door.bedroom"),gate("door.entrance"),
        frame("building",None,[0,0,0],[12,6,3]),
        frame("bedroom","building",[0,0,0],[4,5,3]),
        frame("living","building",[4,0,0],[5,5,3]),
        frame("landing","building",[9,0,0],[3,5,3])]
    for room,width in (("bedroom",4),("living",5),("landing",3)):
        # Individual wall sections around y perimeter; end walls leave explicit apertures.
        for suffix,pos,dim in (("south",[0,0,0],[width,.2,2.8]),("north",[0,4.8,0],[width,.2,2.8])):
            id=room+".wall."+suffix
            ops.extend([create(id,"wall"),place(id,room,pos,dim,layer="architecture"),
                        {"op":"link","source":id,"kind":"part_of","target":"building"}])
        id=room+".ceiling"
        ops.extend([create(id,"ceiling"),place(id,room,[0,0,2.8],[width,5,.2],layer="overhead")])
    for room,x in (("bedroom",0),("bedroom",3.8),("living",4.8)):
        for suffix,y,h in (("a",.2,1.8),("b",3,1.8)):
            id=f"{room}.wall.{int(x*10)}.{suffix}"
            ops.extend([create(id,"wall"),place(id,room,[x,y,0],[.2,h,2.8],layer="architecture"),
                        {"op":"link","source":id,"kind":"part_of","target":"building"}])
    ops.extend([
        place("door.bedroom","bedroom",[3.8,2,0],[.2,1,2.2],layer="architecture"),
        place("door.entrance","living",[4.8,2,0],[.2,1,2.2],layer="architecture"),
        place("sleeper.body","bedroom",[1,2,0],[.6,.6,1.75],layer="inhabitants"),
        place("neighbor.body","living",[2,3.5,0],[.6,.6,1.75],layer="inhabitants"),
        place("bed","bedroom",[.5,.5,0],[2,1,.6]),
        place("table","living",[1,.5,0],[1.2,1,.8]),
        {"op":"link","source":"door.bedroom","kind":"destination","target":"living"},
        {"op":"link","source":"door.entrance","kind":"destination","target":"landing"},
        portal("door.bedroom","bedroom","living",[3,2,0],[4,3,2.2],[0,2,0],[1,3,2.2]),
        portal("door.entrance","living","landing",[4,2,0],[5,3,2.2],[0,2,0],[1,3,2.2]),
    ])
    return ops

def inhabited_apartment_operations():
    ops=apartment_operations()
    for name in ("sleeper","neighbor"):
        actor=name+".actor";mind=name+".mind"
        ops.extend([
            create(actor,"actor"),
            create(mind,"mind",properties={"mind":{"sentient":property_value("known",True,"fixture")}}),
            {"op":"embodiment.bind","actor":actor,"body":name+".body","mind":mind,
             "controller":name+".npc","selectable":name=="sleeper"},
            {"op":"embodiment.recognize_soul","actor":actor,"soul":name+".soul",
             "origin":"natural_development","provenance":"authored adult human history"},
            {"op":"genesis.sheet","actor":actor,"sheet":generate({"mind":["studious"]} if name=="sleeper" else {"forces":["driver"]})},
        ])
    return ops


def playable_apartment_operations():
    ops=inhabited_apartment_operations()
    ops.extend([
        create("concept.stairs","concept",aliases=["stairs","staircase"]),
        create("concept.night","concept",aliases=["night"]),
        create("concept.sleep","concept",aliases=["sleep","rest"]),
        create("concept.food","concept",aliases=["food"]),
        create("concept.water","concept",aliases=["water"]),
        {"op":"mind.knowledge","mind":"neighbor.mind","subject":"concept.sleep","label":"Sleep","facts":[{"property":"function","value":"Rest in a suitable place."}]},
        *[{"op":"mind.knowledge","mind":"sleeper.mind","subject":subject,"label":label,"facts":facts}
          for subject,label,facts in (
              ("concept.stairs","Stairs",[{"property":"structure","value":"A series of steps."},{"property":"function","value":"Connects surfaces at different heights."}]),
              ("concept.night","Night",[{"property":"definition","value":"The period between dusk and dawn."}]),
          )],
        create("crate","object",properties={"matter":{"mass":property_value("known",5,"fixture")}}),
        place("crate","landing",[1,3,0],[.65,.5,.6],size=300),
        {"op":"ordinary.present","id":"crate","label":"Crate","portable":True},
        create("book","book",pattern="book.v1",properties={"matter":{"mass":property_value("known",.5,"fixture")}}),
        place("book","bedroom",[1.7,2,0],[.2,.15,.05],solid=False,size=50),
    ])
    for id,label,portable in (("sleeper.body","Resident",False),("neighbor.body","Neighbor",False),
        ("door.bedroom","Bedroom door",False),("door.entrance","Entrance door",False),
        ("bed","Bed",False),("table","Table",False),("book","Book",True)):
        ops.append({"op":"ordinary.present","id":id,"label":label,"portable":portable})
    ops.extend([
        *[{"op":"set","id":room,"arcanum":"spirit","property":"resonance",
            "value":property_value("known",quality,"genesis.public_soundscape.v1")}
          for room,quality in (("bedroom","restful"),("living","domestic"),("landing","transit"))],
        {"op":"ordinary.surface","id":"bed","profile":"bed"},
        {"op":"ordinary.surface","id":"table","profile":"tabletop"},
        {"op":"ordinary.clearance","id":"table","top":.08,"leg":.08},
        create("chair","furniture",properties={"matter":{"mass":property_value("known",6,"fixture")}}),place("chair","living",[3.1,.5,0],[.7,.7,.45],size=400),
        {"op":"ordinary.present","id":"chair","label":"Chair","portable":False},
        {"op":"ordinary.mobility","id":"chair","friction":600},
        {"op":"ordinary.surface","id":"chair","profile":"seat"},
        {"op":"ordinary.describe","id":"chair","description":"A simple wooden chair.","profile":"none","response":None},
        {"op":"link","source":"neighbor.actor","kind":"home","target":"bedroom"},
        {"op":"link","source":"bedroom","kind":"sleep_place","target":"bed"},
        {"op":"ordinary.schedule","actor":"neighbor.actor","sleep_start":1320,"wake_start":420},
        create("terminal","object"),place("terminal","living",[3.8,3.7,0],[.2,.2,.8],solid=False,size=100),
        {"op":"ordinary.present","id":"terminal","label":"Computer","portable":False},
        {"op":"ordinary.describe","id":"terminal","description":"An old desktop computer, still powered on.","profile":"computer.use.v1","response":"The local directory is displayed."},
        {"op":"ordinary.describe","id":"book","description":"A small paperback with a worn cover.","profile":"book.read.v1","response":"Every journey begins somewhere."},
        {"op":"ordinary.describe","id":"door.bedroom","description":"A plain wooden bedroom door.","profile":"none","response":None},
        {"op":"ordinary.describe","id":"bed","description":"A neatly made bed.","profile":"none","response":None},
        {"op":"ordinary.describe","id":"neighbor.body","description":"A resident of the building.","profile":"person.greeting.v1","response":"Hello there."},
    ])
    return ops
