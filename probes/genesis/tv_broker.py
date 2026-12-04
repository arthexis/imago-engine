"""One explicitly approved LAN lab launch, no reconnect or public endpoint."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import ssl
import sys
import time
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.projection import atomic_write,bounded_read
from imago_engine.ontology import Invalid
from probes.genesis.context_bridge import Bridge

HELLO=re.compile(r"IMAGOC-TV HELLO ([0-9a-f]{32})")
LAB_INPUT=re.compile(r"IMAGOC-TV INPUT ([0-9a-f]{32}) ([1-9][0-9]{0,5}) (UP|DOWN|LEFT|RIGHT|X|Y|A|B|L3) ([1-9]|[12][0-9]|30)\n")
LAB_ACK=re.compile(r"IMAGOC-TV ACK ([0-9a-f]{32}) ([1-9][0-9]{0,5}) ([A-Za-z_][A-Za-z_0-9]{0,63}) ([0-9]{1,3}) ([0-9]{1,3}) ([0-9]{1,3}) (ready|rearming|disconnected|unreported|unknown) ([0-9]{1,8})\n")
POWER=re.compile(r"IMAGOC-TV POWER ([0-9a-f]{32}) (api-unavailable|subsystem-not-ready|not-focused|no-physical-pad|hold-mismatch|hold-requested)\n")
class TVBroker:
    def __init__(self,world,root,peer,*,lab_input=False):
        self.world=world;self.root=Path(root);self.peer=peer
        self.bridge=Bridge(world,root,"sleeper.actor",{"controller":"sleeper.npc","principal":None,"generation":1},native_map=True,period_realtime=True)
        self.pending=None;self.used=False;self.lab_input=lab_input;self.lab_sequence=0;self.lab_pending=None;self.power=[];self.last_power_at=None;self.status("waiting")
    def status(self,state,**extra):
        atomic_write(self.root/"status.json",(json.dumps({"state":state,"launch":self.pending,"revision":self.world.revision,
            "sequence":self.bridge.sequence,"lab_enabled":self.lab_input,"lab_sequence":self.lab_sequence,"lab_pending":self.lab_pending,**extra},sort_keys=True)+"\n").encode())
    async def lab_sender(self,ws):
        # Local operator queue, only for this already-approved launch.
        # Never read an arbitrary path or replay a sent command.
        path=self.root/"lab-command"
        while True:
            await asyncio.sleep(.05)
            if self.lab_pending is not None:continue
            try:raw=bounded_read(path,128).decode("ascii")
            except FileNotFoundError:continue
            except (Invalid,UnicodeError):path.unlink(missing_ok=True);continue
            m=LAB_INPUT.fullmatch(raw)
            path.unlink(missing_ok=True)
            if not m or m[1]!=self.pending or int(m[2])!=self.lab_sequence+1:continue
            self.lab_pending=int(m[2])
            self.status("ready")
            await ws.send(raw)
    async def handler(self,ws):
        owned=False;approved=False;sender=None
        try:
            if self.used or self.pending is not None or ws.request.path!="/imago/genesis" or ws.remote_address[0]!=self.peer:return
            hello=await asyncio.wait_for(ws.recv(),5)
            m=HELLO.fullmatch(hello) if isinstance(hello,str) else None
            if not m or self.used or self.pending is not None:return
            self.pending=m[1];owned=True;self.status("awaiting_approval")
            closed=asyncio.create_task(ws.wait_closed())
            try:
                for _ in range(2400):
                    if closed.done():return
                    try:yes=bounded_read(self.root/"approve",33)==(self.pending+"\n").encode()
                    except (FileNotFoundError,Invalid):yes=False
                    if yes:break
                    await asyncio.sleep(.05)
                else:return
            finally:
                closed.cancel();await asyncio.gather(closed,return_exceptions=True)
            self.used=True;approved=True
            (self.root/"approve").unlink(missing_ok=True)
            self.bridge.runtime=self.pending
            atomic_write(self.root/"runtime",(self.pending+"\n").encode())
            await ws.send("IMAGOC-TV READY "+self.pending)
            self.status("ready")
            if self.lab_input:sender=asyncio.create_task(self.lab_sender(ws))
            async for message in ws:
                if not isinstance(message,str):return
                if message.startswith("IMAGOC-TV POWER "):
                    m=POWER.fullmatch(message)
                    if not m or m[1]!=self.pending:return
                    if not self.lab_input:continue
                    now=time.monotonic()
                    if self.power and (self.power[-1]["status"]==m[2] or now-self.last_power_at<.4):continue
                    self.last_power_at=now
                    self.power=(self.power+[{"at":time.time(),"status":m[2]}])[-16:]
                    atomic_write(self.root/"power-receipt.json",(json.dumps({"launch":m[1],"history":self.power})+"\n").encode())
                    continue
                if message.startswith("IMAGOC-TV ACK "):
                    m=LAB_ACK.fullmatch(message)
                    if not self.lab_input or not m or m[1]!=self.pending or int(m[2])!=self.lab_pending:return
                    self.lab_sequence=self.lab_pending;self.lab_pending=None
                    atomic_write(self.root/"lab-receipt.json",(json.dumps({"launch":m[1],"sequence":int(m[2]),
                        "scene":m[3],"map":int(m[4]),"x":int(m[5]),"y":int(m[6]),
                        "controller":m[7],"frame":int(m[8]),"revision":self.world.revision})+"\n").encode())
                    self.status("ready");continue
                response=self.bridge.process(message.encode("ascii"))
                if response is None:return
                # Persist a narrow status, never raw guest data or credentials.
                self.status("ready",last_kind=response.split(b"\n",1)[0].split()[-1].decode())
                await ws.send(response.decode("ascii"))
        except (TimeoutError,ConnectionClosed,OSError,Invalid,UnicodeError):
            pass
        finally:
            if sender:
                sender.cancel();await asyncio.gather(sender,return_exceptions=True)
            if owned:
                self.pending=None
                self.status("closed" if approved else "waiting")
            await ws.close()

async def run(args):
    root=args.directory.resolve()
    root.mkdir(mode=0o700)
    if not 1<=args.seconds<=3600:raise ValueError("bounded session required")
    if (args.bind,args.peer) not in (("127.0.0.1","127.0.0.1"),("192.168.1.100","192.168.1.7")):
        raise ValueError("only reviewed private lab topology")
    if args.bind!="127.0.0.1" and args.port!=8889:raise ValueError("reviewed port required")
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.load_cert_chain(args.cert,args.key)
    w=World(root/"world.db")
    try:
        w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
        broker=TVBroker(w,root,args.peer,lab_input=args.lab_input)
        async with serve(broker.handler,args.bind,args.port,ssl=tls,max_size=320,max_queue=2,
                         compression=None,ping_interval=10,ping_timeout=10,close_timeout=1):
            await asyncio.sleep(args.seconds)
    finally:w.close()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--bind",required=True);p.add_argument("--peer",required=True);p.add_argument("--port",type=int,default=8889)
    p.add_argument("--cert",required=True);p.add_argument("--key",required=True);p.add_argument("--seconds",type=int,default=1200)
    p.add_argument("--lab-input",action="store_true",help="Enable local operator frame input for this approved lab launch")
    asyncio.run(run(p.parse_args()))
if __name__=="__main__":main()
