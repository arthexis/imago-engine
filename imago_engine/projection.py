"""Local single-consumer projection delivery; independent world/stream revisions.

The mailbox directory is a trusted private transport boundary. This is not
remote authentication. A new runtime requires explicit snapshot/resync (future).
"""
import hashlib
import os
from pathlib import Path
import re
import tempfile
from .ontology import Invalid, identifier
from .world import Conflict
from .representation import ProjectionQueue, door_sprite

RUNTIME=re.compile(r"[0-9a-f]{32}")
HASH=re.compile(r"[0-9a-f]{64}")
MAX_REV=999999999

def atomic_write(path,data):
    fd,tmp=tempfile.mkstemp(prefix=".stage-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as out:
            out.write(data);out.flush();os.fsync(out.fileno())
        os.replace(tmp,path)
        fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def bounded_read(path,limit):
    with path.open("rb") as f:
        data=f.read(limit+1)
    if len(data)>limit:
        raise Invalid("oversized receipt")
    return data

class Delivery:
    def __init__(self,world,mailbox):
        self.w=world
        self.queue=ProjectionQueue(world)
        self.root=Path(mailbox).resolve(strict=True)
        if not self.root.is_dir() or self.root.stat().st_uid!=os.getuid() or self.root.stat().st_mode&0o077:
            raise Invalid("private owner-only mailbox directory required")
        world.db.executescript("""
        CREATE TABLE IF NOT EXISTS projection_runtime(singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            runtime TEXT NOT NULL, entity TEXT NOT NULL REFERENCES entities(id));
        CREATE TABLE IF NOT EXISTS projection_delivery(
            sequence INTEGER PRIMARY KEY, revision INTEGER UNIQUE NOT NULL REFERENCES sprite_projections(revision),
            runtime TEXT NOT NULL, entity TEXT NOT NULL, asset_hash TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('pending','applied')));
        """)
    def bind(self,runtime,entity):
        if not isinstance(runtime,str) or not RUNTIME.fullmatch(runtime):
            raise Invalid("invalid runtime identity")
        identifier(entity)
        body=self.w.entity(entity)
        if body["pattern"]!="oak-door.v1":
            raise Invalid("unsupported projection target")
        # Explicit local binding must match the guest's initial ready message.
        if bounded_read(self.root/"ready",128)!=f"IMAGOP1 READY {runtime} {entity} 0\n".encode():
            raise Conflict("guest identity/binding mismatch")
        with self.w.tx():
            self.w.db.execute("INSERT OR IGNORE INTO projection_runtime VALUES(1,?,?)",(runtime,entity))
            r=self.w.db.execute("SELECT runtime,entity FROM projection_runtime").fetchone()
            if tuple(r)!=(runtime,entity):
                raise Conflict("different runtime; snapshot/resync required")
    def _binding(self):
        r=self.w.db.execute("SELECT runtime,entity FROM projection_runtime").fetchone()
        if not r:raise Invalid("bind runtime first")
        return r
    def next(self):
        """Allocate once; publish same typed projection after interrupted delivery."""
        with self.w.tx():
            b=self._binding()
            pending=self.w.db.execute("SELECT * FROM projection_delivery WHERE state='pending' ORDER BY sequence LIMIT 1").fetchone()
            if pending:
                return dict(pending)
            row=self.w.db.execute("""SELECT revision,entity FROM sprite_projections
                WHERE revision NOT IN (SELECT revision FROM projection_delivery)
                ORDER BY revision LIMIT 1""").fetchone()
            if not row:return None
            if row["entity"]!=b["entity"]:
                raise Conflict("projection targets an unbound entity")
            p=self.queue.for_revision(row["revision"])
            n=self.w.db.execute("SELECT coalesce(max(sequence),0)+1 FROM projection_delivery").fetchone()[0]
            if n>MAX_REV or row["revision"]>MAX_REV:raise Conflict("projection counter exhausted")
            self.w.db.execute("INSERT INTO projection_delivery VALUES(?,?,?,?,?,'pending')",
                (n,row["revision"],b["runtime"],b["entity"],p["representation"]["hash"]))
            return dict(self.w.db.execute("SELECT * FROM projection_delivery WHERE sequence=?",(n,)).fetchone())
    def publish(self):
        d=self.next()
        if d is None:return None
        data=self.queue.bytes_for(d["revision"])
        if hashlib.sha256(data).hexdigest()!=d["asset_hash"] or data!=door_sprite("cracked"):
            raise Conflict("unapproved projection bytes")
        # Fixed filenames, no guest-controlled paths. Stage asset before command.
        atomic_write(self.root/"sprite.png",data)
        record="IMAGOP1 CAST {runtime} {sequence} {revision} {entity} {asset_hash}\n".format(**d)
        atomic_write(self.root/"projection",record.encode("ascii"))
        return d
    def reconcile(self):
        with self.w.tx():
            b=self._binding()
            data=bounded_read(self.root/"receipt",320)
            m=re.fullmatch(rb"IMAGOP1 APPLIED ([0-9a-f]{32}) ([1-9][0-9]{0,8}) ([1-9][0-9]{0,8}) ([a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}) ([0-9a-f]{64})\n",data)
            if not m:raise Conflict("incomplete or invalid receipt")
            runtime,seq,rev,entity,asset=m.groups()
            row=self.w.db.execute("SELECT * FROM projection_delivery WHERE sequence=?",(int(seq),)).fetchone()
            if not row or (runtime.decode(),int(rev),entity.decode(),asset.decode())!=(row["runtime"],row["revision"],row["entity"],row["asset_hash"]) or (row["runtime"],row["entity"])!=(b["runtime"],b["entity"]):
                raise Conflict("receipt does not match dispatched projection")
            duplicate=row["state"]=="applied"
            if not duplicate:
                self.w.db.execute("UPDATE projection_delivery SET state='applied' WHERE sequence=?",(int(seq),))
            return {**dict(row),"state":"applied","duplicate":duplicate}
    def status(self):
        return [dict(r) for r in self.w.db.execute("SELECT * FROM projection_delivery ORDER BY sequence")]
