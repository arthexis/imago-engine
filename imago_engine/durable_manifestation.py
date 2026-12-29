"""Private durable derived replica with content-addressed asset binding.

This journal is separate from the canonical world. Durable means the local
derived SQLite state and receipt committed atomically, NOT native rendering.
The existing v1 manifestation frame is wrapped by an explicit asset envelope.
No network, executable payload, arbitrary filesystem lookup or world writes.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat

from .manifestation import Replica, STREAM, HASH, digest, validate_state
from .ontology import Invalid, identifier
from .world import Conflict, encode
from .workbench_inspect import open_readonly

MAX_ASSET=8*1024*1024
MAX_TOTAL=32*1024*1024
MAX_REFS=128
MAX_FRAMES=128
ROLES=("sprite","tile","animation","audio","examination")


def asset_bytes(value, expected):
    if (not isinstance(expected,str) or not HASH.fullmatch(expected)
            or not isinstance(value,bytes) or not 0<len(value)<=MAX_ASSET
            or hashlib.sha256(value).hexdigest()!=expected):
        raise Invalid("invalid asset bytes or digest")
    return value


def select_asset(library, entity, pattern, signature, role, style):
    """Exact operator-selected library variant; never infer visual identity."""
    identifier(entity);identifier(pattern);identifier(style)
    if role not in ROLES or not isinstance(signature,dict) or not signature or len(encode(signature))>4096:
        raise Invalid("invalid variant selection")
    db=open_readonly(library)
    try:
        r=db.execute("""SELECT v.hash,v.license,v.provenance,length(a.data) AS size,a.data
          FROM variants v JOIN assets a ON a.hash=v.hash
          WHERE v.pattern=? AND v.signature=? AND v.role=? AND v.style=? AND length(a.data)<=?""",
          (pattern,encode(signature),role,style,MAX_ASSET)).fetchone()
        if r is None:raise Invalid("missing bounded variant")
        data=asset_bytes(r["data"],r["hash"])
        return {"entity":entity,"pattern":pattern,"role":role,"style":style,
                "hash":r["hash"],"bytes":len(data),"license":r["license"],
                "provenance":r["provenance"]},data
    finally:db.close()


def envelope(frame, refs):
    # Every frame supplies the full desired bindings; no implicit stale asset.
    if not isinstance(refs,list) or len(refs)>MAX_REFS:
        raise Invalid("asset reference budget")
    result={"asset_version":1,"frame":frame,"assets":refs}
    digest(result)
    return json.loads(encode(result))


class DurableReplica:
    def __init__(self,root,stream):
        if not isinstance(stream,str) or not STREAM.fullmatch(stream):
            raise Invalid("invalid stream")
        self.root=Path(root).absolute()
        self.root.mkdir(mode=0o700)
        path=self.root/"replica.db"
        self.db=sqlite3.connect(path,isolation_level=None,timeout=5)
        os.chmod(path,0o600)
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript("""
                CREATE TABLE meta(singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                  stream TEXT NOT NULL, sequence INTEGER NOT NULL, state TEXT, state_digest TEXT,
                  refs TEXT NOT NULL, refs_digest TEXT NOT NULL);
                CREATE TABLE assets(hash TEXT PRIMARY KEY, data BLOB NOT NULL);
                CREATE TABLE pending(singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                  envelope TEXT NOT NULL, digest TEXT NOT NULL);
                CREATE TABLE receipts(sequence INTEGER PRIMARY KEY, envelope_digest TEXT UNIQUE NOT NULL,
                  target_digest TEXT NOT NULL, refs_digest TEXT NOT NULL);
            """)
            self.db.execute("INSERT INTO meta VALUES(1,?,0,NULL,NULL,?,?)",
                            (stream,encode([]),digest([])))
            self.stream=stream
        except BaseException:
            self.db.close()
            raise

    @classmethod
    def reopen(cls,root,stream):
        if not isinstance(stream,str) or not STREAM.fullmatch(stream):raise Invalid("invalid stream")
        root=Path(root).absolute()
        path=root/"replica.db"
        for item,kind in ((root,stat.S_ISDIR),(path,stat.S_ISREG)):
            st=item.lstat()
            if not kind(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
                raise Invalid("private replica required")
        obj=cls.__new__(cls)
        obj.root=root
        obj.stream=stream
        obj.db=sqlite3.connect(path.as_uri()+"?mode=rw",uri=True,isolation_level=None,timeout=5)
        try:
            obj.db.execute("PRAGMA synchronous=FULL")
            with obj.tx():
                obj._load()
            return obj
        except BaseException:
            obj.db.close()
            raise

    def close(self):self.db.close()

    @contextlib.contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def _load(self):
        stream,seq,raw,checksum,refs,rd=self.db.execute(
            "SELECT stream,sequence,state,state_digest,refs,refs_digest FROM meta WHERE singleton=1").fetchone()
        if stream!=self.stream or type(seq) is not int or not 0<=seq<=MAX_FRAMES:
            raise Conflict("replica identity mismatch")
        replica=Replica(stream,[1])
        bindings=json.loads(refs)
        if digest(bindings)!=rd:raise Conflict("stored reference digest mismatch")
        if seq:
            state=validate_state(json.loads(raw))
            if digest(state)!=checksum:raise Conflict("stored state digest mismatch")
            row=self.db.execute("SELECT target_digest,refs_digest FROM receipts WHERE sequence=?",(seq,)).fetchone()
            if row!=(checksum,rd):raise Conflict("missing exact application receipt")
            replica.sequence=seq
            replica._state=state
            self._validate_refs(bindings,state)
        elif raw is not None or checksum is not None or bindings!=[]:
            raise Conflict("invalid initial state")
        return replica,bindings

    def put_asset(self,expected,data):
        asset_bytes(data,expected)
        with self.tx():
            old=self.db.execute("SELECT data FROM assets WHERE hash=?",(expected,)).fetchone()
            if old:
                if old[0]!=data:raise Conflict("asset collision or corruption")
                return expected
            if self.db.execute("SELECT coalesce(sum(length(data)),0) FROM assets").fetchone()[0]+len(data)>MAX_TOTAL:
                raise Invalid("asset store budget")
            self.db.execute("INSERT INTO assets VALUES(?,?)",(expected,data))
        return expected

    def _validate_refs(self,refs,state):
        if not isinstance(refs,list) or len(refs)>MAX_REFS:raise Invalid("asset reference budget")
        keys=set()
        for ref in refs:
            if not isinstance(ref,dict) or set(ref)!={"entity","pattern","role","style","hash","bytes","license","provenance"}:
                raise Invalid("invalid asset reference")
            entity=identifier(ref["entity"]);pattern=identifier(ref["pattern"]);style=identifier(ref["style"])
            if ref["role"] not in ROLES or not all(isinstance(ref[k],str) and 0<len(ref[k])<=512 for k in ("license","provenance")):
                raise Invalid("invalid asset metadata")
            if entity not in state["entities"] or state["entities"][entity]["pattern"]!=pattern:
                raise Conflict("asset reference target mismatch")
            key=(entity,ref["role"],style)
            if key in keys:raise Invalid("duplicate asset binding")
            keys.add(key)
            if not isinstance(ref["hash"],str) or not HASH.fullmatch(ref["hash"]) or type(ref["bytes"]) is not int or not 1<=ref["bytes"]<=MAX_ASSET:
                raise Invalid("invalid asset identity")
            row=self.db.execute("SELECT data FROM assets WHERE hash=? AND length(data)=?",(ref["hash"],ref["bytes"])).fetchone()
            if not row:raise Conflict("missing asset")
            asset_bytes(row[0],ref["hash"])

    def _stage(self,replica,message):
        if not isinstance(message,dict) or set(message)!={"asset_version","frame","assets"} or type(message["asset_version"]) is not int or message["asset_version"]!=1:
            raise Invalid("unsupported asset envelope")
        if replica.sequence>=MAX_FRAMES:raise Invalid("replica receipt budget exhausted")
        checksum=digest(message)
        ack=replica.stage(message["frame"])
        self._validate_refs(message["assets"],replica._pending[1])
        return checksum,ack

    def stage(self,message):
        with self.tx():
            replica,_=self._load()
            if self.db.execute("SELECT 1 FROM pending").fetchone():
                raise Conflict("pending frame; reconcile or discard explicitly")
            checksum,ack=self._stage(replica,message)
            self.db.execute("INSERT INTO pending VALUES(1,?,?)",(encode(message),checksum))
        return {"sequence":ack["sequence"],"envelope_digest":checksum,"status":"received","applied":False}

    def apply(self,checksum):
        with self.tx():
            replica,_=self._load()
            row=self.db.execute("SELECT envelope,digest FROM pending WHERE singleton=1").fetchone()
            if not row or row[1]!=checksum:raise Conflict("no matching staged envelope")
            message=json.loads(row[0])
            actual,ack=self._stage(replica,message)
            if actual!=checksum:raise Conflict("staged envelope digest mismatch")
            result=replica.apply(ack["frame_digest"])
            state=replica.state()
            refs=message["assets"]
            rd=digest(refs)
            self.db.execute("UPDATE meta SET sequence=?,state=?,state_digest=?,refs=?,refs_digest=? WHERE singleton=1",
                            (replica.sequence,encode(state),result["target_digest"],encode(refs),rd))
            self.db.execute("INSERT INTO receipts VALUES(?,?,?,?)",(replica.sequence,checksum,result["target_digest"],rd))
            self.db.execute("DELETE FROM pending WHERE singleton=1")
        return self.receipt(checksum)

    def receipt(self,checksum):
        with self.tx():
            self._load()
            row=self.db.execute("SELECT sequence,target_digest,refs_digest FROM receipts WHERE envelope_digest=?",(checksum,)).fetchone()
            if row is None:return None
            return {"sequence":row[0],"envelope_digest":checksum,"target_digest":row[1],
                    "refs_digest":row[2],"status":"applied_to_replica","durable":True,"native_applied":False}

    def state(self):
        with self.tx():
            replica,refs=self._load()
            return {"state":replica.state(),"assets":refs,"sequence":replica.sequence}

    def pending(self):
        """Recover exact staged envelope identity without applying or resending."""
        with self.tx():
            replica,_=self._load()
            row=self.db.execute("SELECT envelope,digest FROM pending WHERE singleton=1").fetchone()
            if row is None:return None
            message=json.loads(row[0])
            actual,ack=self._stage(replica,message)
            if actual!=row[1]:raise Conflict("stored pending digest mismatch")
            return {"sequence":ack["sequence"],"envelope_digest":actual,
                    "target_digest":message["frame"]["target_digest"],
                    "status":"received","applied":False}

    def discard(self,checksum):
        with self.tx():
            self._load()
            if self.db.execute("DELETE FROM pending WHERE digest=?",(checksum,)).rowcount!=1:
                raise Conflict("no matching staged envelope")
