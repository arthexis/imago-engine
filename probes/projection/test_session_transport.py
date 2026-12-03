"""Actual native C WSS client + actual Ruby guest consumer; isolated lab."""
import asyncio
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import unittest

from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from session_broker import Broker
from imago_engine.world import World
from imago_engine.library import Library
from imago_engine.casting import Casting
from imago_engine.representation import seed_door_library,PATTERN
from imago_engine.session_projection import Sessions,asset_hash

HERE=Path(__file__).resolve().parent
FRONTEND=r'''#!/usr/bin/env python3
import os,pathlib,sys
cfg=pathlib.Path(sys.argv[sys.argv.index("--config")+1]).read_text()
root=pathlib.Path(next(l.split('"')[1] for l in cfg.splitlines() if l.startswith("savefile_directory")))
mail=root/"mkxp-z/Saves/Imago Session Projection-/ImagoSession"
(mail/"child.pid").write_text(str(os.getpid()))
os.execvp("ruby",["ruby","-e","require ARGV[0]; root=ARGV[1]; id=File.read(File.join(root,'runtime')).strip; count=0; renderer=lambda{|c| count+=1;File.write(File.join(root,'render_count'),count.to_s)}; g=ImagoSessionProjection.new(root,id,{}, {'intact'=>ARGV[2],'cracked'=>ARGV[3]},renderer); loop { g.poll unless File.exist?(File.join(root,'pause')); sleep 0.025 }",os.environ["IMAGO_TEST_RUBY"],str(mail),os.environ["INTACT"],os.environ["CRACKED"]])
'''
class Transport(unittest.IsolatedAsyncioTestCase):
    async def test_native_session_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            cert,key=root/"cert.pem",root/"key.pem"
            subprocess.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:P-256","-nodes","-keyout",str(key),"-out",str(cert),"-days","1","-subj","/CN=localhost","-addext","subjectAltName=DNS:localhost"],check=True,capture_output=True)
            tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.load_cert_chain(cert,key)
            w=World(root/"world");l=Library(root/"library");seed_door_library(l)
            w.commit("seed","operator",0,[l.instantiate(PATTERN,"door.north")],role="operator")
            s=Sessions(w,l);broker=Broker(s)
            frontend=root/"retroarch";frontend.write_text(FRONTEND);frontend.chmod(0o700)
            home=root/"home";home.mkdir()
            launcher=root/"launcher";launcher.write_bytes(Path(os.environ["IMAGO_SESSION_CLIENT"]).read_bytes());launcher.chmod(0o700)
            (root/"relay.ca.pem").write_bytes(cert.read_bytes());(root/"relay.name").write_text("localhost\n")
            env=dict(os.environ,HOME=str(home),IMAGO_TEST_RUBY=str(HERE/"session_consumer.rb"),INTACT=asset_hash("intact"),CRACKED=asset_hash("cracked"))
            async def until(pred,seconds=20):
                for _ in range(seconds*20):
                    try:
                        value=pred()
                        if value:return value
                    except FileNotFoundError:pass
                    await asyncio.sleep(.05)
                self.fail("timed out waiting for condition")
            def listener(b,port=0):
                return serve(b.handler,"127.0.0.1",port,ssl=tls,max_size=512,max_queue=2,ping_interval=1,ping_timeout=2,close_timeout=1,compression=None)
            server=await listener(broker);port=server.sockets[0].getsockname()[1]
            (root/"relay.url").write_text(f"wss://127.0.0.1:{port}/imago/projection\n")
            proc=None
            try:
                proc=await asyncio.create_subprocess_exec(str(launcher),env=env)
                await until(lambda:broker.pairing is not None)
                launch=broker.pairing.launch
                mail=next(home.glob(".imago-p1-session/run-*/saves/mkxp-z/Saves/Imago Session Projection-/ImagoSession"))
                child=int((mail/"child.pid").read_text())
                self.assertEqual((await broker.pump())["status"],"offline")
                broker.approve(launch)
                await until(lambda:broker.active is not None)
                self.assertEqual((await broker.pump())["frame"]["kind"],"snapshot")
                self.assertEqual((mail/"render_count").read_text(),"1")
                g=broker.active.generation
                c=Casting(w,l);p=c.preview("crack door",actor="operator",role="operator");c.cast(p["preview_id"],actor="operator",role="operator")
                (mail/"pause").touch();await asyncio.sleep(.1)
                task=asyncio.create_task(broker.pump())
                await until(lambda:"delta" in (mail/"projection").read_text())
                await broker.active.ws.close()
                self.assertEqual((await task)["status"],"uncertain")
                self.assertEqual(s.frames(launch)[1]["state"],"pending")
                (mail/"pause").unlink()
                await until(lambda:broker.active is not None and s.frames(launch)[1]["state"]=="applied")
                self.assertGreater(broker.active.generation,g)
                self.assertEqual((mail/"render_count").read_text(),"2")
                self.assertEqual((await broker.pump())["status"],"idle")
                os.kill(child,0)
                # Spoofing public launch ID doesn't grant access.
                async with connect(f"wss://127.0.0.1:{port}/imago/projection",ssl=ssl.create_default_context(cafile=str(cert)),server_hostname="localhost") as bad:
                    await bad.send(f"IMAGOP2 HELLO {launch} {'0'*32} -")
                    await asyncio.wait_for(bad.wait_closed(),5)
                g=broker.active.generation
                server.close();await server.wait_closed();w.close()
                w=World(root/"world");s=Sessions(w,l);broker=Broker(s);server=await listener(broker,port)
                await until(lambda:broker.active is not None)
                self.assertGreater(broker.active.generation,g)
                self.assertEqual((await broker.pump())["status"],"idle")
                self.assertEqual(int((mail/"child.pid").read_text()),child)
                proc.terminate();await asyncio.wait_for(proc.wait(),5)
                await until(lambda:broker.active is None)
                proc=await asyncio.create_subprocess_exec(str(launcher),env=env)
                await until(lambda:broker.pairing is not None)
                fresh=broker.pairing.launch;self.assertNotEqual(fresh,launch)
                broker.approve(fresh,retire=launch)
                await until(lambda:broker.active is not None)
                result=await broker.pump()
                self.assertEqual((result["frame"]["kind"],result["frame"]["sequence"],result["frame"]["condition"]),("snapshot",1,"cracked"))
                self.assertEqual(w.revision,2)
                self.assertEqual((await broker.pump())["status"],"idle")
            finally:
                if proc is not None and proc.returncode is None:
                    proc.terminate();await asyncio.wait_for(proc.wait(),5)
                server.close();await server.wait_closed();w.close();l.close()
if __name__=="__main__":unittest.main()
