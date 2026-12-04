"""Native C launcher + TLS broker + mock mailbox consumer; not physical acceptance."""
import asyncio
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import unittest
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from probes.genesis.tv_broker import TVBroker

FRONTEND=r'''#!/usr/bin/env python3
import pathlib,sys,time
cfg=pathlib.Path(sys.argv[sys.argv.index("--config")+1]).read_text()
root=pathlib.Path(next(l.split('"')[1] for l in cfg.splitlines() if l.startswith("savefile_directory")))
mail=root/"mkxp-z/Saves/Imago Apartment-/ImagoContext"
id=(mail/"runtime").read_text().strip()
(mail/"awake-status").write_text("hold-requested\n")
def request(seq,base,verb,target):
    (mail/"request").write_text(f"IMAGOC1 {id} {seq} {base} {verb} {target}\n")
    for _ in range(400):
        try:
            r=(mail/"response").read_text()
            if r.startswith(f"IMAGOC1 {id} {seq} "):return r
        except FileNotFoundError:pass
        time.sleep(.025)
    raise RuntimeError("missing response")
for _ in range(400):
    if (mail/"approved").exists():break
    time.sleep(.025)
else:raise RuntimeError("missing approval")
assert "MAP 1 6 5 0 0 1" in request(1,0,"sync","map")
assert "MAP 1 7 5 0 0 1" in request(2,1,"move","right")
assert "MAP 1 8 5 0 0 1" in request(3,2,"move","right")
assert "open " in request(4,0,"menu","door.bedroom")
assert "MAP 1 8 5 1 0 1" in request(5,3,"open","door.bedroom")
assert "MAP 2 5 5 1 0 1" in request(6,4,"traverse","door.bedroom")
(mail/"passed").write_text("ok\n")
for seq,key,frames,scene in ((1,"RIGHT",8,"Scene_Map"),(2,"L3",2,"Scene_ImagoContext")):
    while True:
        try:
            raw=(mail/"lab-input").read_text()
            if raw==f"IMAGOC-TV INPUT {id} {seq} {key} {frames}\n":
                tmp=mail/"lab-receipt.tmp"
                tmp.write_text(f"IMAGOC-TV ACK {id} {seq} {scene} 2 5 5 ready 60\n")
                tmp.replace(mail/"lab-receipt")
                break
        except FileNotFoundError:pass
        time.sleep(.025)
while True:time.sleep(.1)
'''
class TVTransport(unittest.IsolatedAsyncioTestCase):
    async def test_approved_native_launch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);home=root/"home";home.mkdir();mail=root/"broker";mail.mkdir(mode=0o700)
            cert=root/"relay.ca.pem";key=root/"key.pem"
            subprocess.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:P-256","-nodes",
                "-keyout",str(key),"-out",str(cert),"-days","1","-subj","/CN=localhost",
                "-addext","subjectAltName=DNS:localhost"],check=True,capture_output=True)
            tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.load_cert_chain(cert,key)
            w=World(root/"world.db")
            w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
            broker=TVBroker(w,mail,"127.0.0.1",lab_input=True)
            launch=root/"launcher";launch.write_bytes(Path(os.environ["IMAGO_TV_CLIENT"]).read_bytes());launch.chmod(0o700)
            frontend=root/"retroarch";frontend.write_text(FRONTEND);frontend.chmod(0o700)
            (root/"relay.name").write_text("localhost\n")
            proc=None
            async def until(pred):
                for _ in range(400):
                    try:
                        r=pred()
                        if r:return r
                    except FileNotFoundError:pass
                    await asyncio.sleep(.05)
                self.fail("timeout")
            async with serve(broker.handler,"127.0.0.1",0,ssl=tls,max_size=320,compression=None,ping_interval=1,ping_timeout=2) as server:
                port=server.sockets[0].getsockname()[1];url=f"wss://127.0.0.1:{port}/imago/genesis"
                (root/"relay.url").write_text(url+"\n")
                try:
                    proc=await asyncio.create_subprocess_exec(str(launch),env=dict(os.environ,HOME=str(home)))
                    id=await until(lambda:broker.pending)
                    guest=next(home.glob(".imago-genesis-tv/run-*/saves/mkxp-z/Saves/Imago Apartment-/ImagoContext"))
                    self.assertFalse((guest/"approved").exists())
                    (mail/"approve").write_text("0"*32+"\n")
                    await asyncio.sleep(.2);self.assertEqual(w.revision,1)
                    self.assertFalse((guest/"approved").exists())
                    self.assertFalse((mail/"power-receipt.json").exists())
                    (mail/"approve").write_text(id+"\n")
                    await until(lambda:(guest/"passed").exists())
                    self.assertEqual(w.revision,5)
                    self.assertEqual(broker.bridge.sequence,6)
                    self.assertTrue(broker.used)
                    (mail/"lab-command").write_text(f"IMAGOC-TV INPUT {id} 1 RIGHT 8\n")
                    await until(lambda:(mail/"lab-receipt.json").exists())
                    import json
                    power=await until(lambda: json.loads((mail/"power-receipt.json").read_text()))
                    self.assertEqual(power["launch"],id)
                    self.assertEqual([e["status"] for e in power["history"]],["hold-requested"])
                    receipt=json.loads((mail/"lab-receipt.json").read_text())
                    self.assertEqual((receipt["sequence"],receipt["scene"],receipt["map"],receipt["x"],receipt["y"]),(1,"Scene_Map",2,5,5))
                    (mail/"lab-command").write_text(f"IMAGOC-TV INPUT {id} 2 L3 2\n")
                    await until(lambda:broker.lab_sequence==2)
                    receipt=json.loads((mail/"lab-receipt.json").read_text())
                    self.assertEqual((receipt["sequence"],receipt["scene"]),(2,"Scene_ImagoContext"))
                    self.assertEqual(w.revision,5)
                    # No second connection may inherit approved authority.
                    async with connect(url,ssl=ssl.create_default_context(cafile=str(cert)),server_hostname="localhost") as bad:
                        try:await bad.send("IMAGOC-TV HELLO "+id)
                        except ConnectionClosed:pass
                        await asyncio.wait_for(bad.wait_closed(),5)
                    self.assertEqual(w.revision,5)
                finally:
                    if proc and proc.returncode is None:proc.terminate();await asyncio.wait_for(proc.wait(),6)
                    if broker.pending is not None:await until(lambda:broker.pending is None)
                    w.close()
if __name__=="__main__":unittest.main()
