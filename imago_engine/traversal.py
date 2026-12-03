"""Reviewed bounded ordinary traversal, independent of authoring placement.

All execution enters World.commit; only the trusted operator adapter exists.
No actor/controller authentication, physics impulses, gravity or spell casting.
"""
from fractions import Fraction
from .geometry import (Geometry,PLANES,LIMIT,add,sub,rotate,vector,metres,load,dump,
                       yaw,box,contains,overlaps,transformed_box,provenance)
from .ontology import Invalid,identifier
from .postures import collision_boxes,stance

MAX_STEP_MM=2000
MAX_FRAMES=256
MAX_CANDIDATES=512
SCHEMA=(
    """CREATE TABLE spatial_portals(
        entity TEXT PRIMARY KEY REFERENCES entities(id),
        source TEXT NOT NULL REFERENCES spatial_frames(id),
        target TEXT NOT NULL REFERENCES spatial_frames(id),
        plane TEXT NOT NULL CHECK(plane IN ('physical','twilight')),
        source_lower TEXT NOT NULL,source_upper TEXT NOT NULL,
        target_lower TEXT NOT NULL,target_upper TEXT NOT NULL,
        source_anchor TEXT NOT NULL,target_anchor TEXT NOT NULL,
        yaw_delta INTEGER NOT NULL CHECK(yaw_delta IN (0,90,180,270)),
        bidirectional INTEGER NOT NULL CHECK(bidirectional IN (0,1)),
        provenance TEXT NOT NULL,CHECK(source<>target))""",
    "CREATE INDEX spatial_portals_source ON spatial_portals(source,plane,entity)",
    "CREATE INDEX spatial_portals_target ON spatial_portals(target,plane,entity)",
)
def install(db):
    for sql in SCHEMA:db.execute(sql)

def envelope(a,b):
    return tuple(min(x,y) for x,y in zip(a[0],b[0])),tuple(max(x,y) for x,y in zip(a[1],b[1]))

def swept_overlap(moving,delta,obstacle):
    """Exact continuous translating AABB intersection, open face contact.

    Strict spatial overlap at any t in [0,1] blocks; touching only is legal.
    Fractions avoid float epsilon and diagonal bounding-box false positives.
    """
    start,end=Fraction(0),Fraction(1)
    for lo,hi,v,olo,ohi in zip(*moving,delta,*obstacle):
        if v==0:
            if hi<=olo or lo>=ohi:return False
            continue
        a,b=Fraction(olo-hi,v),Fraction(ohi-lo,v)
        start=max(start,min(a,b));end=min(end,max(a,b))
        if start>=end:return False
    return start<end

def inverse(bounds,translation,angle):
    inv=(-angle)%360
    return transformed_box(bounds,rotate(tuple(-x for x in translation),inv),inv)

