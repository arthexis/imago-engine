"""Loopback lab WSS adapter, separate from accepted P0 protocol.

One explicitly approved launch, proof in memory / digest at rest. No remote
operator endpoint; local trusted owner invokes approve() and pump().
"""
import asyncio
from dataclasses import dataclass
import re
from websockets.exceptions import ConnectionClosed
from imago_engine.session_projection import hash_proof
from imago_engine.world import Conflict
from imago_engine.ontology import Invalid

HEX=r"[0-9a-f]{32}"
N=r"[1-9][0-9]{0,8}"
RECEIPT=rf"(?:-|{N}:{N}:(?:intact|cracked):[0-9a-f]{{64}})"
HELLO=re.compile(rf"IMAGOP2 HELLO ({HEX}) ({HEX}) ({RECEIPT})")
ACK=re.compile(rf"IMAGOP2 ACK ({HEX}) ({HEX}) ({N}) ({RECEIPT})")

@dataclass
class Link:
    launch:str
    ws:object
    generation:int=0
    approval:object=None
    waiter:object=None
    waiting_sequence:int=0

class Broker:
    def __init__(self,sessions,peer="127.0.0.1"):
        self.s=sessions;self.peer=peer;self.active=None;self.pairing=None
    def approve(self,launch,*,retire=None):
        p=self.pairing
        if p is None or p.launch!=launch or p.approval.done():raise Conflict("no matching pending enrollment")
        p.approval.set_result(retire)
    async def handler(self,ws):
        link=None
        try:
            if ws.request.path!="/imago/projection" or ws.remote_address[0]!=self.peer:return
            hello=await asyncio.wait_for(ws.recv(),5)
            m=HELLO.fullmatch(hello) if isinstance(hello,str) else None
            if not m:return
            launch,proof,receipt=m.groups();digest=hash_proof(proof)
            del proof,hello,m
            link=Link(launch,ws)
            if not self.s.authenticate(launch,digest):
                # Known launch with incorrect proof cannot become a pairing.
                if self.s.w.db.execute("SELECT 1 FROM projection_sessions WHERE launch=?",(launch,)).fetchone():return
                if receipt!="-" or self.pairing is not None:return
                link.approval=asyncio.get_running_loop().create_future();self.pairing=link
                closed=asyncio.create_task(ws.wait_closed())
                try:
                    done,_=await asyncio.wait((link.approval,closed),timeout=120,return_when=asyncio.FIRST_COMPLETED)
                    if link.approval not in done or closed in done:return
                    retire=link.approval.result()
                finally:
                    for future in (link.approval,closed):
                        future.cancel()
                    await asyncio.gather(link.approval,closed,return_exceptions=True)
                if self.active is not None:return  # old launch must be stopped first
                self.s.enroll(launch,digest,retire=retire)
                self.pairing=None
            state=self.s.reconnect(launch,digest,receipt)
            link.generation=state["generation"]
            old=self.active;self.active=link
            if old is not None:await old.ws.close()
            await ws.send(f"IMAGOP2 READY {self.s.world_id} {launch} {link.generation} {state['state']}")
            if state["state"]!="ready":return
            async for message in ws:
                if self.active is not link:return
                m=ACK.fullmatch(message) if isinstance(message,str) else None
                if not m or (m[1],m[2],int(m[3]))!=(self.s.world_id,launch,link.generation) or m[4]=="-":return
                row=self.s.acknowledge(launch,link.generation,m[4])
                if link.waiter is not None and not link.waiter.done() and (row is None or row["sequence"]==link.waiting_sequence):
                    link.waiter.set_result(row)
                if row is None:return
        except (TimeoutError,OSError,ConnectionClosed,Conflict,Invalid):
            pass
        finally:
            if link is not None:
                if self.pairing is link:self.pairing=None
                if self.active is link:
                    self.active=None
                    self.s.disconnect(link.launch,link.generation)
                if link.waiter is not None and not link.waiter.done():link.waiter.set_result(None)
            await ws.close()
    async def pump(self):
        """Dispatch one pending canonical frame. A timeout is uncertainty."""
        c=self.active
        if c is None:return {"status":"offline"}
        if c.waiter is not None:return {"status":"busy"}
        row=self.s.next(c.launch,c.generation)
        if row is None:return {"status":"idle"}
        c.waiter=asyncio.get_running_loop().create_future()
        c.waiting_sequence=row["sequence"]
        try:
            await c.ws.send(self.s.command(row,c.generation))
            r=await asyncio.wait_for(asyncio.shield(c.waiter),25)
            return {"status":"applied","frame":r} if r else {"status":"uncertain"}
        except (TimeoutError,OSError,ConnectionClosed):
            await c.ws.close()
            return {"status":"uncertain"}
        finally:c.waiter=None;c.waiting_sequence=0
