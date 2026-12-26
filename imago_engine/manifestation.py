"""Bounded negotiated manifestation documents for a local test replica.

Canonical SQLite is only read. Version 1 supports placed entity identity,
geometry and reviewed matter properties, not executable code or native delivery.
The replica stages and validates an entire frame before swapping its state.
A staged/received frame is NOT a durable application receipt.
"""
import hashlib
import json
import re
from .ontology import Invalid, identifier
from .world import Conflict, encode
from .workbench_inspect import open_readonly

VERSION=1
MAX_ENTITIES=256
MAX_BYTES=262144
HASH=re.compile(r"[0-9a-f]{64}")
STREAM=re.compile(r"[0-9a-f]{32}")


def digest(value):
    raw=encode(value).encode()
    if len(raw)>MAX_BYTES:raise Invalid("manifestation budget exceeded")
    return hashlib.sha256(raw).hexdigest()


def validate_state(state):
    if not isinstance(state,dict) or set(state)!={"revision","entities"}:
        raise Invalid("invalid manifestation state")
    if type(state["revision"]) is not int or not 0<=state["revision"]<=2**63-1:
        raise Invalid("invalid revision")
    entities=state["entities"]
    if not isinstance(entities,dict) or len(entities)>MAX_ENTITIES:
        raise Invalid("invalid manifestation entity budget")
    for key,row in entities.items():
        identifier(key)
        if not isinstance(row,dict) or set(row)!={"kind","pattern","frame","position_mm","dimensions_mm","yaw","matter"}:
            raise Invalid("invalid manifestation entity")
        identifier(row["kind"]);identifier(row["frame"])
        if row["pattern"] is not None:identifier(row["pattern"])
        for field in ("position_mm","dimensions_mm"):
            v=row[field]
            if not isinstance(v,list) or len(v)!=3 or any(type(x) is not int or abs(x)>10**9 for x in v):
                raise Invalid("invalid manifestation geometry")
        if any(x<=0 for x in row["dimensions_mm"]) or type(row["yaw"]) is not int or row["yaw"] not in (0,90,180,270):
            raise Invalid("invalid manifestation dimensions/orientation")
        matter=row["matter"]
        if not isinstance(matter,dict) or set(matter)!={"condition","integrity"}:
            raise Invalid("invalid manifestation matter")
        from .ontology import validate_property
        for name,value in matter.items():
            validate_property("matter",name,value)
    digest(state)
    return state


def capture(path):
    db=open_readonly(path)
    try:
        from .migrations import CURRENT
        schema,revision=db.execute("SELECT schema_version,revision FROM world_meta WHERE singleton=1").fetchone()
        if schema!=CURRENT:raise Invalid("unsupported world schema")
        rows=db.execute("""SELECT p.entity,p.frame,p.position_mm,p.dimensions_mm,p.yaw,e.body
           FROM spatial_placements p JOIN entities e ON p.entity=e.id ORDER BY p.entity LIMIT ?""",
                        (MAX_ENTITIES+1,)).fetchall()
        if len(rows)>MAX_ENTITIES:raise Invalid("manifestation entity budget exceeded")
        entities={}
        for r in rows:
            b=json.loads(r["body"])
            properties=b["aspects"]["matter"]["properties"]
            entities[r["entity"]]={"kind":b["kind"],"pattern":b["pattern"],"frame":r["frame"],
                "position_mm":json.loads(r["position_mm"]),"dimensions_mm":json.loads(r["dimensions_mm"]),
                "yaw":r["yaw"],"matter":{k:properties[k] for k in ("condition","integrity")}}
        return validate_state({"revision":revision,"entities":entities})
    finally:db.close()


def negotiate(versions):
    if not isinstance(versions,list) or any(type(v) is not int for v in versions) or VERSION not in versions:
        raise Invalid("unsupported manifestation version")
    return VERSION


def frame(stream,sequence,target,base=None):
    if not isinstance(stream,str) or not STREAM.fullmatch(stream) or type(sequence) is not int or not 1<=sequence<=999999999:
        raise Invalid("invalid stream identity/sequence")
    validate_state(target)
    if base is None:
        if sequence!=1:raise Invalid("snapshot requires fresh stream")
        kind="snapshot";payload=target;previous=None
    else:
        validate_state(base)
        if sequence==1 or target["revision"]<=base["revision"]:raise Invalid("nonadvancing delta")
        kind="delta";previous=digest(base)
        payload={"revision":target["revision"],
                 "upsert":{k:v for k,v in target["entities"].items() if base["entities"].get(k)!=v},
                 "remove":sorted(set(base["entities"])-set(target["entities"]))}
    result={"version":VERSION,"stream":stream,"sequence":sequence,"kind":kind,
            "base_digest":previous,"target_digest":digest(target),"payload":payload}
    digest(result)
    return json.loads(encode(result))


class Replica:
    """In-memory derived view only. No durable native application claim."""
    def __init__(self,stream,versions):
        if not isinstance(stream,str) or not STREAM.fullmatch(stream):raise Invalid("invalid stream")
        self.version=negotiate(versions);self.stream=stream
        self.sequence=0;self._state=None;self._pending=None

    def state(self):
        return json.loads(encode(self._state))

    def stage(self,message):
        if (not isinstance(message,dict) or set(message)!={"version","stream","sequence","kind","base_digest","target_digest","payload"}
                or type(message["version"]) is not int or message["version"]!=self.version
                or message["stream"]!=self.stream or type(message["sequence"]) is not int
                or message["sequence"]!=self.sequence+1 or self._pending is not None):
            raise Conflict("stale, unordered or unnegotiated manifestation")
        receipt=digest(message)
        data=message["payload"]
        if self.sequence==0:
            if message["kind"]!="snapshot" or message["base_digest"] is not None:raise Conflict("fresh snapshot required")
            candidate=json.loads(encode(data))
        else:
            if message["kind"]!="delta" or message["base_digest"]!=digest(self._state):raise Conflict("base mismatch; fresh stream required")
            if (not isinstance(data,dict) or set(data)!={"revision","upsert","remove"}
                    or type(data["revision"]) is not int or data["revision"]<=self._state["revision"]
                    or not isinstance(data["upsert"],dict) or not isinstance(data["remove"],list)
                    or any(not isinstance(k,str) for k in data["remove"])
                    or len(set(data["remove"]))!=len(data["remove"])
                    or set(data["remove"]) & set(data["upsert"])):
                raise Invalid("invalid manifestation delta")
            candidate=self.state()
            candidate["revision"]=data["revision"]
            for key in data["remove"]:
                if key not in candidate["entities"]:raise Conflict("unknown removal")
                del candidate["entities"][key]
            candidate["entities"].update(json.loads(encode(data["upsert"])))
        validate_state(candidate)
        if digest(candidate)!=message["target_digest"]:raise Conflict("target digest mismatch")
        self._pending=(receipt,candidate)
        return {"sequence":message["sequence"],"frame_digest":receipt,"status":"received"}

    def discard(self):
        self._pending=None

    def apply(self,receipt):
        if self._pending is None or self._pending[0]!=receipt:raise Conflict("no matching staged frame")
        _,candidate=self._pending
        self._state=candidate
        self.sequence+=1
        self._pending=None
        return {"sequence":self.sequence,"target_digest":digest(candidate),"status":"applied_in_memory",
                "durable":False}
