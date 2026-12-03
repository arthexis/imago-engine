"""Metric geometry v1: deterministic millimetres, local frames, box primitives.

Trusted operator authoring only. This is not movement, collision authorization,
general 3D physics, visibility, or a magical targeting capability.
"""
import json
from decimal import Decimal, InvalidOperation
from .ontology import Invalid, identifier, property_value

# One millimetre of resolution; no tile snapping or implicit unit conversion.
# Bound arithmetic below SQLite signed 64-bit integer limits.
LIMIT=10**9
DEPTH=32
LAYERS=("terrain","architecture","objects","inhabitants","overhead")
PLANES=("physical","twilight")
QUARTERS=(0,90,180,270)
SCHEMA=(
    """CREATE TABLE spatial_frames(
        id TEXT PRIMARY KEY REFERENCES entities(id), realm TEXT NOT NULL REFERENCES entities(id),
        parent TEXT REFERENCES spatial_frames(id), lower_mm TEXT NOT NULL, upper_mm TEXT NOT NULL,
        translation_mm TEXT NOT NULL, yaw INTEGER NOT NULL CHECK(yaw IN (0,90,180,270)),
        grid_origin_mm TEXT NOT NULL, tile_mm TEXT NOT NULL, provenance TEXT NOT NULL)""",
    "CREATE INDEX spatial_frame_parent ON spatial_frames(parent,id)",
    "CREATE INDEX spatial_frame_realm ON spatial_frames(realm,id)",
    """CREATE TABLE spatial_placements(
        entity TEXT PRIMARY KEY REFERENCES entities(id), frame TEXT NOT NULL REFERENCES spatial_frames(id),
        plane TEXT NOT NULL CHECK(plane IN ('physical','twilight')),
        layer TEXT NOT NULL CHECK(layer IN ('terrain','architecture','objects','inhabitants','overhead')),
        position_mm TEXT NOT NULL, dimensions_mm TEXT NOT NULL,
        yaw INTEGER NOT NULL CHECK(yaw IN (0,90,180,270)),
        size_scaled INTEGER CHECK(size_scaled>=0), solid INTEGER NOT NULL CHECK(solid IN (0,1)),
        provenance TEXT NOT NULL,
        min_x INTEGER NOT NULL,min_y INTEGER NOT NULL,min_z INTEGER NOT NULL,
        max_x INTEGER NOT NULL,max_y INTEGER NOT NULL,max_z INTEGER NOT NULL)""",
    "CREATE INDEX spatial_placement_bounds ON spatial_placements(frame,plane,min_x,entity)",
)
def install(db):
    for sql in SCHEMA:db.execute(sql)

def mm(value):
    if type(value) not in (int,float):raise Invalid("metric number required")
    try:
        scaled=Decimal(str(value))*1000
        if not scaled.is_finite() or abs(scaled)>LIMIT or scaled!=scaled.to_integral_value():
            raise Invalid("metric value outside millimetre resolution/range")
        return int(scaled)
    except (InvalidOperation,OverflowError):raise Invalid("invalid metric number")

def vector(value,*,positive=False):
    if not isinstance(value,list) or len(value)!=3:raise Invalid("metric vector requires three coordinates")
    result=tuple(mm(v) for v in value)
    if positive and any(v<=0 for v in result):raise Invalid("positive dimensions required")
    return result

def metres(values):return [v/1000 for v in values]
def dump(values):return json.dumps(values,separators=(",",":"))
def load(value):return tuple(json.loads(value))
def yaw(value):
    if type(value) is not int or value not in QUARTERS:raise Invalid("only quarter-turn yaw supported")
    return value