class Traversal:
    def __init__(self,world):self.w=world;self.db=world.db;self.g=Geometry(world)
    def _to_root(self,frame):
        chain=self.g._chain(frame)
        t=(0,0,0);r=0
        for row in chain[:-1]:
            t=add(rotate(t,row["yaw"]),load(row["translation_mm"]))
            r=(r+row["yaw"])%360
        return chain[-1],t,r
    def _obstacles(self,frame,plane,bounds,exclude):
        """Broad phase across the common rigid root, pruned by frame bounds.

        Independent roots never collide implicitly. Exceeding a budget is a
        denial, not a truncated answer treated as free space.
        """
        root,t,r=self._to_root(frame)
        query=transformed_box(bounds,t,r)
        queue=[(root,(0,0,0),0)];visited=0;count=0
        while queue:
            row,offset,angle=queue.pop();visited+=1
            if visited>MAX_FRAMES:raise Invalid("spatial frame search budget exceeded")
            local=inverse(query,offset,angle)
            if not overlaps(local,self.g._bounds(row)):continue
            lo,hi=local
            sql="""SELECT * FROM spatial_placements WHERE frame=? AND plane=? AND solid=1
                AND min_x<? AND max_x>? AND min_y<? AND max_y>? AND min_z<? AND max_z>?
                AND entity<>? ORDER BY min_x,entity LIMIT ?"""
            candidates=list(self.db.execute(sql,(row["id"],plane,hi[0],lo[0],hi[1],lo[1],hi[2],lo[2],exclude,MAX_CANDIDATES-count+1)))
            count+=len(candidates)
            if count>MAX_CANDIDATES:raise Invalid("spatial collision candidate budget exceeded")
            for p in candidates:
                body=self.w.entity(p["entity"])
                if body["kind"] in ("door","iris"):
                    gate=body["aspects"]["space"]["properties"].get("traversable",{})
                    if gate.get("state")=="known" and gate.get("value") is True:continue
                for pb in collision_boxes(self.db,p):
                    yield p["entity"],inverse(transformed_box(pb,offset,angle),t,r)
            # Bound even the number of siblings examined; never silently skip.
            children=list(self.db.execute("SELECT * FROM spatial_frames WHERE parent=? ORDER BY id LIMIT ?",(row["id"],MAX_FRAMES+1)))
            if len(children)>MAX_FRAMES or visited+len(queue)+len(children)>MAX_FRAMES:
                raise Invalid("spatial frame search budget exceeded")
            for child in reversed(children):
                co=add(rotate(load(child["translation_mm"]),angle),offset)
                cr=(angle+child["yaw"])%360
                if overlaps(query,transformed_box(self.g._bounds(child),co,cr)):
                    queue.append((child,co,cr))
    def _clear(self,frame,plane,bounds,entity,delta=(0,0,0)):
        moved=(add(bounds[0],delta),add(bounds[1],delta))
        if not contains(self.g._bounds(self.g._frame(frame)),moved):
            raise Invalid("destination outside frame")
        for eid,obstacle in self._obstacles(frame,plane,envelope(bounds,moved),entity):
            if swept_overlap(bounds,delta,obstacle):raise Invalid("movement obstructed by "+eid)
    def _mover(self,id):
        p=self.g.placement(id)
        if not p or p["layer"]!="inhabitants" or not p["solid"] or self.w.entity(id)["kind"] not in ("body","character"):
            raise Invalid("ordinary traversal requires a placed solid inhabitant body")
        if stance(self.db,id) in ("seated","lying"):raise Invalid("stand before movement")
        return p
    def _bounds(self,p):return tuple(vector(v) for v in p["bounds"])
    def _relocate(self,p,frame,position,angle,revision,op,subjects=()):
        # Retain shape, plane, Size, layer and original geometry provenance.
        change=self.g.apply({"op":"geometry.place","id":p["entity"],"frame":frame,
            "plane":p["plane"],"layer":p["layer"],"position":metres(position),
            "dimensions":p["dimensions"],"yaw":angle,"size_scaled":p["size_scaled"],
            "solid":p["solid"],"provenance":p["provenance"]},revision)
        if change is not None:
            change["op"]=op
            change["subjects"]=sorted(set(change["subjects"])|set(subjects))
        return change
    def portal(self,id):
        row=self.db.execute("SELECT * FROM spatial_portals WHERE entity=?",(identifier(id),)).fetchone()
        if row is None:raise Invalid("unknown portal")
        result=dict(row)
        for key in ("source_lower","source_upper","target_lower","target_upper","source_anchor","target_anchor"):
            result[key]=metres(load(result[key]))
        result["bidirectional"]=bool(result["bidirectional"])
        result["unit"]="m"
        return result
    def _gate(self,id,target,*,open_required):
        body=self.w.entity(id);kind={"door":"destination","iris":"iris_destination"}.get(body["kind"])
        if kind is None:raise Invalid("portal requires a door or iris")
        targets=[r[0] for r in self.db.execute("SELECT target FROM relations WHERE source=? AND kind=?",(id,kind))]
        if targets!=[target]:raise Invalid("portal destination relation changed; explicit remapping required")
        state=body["aspects"]["space"]["properties"].get("traversable",{})
        if open_required and not (state.get("state")=="known" and state.get("value") is True):
            raise Invalid("portal is not known open")
    def apply(self,op,revision):
        if not self.db.in_transaction:raise Invalid("traversal requires world transaction")
        action=op["op"]
        if action=="geometry.move":
            if set(op)!={"op","id","position"}:raise Invalid("invalid move operation")
            p=self._mover(op["id"]);old=vector(p["position"]);new=vector(op["position"])
            delta=sub(new,old)
            if delta[2]!=0 or sum(v*v for v in delta)>MAX_STEP_MM**2:
                raise Invalid("ordinary move exceeds horizontal step limit")
            from .carrying import movement_bounds
            self._clear(p["frame"],p["plane"],movement_bounds(self.db,p),p["entity"],delta)
            return self._relocate(p,p["frame"],new,p["yaw"],revision,action)
        if action=="geometry.portal":
            keys={"op","id","source","target","plane","source_lower","source_upper",
                  "target_lower","target_upper","source_anchor","target_anchor","yaw_delta","bidirectional","provenance"}
            if set(op)!=keys:raise Invalid("invalid portal operation")
            id=identifier(op["id"]);source=identifier(op["source"]);target=identifier(op["target"])
            sf,tf=self.g._frame(source),self.g._frame(target)
            if source==target or op["plane"] not in PLANES or type(op["bidirectional"]) is not bool:
                raise Invalid("invalid portal scope")
            # Cross-realm and cross-plane authorization are not part of v1.
            if sf["realm"]!=tf["realm"]:raise Invalid("cross-realm traversal deferred")
            self._gate(id,target,open_required=False)
            sl,su=box(vector(op["source_lower"]),vector(op["source_upper"]))
            tl,tu=box(vector(op["target_lower"]),vector(op["target_upper"]))
            sa,ta=vector(op["source_anchor"]),vector(op["target_anchor"])
            angle=yaw(op["yaw_delta"]);prov=provenance(op["provenance"])
            if not contains(self.g._bounds(sf),(sl,su)) or not contains(self.g._bounds(tf),(tl,tu)):
                raise Invalid("portal aperture outside frame")
            if not all(a<=v<=b for a,v,b in zip(sl,sa,su)) or not all(a<=v<=b for a,v,b in zip(tl,ta,tu)):
                raise Invalid("portal anchor outside aperture")
            if transformed_box((sl,su),sub(ta,rotate(sa,angle)),angle)!=(tl,tu):
                raise Invalid("portal apertures require matching rigid mapping")
            gate=self.g.placement(id)
            if not gate or gate["frame"]!=source or gate["plane"]!=op["plane"] or not overlaps(self._bounds(gate),(sl,su)):
                raise Invalid("portal requires placed gate at source aperture")
            old=self.portal(id) if self.db.execute("SELECT 1 FROM spatial_portals WHERE entity=?",(id,)).fetchone() else None
            self.db.execute("""INSERT INTO spatial_portals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(entity) DO UPDATE SET source=excluded.source,target=excluded.target,plane=excluded.plane,
                source_lower=excluded.source_lower,source_upper=excluded.source_upper,
                target_lower=excluded.target_lower,target_upper=excluded.target_upper,
                source_anchor=excluded.source_anchor,target_anchor=excluded.target_anchor,
                yaw_delta=excluded.yaw_delta,bidirectional=excluded.bidirectional,provenance=excluded.provenance""",
                (id,source,target,op["plane"],dump(sl),dump(su),dump(tl),dump(tu),dump(sa),dump(ta),angle,int(op["bidirectional"]),prov))
            after=self.portal(id)
            if old==after:return None
            self.w._touch(self.w.entity(id),revision)
            subjects={id,source,target}
            if old:subjects.update((old["source"],old["target"]))
            return {"op":action,"subjects":sorted(subjects),"before":old,"after":after}
        if action=="geometry.traverse":
            if set(op)!={"op","id","portal"}:raise Invalid("invalid traversal operation")
            p=self._mover(op["id"]);gate=self.portal(op["portal"])
            if stance(self.db,p["entity"])!="standing":raise Invalid("stand before portal traversal")
            self._gate(gate["entity"],gate["target"],open_required=True)
            current_gate=self.g.placement(gate["entity"])
            if not current_gate or current_gate["frame"]!=gate["source"] or current_gate["plane"]!=gate["plane"] or not overlaps(self._bounds(current_gate),(vector(gate["source_lower"]),vector(gate["source_upper"]))):
                raise Invalid("portal gate geometry changed; explicit remapping required")
            if p["plane"]!=gate["plane"]:raise Invalid("portal plane mismatch")
            if p["frame"]==gate["source"]:a,b="source","target";angle=gate["yaw_delta"]
            elif p["frame"]==gate["target"] and gate["bidirectional"]:a,b="target","source";angle=(-gate["yaw_delta"])%360
            else:raise Invalid("portal not accessible from current frame")
            src=vector(gate[a+"_lower"]),vector(gate[a+"_upper"])
            dst=vector(gate[b+"_lower"]),vector(gate[b+"_upper"])
            from .carrying import movement_bounds
            bounds=movement_bounds(self.db,p)
            if not contains(src,bounds):raise Invalid("body not within source aperture or does not fit")
            self._clear(p["frame"],p["plane"],bounds,p["entity"])
            translation=sub(vector(gate[b+"_anchor"]),rotate(vector(gate[a+"_anchor"]),angle))
            new=add(rotate(vector(p["position"]),angle),translation)
            new_bounds=transformed_box(bounds,translation,angle)
            if not contains(dst,new_bounds):raise Invalid("body does not fit destination aperture")
            self._clear(gate[b],p["plane"],new_bounds,p["entity"])
            return self._relocate(p,gate[b],new,(p["yaw"]+angle)%360,revision,action,(gate["entity"],))
        raise Invalid("unknown traversal operation")
