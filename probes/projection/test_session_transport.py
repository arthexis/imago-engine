"""Actual native C WSS client + actual Ruby guest consumer; isolated lab."""
import asyncio
import os
from pathlib import Path
import ssl
import signal
import json
import subprocess
import sys
import tempfile
import unittest

from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from probes.projection.session_broker import Broker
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
if os.environ.get("IMAGO_REAL_FRONTEND"):
    frontend=os.environ["IMAGO_REAL_FRONTEND"]
    out=pathlib.Path(os.environ["IMAGO_SESSION_EVIDENCE"])/("frontend-"+str(os.getpid())+".log")
    fd=os.open(str(out),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.dup2(fd,1);os.dup2(fd,2);os.close(fd)
    os.execv(frontend,[frontend,"--verbose"]+sys.argv[1:])
os.execvp("ruby",["ruby","-e","require ARGV[0]; root=ARGV[1]; id=File.read(File.join(root,'runtime')).strip; count=0; renderer=lambda{|c| count+=1;File.write(File.join(root,'render_count'),count.to_s)}; g=ImagoSessionProjection.new(root,id,{}, {'intact'=>ARGV[2],'cracked'=>ARGV[3]},renderer); loop { g.poll unless File.exist?(File.join(root,'pause')); sleep 0.025 }",os.environ["IMAGO_TEST_RUBY"],str(mail),os.environ["INTACT"],os.environ["CRACKED"]])
'''
class Transport(unittest.IsolatedAsyncioTestCase):
    async def test_native_session_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            real=bool(os.environ.get("IMAGO_REAL_FRONTEND"))
            evidence=Path(os.environ["IMAGO_SESSION_EVIDENCE"]).resolve() if real else None
            if real:
                from probes.projection.build_session_fixture import build
                from probes.projection.run_libretro import capture,wood_bounds,crack_pixels
                evidence.mkdir(mode=0o700)
                (root/"cores").mkdir()
                (root/"cores/mkxp-z_libretro.so").symlink_to(Path(os.environ["IMAGO_REAL_CORE"]).resolve(strict=True))
                fixture_hash=build(root/"Imago-Session-Projection.mkxpz")
            started=asyncio.get_running_loop().time()
            observations=[]
            def record(stage,**fields):
                observations.append({"stage":stage,"elapsed_s":round(asyncio.get_running_loop().time()-started,3),**fields})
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
            proc=None;paused_child=None;result_status="failed"
            launch_log=(evidence/"launcher.log").open("wb") if real else None
            try:
                proc=await asyncio.create_subprocess_exec(str(launcher),env=env,stdout=launch_log,stderr=launch_log)
                await until(lambda:broker.pairing is not None)
                launch=broker.pairing.launch
                mail=next(home.glob(".imago-p1-session/run-*/saves/mkxp-z/Saves/Imago Session Projection-/ImagoSession"))
                child=int((mail/"child.pid").read_text())
                self.assertEqual((await broker.pump())["status"],"offline")
                broker.approve(launch)
                await until(lambda:broker.active is not None)
                result=await broker.pump()
                self.assertEqual(result["status"],"applied",result)
                self.assertEqual(result["frame"]["kind"],"snapshot")
                if real:
                    await until(lambda:(mail/"observation").read_text()=="1 1 intact ok 1\n")
                    def intact_frame():
                        im=capture(evidence/"snapshot-intact.png");bounds=wood_bounds(im)
                        return (im,bounds) if bounds else None
                    before,bounds=await until(intact_frame)
                    record("native_snapshot_intact",bounds=list(bounds),pid=child)
                else:self.assertEqual((mail/"render_count").read_text(),"1")
                g=broker.active.generation
                c=Casting(w,l);p=c.preview("crack door",actor="operator",role="operator");c.cast(p["preview_id"],actor="operator",role="operator")
                if real:
                    os.kill(child,signal.SIGSTOP);paused_child=child
                else:(mail/"pause").touch()
                await asyncio.sleep(.1)
                task=asyncio.create_task(broker.pump())
                await until(lambda:"delta" in (mail/"projection").read_text())
                await broker.active.ws.close()
                self.assertEqual((await task)["status"],"uncertain")
                self.assertEqual(s.frames(launch)[1]["state"],"pending")
                if real:
                    os.kill(child,signal.SIGCONT);paused_child=None
                else:(mail/"pause").unlink()
                await until(lambda:broker.active is not None and s.frames(launch)[1]["state"]=="applied")
                self.assertGreater(broker.active.generation,g)
                if real:
                    await until(lambda:(mail/"observation").read_text()=="2 2 cracked ok 2\n")
                    def crack_frame():
                        im=capture(evidence/"delta-reconnected.png")
                        metric=crack_pixels(before,im,bounds)
                        return (im,metric) if metric else None
                    after,metric=await until(crack_frame)
                    record("native_delta_recovered",**metric,pid=child)
                else:self.assertEqual((mail/"render_count").read_text(),"2")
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
                if real:
                    await until(lambda:(mail/"observation").read_text()=="2 2 cracked ok 2\n")
                    restored=capture(evidence/"broker-restarted.png")
                    self.assertEqual(after.crop(bounds).tobytes(),restored.crop(bounds).tobytes())
                    record("native_broker_restart",pid=child,render_count=2)
                proc.terminate();await asyncio.wait_for(proc.wait(),5)
                await until(lambda:broker.active is None)
                proc=await asyncio.create_subprocess_exec(str(launcher),env=env,stdout=launch_log,stderr=launch_log)
                await until(lambda:broker.pairing is not None)
                fresh=broker.pairing.launch;self.assertNotEqual(fresh,launch)
                broker.approve(fresh,retire=launch)
                await until(lambda:broker.active is not None)
                result=await broker.pump()
                self.assertEqual(result["status"],"applied",result)
                self.assertEqual((result["frame"]["kind"],result["frame"]["sequence"],result["frame"]["condition"]),("snapshot",1,"cracked"))
                self.assertEqual(w.revision,2)
                self.assertEqual((await broker.pump())["status"],"idle")
                if real:
                    fresh_mail=next(m for m in home.glob(".imago-p1-session/run-*/saves/mkxp-z/Saves/Imago Session Projection-/ImagoSession") if m!=mail)
                    await until(lambda:(fresh_mail/"observation").read_text()=="1 2 cracked ok 1\n")
                    def fresh_frame():
                        im=capture(evidence/"fresh-launch.png")
                        metric=crack_pixels(before,im,bounds)
                        return metric
                    metric=await until(fresh_frame)
                    record("native_fresh_snapshot",**metric,pid=int((fresh_mail/"child.pid").read_text()),render_count=1)
                result_status="passed"
            finally:
                if paused_child is not None:
                    try:os.kill(paused_child,signal.SIGCONT)
                    except ProcessLookupError:pass
                if real:
                    # Snapshot bounded guest records before temporary directory removal.
                    for i,mailbox in enumerate(sorted(home.glob(".imago-p1-session/run-*/saves/mkxp-z/Saves/Imago Session Projection-/ImagoSession"))):
                        for name in ("ready","projection","receipt","observation","error"):
                            p=mailbox/name
                            if p.is_file():
                                with p.open("rb") as src:
                                    (evidence/("guest-"+str(i)+"-"+name+".txt")).write_bytes(src.read(1024))
                    (evidence/"receipt.json").write_text(json.dumps({"status":result_status,"fixture_sha256":fixture_hash,"world":s.world_id,"revision":w.revision,"observations":observations},indent=2)+"\n")
                if proc is not None and proc.returncode is None:
                    proc.terminate();await asyncio.wait_for(proc.wait(),5)
                server.close();await server.wait_closed();w.close();l.close()
                if launch_log is not None:launch_log.close()
if __name__=="__main__":unittest.main()