def provenance(value):
    if not isinstance(value,str) or not value.strip() or len(value)>256 or any(ord(c)<32 for c in value):
        raise Invalid("explicit geometry provenance required")
    return value
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def rotate(point,angle):
    x,y,z=point
    return ((x,y,z),(-y,x,z),(-x,-y,z),(y,-x,z))[angle//90]
def box(lower,upper):
    if any(a>=b for a,b in zip(lower,upper)):raise Invalid("nonempty metric bounds required")
    return lower,upper
def contains(outer,inner):
    return all(a<=b and c<=d for a,b,c,d in zip(outer[0],inner[0],inner[1],outer[1]))
def overlaps(a,b):
    return all(x<q and p<y for x,y,p,q in zip(a[0],a[1],b[0],b[1]))
def transformed_box(bounds,translation,angle):
    lower,upper=bounds
    points=[add(rotate((x,y,z),angle),translation)
            for x in (lower[0],upper[0]) for y in (lower[1],upper[1]) for z in (lower[2],upper[2])]
    return tuple(min(p[i] for p in points) for i in range(3)),tuple(max(p[i] for p in points) for i in range(3))
def fits(dimensions,aperture,*,angles=QUARTERS):
    """Pure box fit; no claim about dynamic access or arbitrary shapes."""
    d,a=vector(dimensions,positive=True),vector(aperture,positive=True)
    if not isinstance(angles,(list,tuple)) or not 1<=len(angles)<=4:raise Invalid("invalid fit orientations")
    return [r for r in sorted(set(yaw(v) for v in angles)) if all(v<=w for v,w in zip(
        (d[1],d[0],d[2]) if r in (90,270) else d,a))]

class Geometry:
    def __init__(self,world):self.w=world;self.db=world.db
    def _frame(self,id):
        row=self.db.execute("SELECT * FROM spatial_frames WHERE id=?",(identifier(id),)).fetchone()
        if row is None:raise Invalid("unknown spatial frame")
        return row
    def frame(self,id):
        r=self._frame(id)
        return {"id":r["id"],"realm":r["realm"],"parent":r["parent"],
                "lower":metres(load(r["lower_mm"])),"upper":metres(load(r["upper_mm"])),
                "translation":metres(load(r["translation_mm"])),"yaw":r["yaw"],
                "grid_origin":metres(load(r["grid_origin_mm"])),"tile":metres(load(r["tile_mm"])),
                "provenance":r["provenance"],"unit":"m"}
    def _bounds(self,r):return load(r["lower_mm"]),load(r["upper_mm"])
    def _chain(self,id):
        result=[];seen=set()
        while id is not None:
            if id in seen or len(result)>=DEPTH:raise Invalid("frame hierarchy exceeds bounds or cycles")
            seen.add(id);r=self._frame(id);result.append(r);id=r["parent"]
        if any(r["realm"]!=result[0]["realm"] for r in result):raise Invalid("cross-realm frame hierarchy")
        return result
    def transform(self,point,source,target):
        p=vector(point);a,b=self._chain(source),self._chain(target)
        if a[-1]["id"]!=b[-1]["id"]:raise Invalid("independent frames require explicit portal")
        for r in a[:-1]:p=add(rotate(p,r["yaw"]),load(r["translation_mm"]))
        for r in reversed(b[:-1]):p=rotate(sub(p,load(r["translation_mm"])),(-r["yaw"])%360)
        if any(abs(v)>LIMIT for v in p):raise Invalid("transformed coordinate out of range")
        return metres(p)
    def tile(self,frame,point):
        r=self._frame(frame);p=vector(point);origin=load(r["grid_origin_mm"]);step=load(r["tile_mm"])
        # Mathematical floor, including negative cells. No snapping of geometry.
        return [(v-o)//s for v,o,s in zip(p,origin,step)]
    def tile_origin(self,frame,cell):
        if not isinstance(cell,list) or len(cell)!=3 or any(type(v) is not int or abs(v)>LIMIT for v in cell):
            raise Invalid("invalid tile coordinate")
        r=self._frame(frame);p=tuple(o+v*s for o,v,s in zip(load(r["grid_origin_mm"]),cell,load(r["tile_mm"])))
        if any(abs(v)>LIMIT for v in p):raise Invalid("tile origin out of range")
        return metres(p)
    def placement(self,entity):
        self.w.entity(entity)
        r=self.db.execute("SELECT * FROM spatial_placements WHERE entity=?",(entity,)).fetchone()
        if r is None:return None
        return self._placement(r)
    def _placement(self,r):
        return {"entity":r["entity"],"frame":r["frame"],"realm":self._frame(r["frame"])["realm"],
                "plane":r["plane"],"layer":r["layer"],"position":metres(load(r["position_mm"])),
                "dimensions":metres(load(r["dimensions_mm"])),"yaw":r["yaw"],"size_scaled":r["size_scaled"],
                "solid":bool(r["solid"]),"provenance":r["provenance"],"unit":"m",
                "bounds":[metres([r["min_x"],r["min_y"],r["min_z"]]),metres([r["max_x"],r["max_y"],r["max_z"]])]}
    def query(self,frame,plane,lower,upper,*,layers=None,solid_only=False,limit=64):
        self._frame(frame)
        if plane not in PLANES or type(solid_only) is not bool or type(limit) is not int or not 1<=limit<=128:
            raise Invalid("invalid spatial query")
        lo,hi=box(vector(lower),vector(upper))
        if layers is None:layers=LAYERS
        if not isinstance(layers,(list,tuple)) or not layers or any(v not in LAYERS for v in layers):raise Invalid("invalid spatial layers")
        layers=sorted(set(layers))
        sql="""SELECT * FROM spatial_placements WHERE frame=? AND plane=? AND min_x<? AND max_x>?
            AND min_y<? AND max_y>? AND min_z<? AND max_z>? AND layer IN ("""+",".join("?" for _ in layers)+")"
        if solid_only:sql+=" AND solid=1"
        sql+=" ORDER BY min_x,entity LIMIT ?"
        rows=list(self.db.execute(sql,[frame,plane,hi[0],lo[0],hi[1],lo[1],hi[2],lo[2],*layers,limit+1]))
        return {"items":[self._placement(r) for r in rows[:limit]],"truncated":len(rows)>limit,
                "scope":"frame_local_geometry_not_visibility_or_collision"}
    def managed(self,entity):
        return bool(self.db.execute("SELECT 1 FROM spatial_frames WHERE id=? UNION ALL SELECT 1 FROM spatial_placements WHERE entity=?",(entity,entity)).fetchone())
    def _sync(self,body,values,revision,*,adopt):
        props=body["aspects"]["space"]["properties"]
        for name,value in values.items():
            prior=props.get(name,{})
            if adopt and prior.get("state")=="known" and prior["value"]!=value:
                raise Invalid("legacy Space property conflicts with explicit geometry: "+name)
            props[name]=property_value("known",value,"geometry.metric.v1")
        self.w._touch(body,revision)
    def apply(self,op,revision):
        if not self.db.in_transaction:raise Invalid("geometry requires world transaction")
        if op["op"]=="geometry.frame":
            keys={"op","id","realm","parent","lower","upper","translation","yaw","grid_origin","tile","provenance"}
            if set(op)!=keys:raise Invalid("invalid frame operation")
            eid,realm=identifier(op["id"]),identifier(op["realm"])
            body=self.w.entity(eid)
            if body["kind"] not in ("area","building","realm") or self.w.entity(realm)["kind"]!="realm":
                raise Invalid("frame and realm require spatial entities")
            if self.managed(eid):raise Invalid("frame already managed; frame edits deferred")
            lo,hi=box(vector(op["lower"]),vector(op["upper"]));t=vector(op["translation"]);r=yaw(op["yaw"])
            origin=vector(op["grid_origin"]);tile=vector(op["tile"],positive=True);source=provenance(op["provenance"])
            parent=op["parent"]
            if parent is None:
                if t!=(0,0,0) or r!=0:raise Invalid("independent frame cannot declare parent transform")
            else:
                chain=self._chain(identifier(parent))
                if len(chain)>=DEPTH or any(x["id"]==eid for x in chain) or chain[0]["realm"]!=realm:
                    raise Invalid("invalid frame parent")
                if not contains(self._bounds(chain[0]),transformed_box((lo,hi),t,r)):
                    raise Invalid("embedded frame outside parent")
            self.db.execute("INSERT INTO spatial_frames VALUES(?,?,?,?,?,?,?,?,?,?)",
                (eid,realm,parent,dump(lo),dump(hi),dump(t),r,dump(origin),dump(tile),source))
            self._sync(body,{"dimensions":metres(sub(hi,lo)),"position":metres(t),"orientation":[0,0,r]},revision,adopt=True)
            return {"op":op["op"],"subjects":sorted(set([eid,realm]+([parent] if parent else []))),"before":None,"after":self.frame(eid)}
        if op["op"]=="geometry.place":
            keys={"op","id","frame","plane","layer","position","dimensions","yaw","size_scaled","solid","provenance"}
            if set(op)!=keys:raise Invalid("invalid placement operation")
            eid=identifier(op["id"]);body=self.w.entity(eid);frame=self._frame(op["frame"])
            if self.db.execute("SELECT 1 FROM spatial_frames WHERE id=?",(eid,)).fetchone():
                raise Invalid("frame cannot also be a placement; use separate footprint")
            plane,layer=op["plane"],op["layer"];size=op["size_scaled"]
            if plane not in PLANES or layer not in LAYERS or type(op["solid"]) is not bool:
                raise Invalid("invalid plane/layer/solid")
            if size is not None and (type(size) is not int or not 0<=size<=LIMIT):raise Invalid("invalid abstract Size")
            p,d=vector(op["position"]),vector(op["dimensions"],positive=True);r=yaw(op["yaw"]);source=provenance(op["provenance"])
            bounds=transformed_box(((0,0,0),d),p,r)
            if not contains(self._bounds(frame),bounds):raise Invalid("placement outside frame")
            old=self.placement(eid)
            # This operation is authoring, not movement. Overlap is allowed; a future
            # occupancy policy distinguishes walls, gas, actors and deliberate placements.
            self.db.execute("""INSERT INTO spatial_placements VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(entity) DO UPDATE SET frame=excluded.frame,plane=excluded.plane,layer=excluded.layer,
                position_mm=excluded.position_mm,dimensions_mm=excluded.dimensions_mm,yaw=excluded.yaw,
                size_scaled=excluded.size_scaled,solid=excluded.solid,provenance=excluded.provenance,
                min_x=excluded.min_x,min_y=excluded.min_y,min_z=excluded.min_z,
                max_x=excluded.max_x,max_y=excluded.max_y,max_z=excluded.max_z""",
                (eid,frame["id"],plane,layer,dump(p),dump(d),r,size,int(op["solid"]),source,*bounds[0],*bounds[1]))
            after=self.placement(eid)
            if old==after:return None
            self._sync(body,{"position":metres(p),"dimensions":metres(d),"orientation":[0,0,r]},revision,adopt=old is None)
            subjects={eid,frame["id"]}
            if old:subjects.add(old["frame"])
            return {"op":op["op"],"subjects":sorted(subjects),"before":old,"after":after}
        raise Invalid("unknown geometry operation")
