"""Synthetic native door evidence adapter, not a general native renderer.

The reviewed P1 delivery/guest validates the actual runtime receipt. This
journal binds that evidence to the exact staged replica envelope before
dispatch. Durable replica application and observed native sprite are
separate outcomes; never infer full native world application.
"""
import hashlib
import json
import re
from imago_engine.durable_manifestation import envelope, select_asset
from imago_engine.manifestation import capture, frame
from imago_engine.representation import PATTERN, STYLE, sprite_signature, door_sprite
from imago_engine.world import Conflict, encode

ENTITY="door.north"


class DoorReplicaEvidence:
    def __init__(self,replica):
        self.replica=replica
        with replica.tx():
            replica.db.execute("""CREATE TABLE IF NOT EXISTS reviewed_door_evidence(
                envelope_digest TEXT PRIMARY KEY, binding TEXT NOT NULL,
                observation TEXT)""")

    def stage(self,world,library,condition,*,base=None):
        target=capture(world)
        entity=target["entities"].get(ENTITY)
        if not entity or entity["pattern"]!=PATTERN or entity["matter"]["condition"]["value"]!=condition:
            raise Conflict("reviewed door projection does not match canonical state")
        ref,data=select_asset(library,ENTITY,PATTERN,sprite_signature(condition),"sprite",STYLE)
        if data!=door_sprite(condition):raise Conflict("unreviewed door bytes")
        self.replica.put_asset(ref["hash"],data)
        current=self.replica.state()
        if current["state"]!=base:raise Conflict("replica base mismatch")
        message=envelope(frame(self.replica.stream,current["sequence"]+1,target,base),[ref])
        ack=self.replica.stage(message)
        return target,ack,ref

    def bind(self,ack,delivery,ref,revision):
        """Persist intent before native publication; absence stays unknown."""
        if (delivery["entity"]!=ENTITY or delivery["asset_hash"]!=ref["hash"] or
            delivery["revision"]!=revision or delivery["state"]!="pending" or
            not re.fullmatch(r"[0-9a-f]{32}",delivery["runtime"]) or
            type(delivery["sequence"]) is not int or delivery["sequence"]<1):
            raise Conflict("native delivery mismatch")
        binding={k:delivery[k] for k in ("runtime","sequence","revision","entity","asset_hash")}
        checksum=ack["envelope_digest"]
        with self.replica.tx():
            replica,_=self.replica._load()
            row=self.replica.db.execute("SELECT envelope,digest FROM pending WHERE singleton=1").fetchone()
            if not row or row[1]!=checksum:raise Conflict("missing staged envelope")
            message=json.loads(row[0])
            actual,_=self.replica._stage(replica,message)
            state=replica._pending[1]
            if actual!=checksum or message["assets"]!=[ref] or state["revision"]!=revision:
                raise Conflict("native binding does not match staged target")
            self.replica.db.execute("INSERT INTO reviewed_door_evidence VALUES(?,?,NULL)",
                                    (checksum,encode(binding)))
        return checksum

    def reconcile(self,checksum):
        with self.replica.tx():
            row=self.replica.db.execute("SELECT binding,observation FROM reviewed_door_evidence WHERE envelope_digest=?",(checksum,)).fetchone()
            if not row:raise Conflict("unknown native binding")
            if row[1] is None:return {"scope":"reviewed_door_sprite","status":"unknown"}
            return json.loads(row[1])

    def observe(self,checksum,native_receipt,*,observation,frame_sha256):
        # Trusted isolated harness has already verified actual pixel change
        # and Delivery.reconcile. No raw guest message alone grants this.
        if not re.fullmatch(r"[0-9a-f]{64}",frame_sha256):
            raise Conflict("invalid capture digest")
        with self.replica.tx():
            row=self.replica.db.execute("SELECT binding,observation FROM reviewed_door_evidence WHERE envelope_digest=?",(checksum,)).fetchone()
            if not row:raise Conflict("unknown native binding")
            binding=json.loads(row[0])
            if (native_receipt.get("state")!="applied" or
                any(native_receipt.get(k)!=v for k,v in binding.items()) or
                observation!=f'{binding["sequence"]} {binding["revision"]} cracked ok 1\n'.encode()):
                raise Conflict("native evidence mismatch")
            result={"scope":"reviewed_door_sprite","status":"observed",
                    "revision":binding["revision"],"native_sequence":binding["sequence"],
                    "asset_hash":binding["asset_hash"],"capture_sha256":frame_sha256,
                    "observation_sha256":hashlib.sha256(observation).hexdigest()}
            if row[1] is not None:
                if json.loads(row[1])!=result:raise Conflict("conflicting native observation")
            else:
                self.replica.db.execute("UPDATE reviewed_door_evidence SET observation=? WHERE envelope_digest=?",
                                        (encode(result),checksum))
        return result
