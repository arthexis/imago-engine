"""Original deterministic pixel assets and durable, pending-only sprite projections.

A visual asset is never an authority on semantic reality. This first
capability is deliberately restricted to the reviewed oak-door archetype.
"""
import hashlib
import json
import struct
import zlib
from .ontology import Invalid, property_value
from .world import Conflict, encode

PATTERN="oak-door.v1"
STYLE="pixel32.v1"
SIZE=32
LICENSE="Project original fixture"
PROVENANCE="imago_engine.representation:oak-door-pixel32-v1"

def sprite_signature(condition):
    if condition not in ("intact","cracked"):
        raise Invalid("unsupported door representation")
    return {"material":"oak","condition":condition,"view":"front","width":SIZE,"height":SIZE}

def door_sprite(condition):
    """PNG RGBA, transparent background; original authored pixel drawing."""
    sprite_signature(condition)
    pixels=bytearray(SIZE*SIZE*4)
    def put(x,y,c):
        if 0<=x<SIZE and 0<=y<SIZE:
            i=(y*SIZE+x)*4
            pixels[i:i+4]=bytes((*c,255))
    def rect(x0,y0,x1,y1,c):
        for y in range(y0,y1):
            for x in range(x0,x1):
                put(x,y,c)
    rect(5,2,27,31,(62,42,31))
    rect(7,3,25,30,(158,103,59))
    for x in (10,14,18,22):
        rect(x,4,x+1,29,(107,66,42))
    rect(7,4,8,29,(191,139,83))
    rect(24,4,25,29,(91,58,41))
    for y in (8,23):
        rect(6,y,26,y+3,(73,79,87))
        rect(7,y,25,y+1,(123,132,140))
        for x in (8,23):
            put(x,y+1,(181,173,148))
    rect(20,15,24,19,(73,79,87))
    rect(21,16,23,18,(212,168,81))
    if condition=="cracked":
        # Surface fissure, no implication of unlocking, hinge failure or passage.
        for x,y in ((15,5),(15,6),(16,7),(16,8),(15,9),(15,10),(14,11),
                    (15,12),(16,13),(16,14),(17,15),(16,16),(15,17),
                    (15,18),(14,19),(15,20),(16,21),(16,22),(17,23),
                    (17,24),(16,25),(15,26),(15,27)):
            put(x,y,(43,30,26))
    def chunk(name,data):
        return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data)&0xffffffff)
    raw=b"".join(b"\0"+pixels[y*SIZE*4:(y+1)*SIZE*4] for y in range(SIZE))
    # Store pixels without platform-dependent compression heuristics.
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",SIZE,SIZE,8,6,0,0,0))
            +chunk(b"IDAT",zlib.compress(raw,0))+chunk(b"IEND",b""))

def seed_door_library(library):
    known=lambda value: property_value("known",value,"fixture")
    defaults={"matter":{"material":known("oak"),"integrity":known(1),"hinge_resistance":known(70),"condition":known("intact")},
              "forces":{"velocity":known([0,0,0])},"space":{"traversable":known(False)},"life":{"alive":known(False)}}
    library.register_pattern(PATTERN,"door",defaults)
    for condition in ("intact","cracked"):
        library.register_variant(PATTERN,sprite_signature(condition),"sprite",STYLE,door_sprite(condition),
                                 provenance=PROVENANCE,license=LICENSE)

def resolve_sprite(library,condition):
    if library is None:
        raise Invalid("Supernal Library required")
    signature=sprite_signature(condition)
    row=library.lookup(PATTERN,signature,"sprite",STYLE)
    if row is None:
        raise Invalid("missing sprite variant")
    data=library.asset(row["hash"])
    # Exact original reference bytes are the bounded validation policy for P1,
    # not a general PNG safety validator or generated-asset approval mechanism.
    if data!=door_sprite(condition) or row["provenance"]!=PROVENANCE or row["license"]!=LICENSE:
        raise Invalid("unreviewed sprite variant")
    return {"pattern":PATTERN,"signature":signature,"role":"sprite","style":STYLE,
            "hash":row["hash"],"width":SIZE,"height":SIZE}

def crack_plan(entity,library):
    def gap(*names):
        return {"status":"capability_gap","capability_gaps":list(names)}
    if entity["kind"]!="door" or entity["pattern"]!=PATTERN:
        return gap("matter.crack_condition_model","representation.compatible_archetype")
    matter=entity["aspects"]["matter"]["properties"]
    if matter["material"]["state"]!="known" or matter["material"]["value"]!="oak":
        return gap("matter.compatible_material")
    condition=matter.get("condition",{})
    if condition.get("state")!="known":
        return gap("matter.known_condition")
    if condition["value"]=="cracked":
        return {"status":"already_satisfied"}
    if condition["value"]!="intact":
        return {"status":"rejected","reason":"cannot crack a non-intact door with this capability"}
    try:
        representation=resolve_sprite(library,"cracked")
    except Invalid:
        return gap("supernal_library.reviewed_cracked_sprite")
    return {"status":"planned","operations":[{"op":"set","id":entity["id"],"arcanum":"matter","property":"condition",
             "value":property_value("known","cracked","imago.proposal")}],
            "postconditions":[{"entity":entity["id"],"property":"matter.condition","equals":"cracked"}],
            "preserve":["integrity scalar","lock state","hinge resistance","traversability","all unrelated state except Time metadata"],
            "representation":representation,"manifestation":{"status":"pending_on_commit","requires":"sprite_projection_adapter"}}

def verify_crack(entity,plan):
    props=entity["aspects"]["matter"]["properties"]
    if entity["kind"]!="door" or entity["pattern"]!=PATTERN or props["material"]["state"]!="known" or props["material"]["value"]!="oak" or props.get("condition",{}).get("state")!="known" or props["condition"]["value"]!="intact":
        raise Conflict("invalid crack baseline")
    op={"op":"set","id":entity["id"],"arcanum":"matter","property":"condition","value":property_value("known","cracked","imago.proposal")}
    if plan["operations"]!=[op] or plan.get("postconditions")!=[{"entity":entity["id"],"property":"matter.condition","equals":"cracked"}]:
        raise Conflict("crack violates semantic frame")
    expected={"pattern":PATTERN,"signature":sprite_signature("cracked"),"role":"sprite","style":STYLE,
              "hash":hashlib.sha256(door_sprite("cracked")).hexdigest(),"width":SIZE,"height":SIZE}
    if plan.get("representation")!=expected:
        raise Conflict("invalid representation selection")

class ProjectionQueue:
    """Transactional outbox, not a delivery transport or manifestation receipt."""
    def __init__(self,world):
        self.world=world
        world.db.execute("""CREATE TABLE IF NOT EXISTS sprite_projections(
            revision INTEGER PRIMARY KEY REFERENCES events(revision),
            entity TEXT NOT NULL REFERENCES entities(id),
            representation TEXT NOT NULL,
            asset BLOB NOT NULL,
            state TEXT NOT NULL CHECK(state='pending')
        )""")
    def _record(self,row):
        if row is None:
            return None
        representation=json.loads(row["representation"])
        if hashlib.sha256(row["asset"]).hexdigest()!=representation["hash"]:
            raise Conflict("projection asset corruption")
        return {"revision":row["revision"],"entity":row["entity"],"representation":representation,"state":row["state"]}
    def enqueue(self,revision,entity,representation,library):
        if not self.world.db.in_transaction:
            raise Invalid("projection enqueue requires world transaction")
        if resolve_sprite(library,"cracked")!=representation:
            raise Conflict("library changed after planning")
        data=library.asset(representation["hash"])
        self.world.db.execute("INSERT INTO sprite_projections VALUES(?,?,?,?,?)",(revision,entity,encode(representation),data,"pending"))
        return self.for_revision(revision)
    def for_revision(self,revision):
        return self._record(self.world.db.execute("SELECT * FROM sprite_projections WHERE revision=?",(revision,)).fetchone())
    def pending(self):
        return [self._record(r) for r in self.world.db.execute("SELECT * FROM sprite_projections ORDER BY revision")]
    def bytes_for(self,revision):
        row=self.world.db.execute("SELECT * FROM sprite_projections WHERE revision=?",(revision,)).fetchone()
        if row is None:
            raise Invalid("unknown projection")
        self._record(row)
        return row["asset"]
