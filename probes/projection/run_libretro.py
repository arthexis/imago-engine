"""Real native frontend/WASI guest, one process, canonical cast to visible pixels."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from PIL import Image, ImageChops

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from probes.projection.build_fixture import build
from imago_engine.world import World
from imago_engine.library import Library
from imago_engine.representation import seed_door_library,PATTERN
from imago_engine.casting import Casting
from imago_engine.projection import Delivery,atomic_write,bounded_read
from imago_engine.genesis_fixture import create, frame, place
from imago_engine.durable_manifestation import DurableReplica
from probes.projection.replica_evidence import DoorReplicaEvidence

def wait(process,timeout,fn,message):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if process.poll() is not None:
            raise RuntimeError("native frontend exited: "+str(process.returncode))
        try:
            value=fn()
            if value:return value
        except FileNotFoundError:
            pass
        time.sleep(.1)
    raise TimeoutError(message)

def capture(path):
    subprocess.run(["import","-window","root",str(path)],check=True,timeout=8)
    with Image.open(path) as im:return im.convert("RGB")

def wood_bounds(im):
    # Brown interior unique to the fixture. Exclude text and background.
    pix=im.load();w,h=im.size
    points=[(x,y) for y in range(h) for x in range(w)
            if abs(pix[x,y][0]-158)<=13 and abs(pix[x,y][1]-103)<=13 and abs(pix[x,y][2]-59)<=13]
    if len(points)<100:return None
    x0=min(x for x,y in points);x1=max(x for x,y in points)
    y0=min(y for x,y in points);y1=max(y for x,y in points)
    if x1-x0<25 or y1-y0<35:return None
    return (x0,y0,x1+1,y1+1)

def crack_pixels(before,after,bounds):
    if before.size!=after.size:raise AssertionError("screen dimensions changed")
    a=before.crop(bounds);b=after.crop(bounds)
    w,h=a.size
    changed=[];darkened=[]
    for y in range(h):
        for x in range(w):
            p,q=a.getpixel((x,y)),b.getpixel((x,y))
            if max(abs(v-u) for v,u in zip(p,q))>25:
                changed.append((x,y))
                if sum(p)-sum(q)>60:darkened.append((x,y))
    # Crack is confined to the central region of the original 18-pixel wooden
    # interior. Actual screen scaling/filtering need not be exact integer zoom.
    if len(darkened)<20 or len(darkened)<len(changed)*.8:
        return None
    if any(not .25*w<=x<=.8*w for x,y in changed):
        raise AssertionError("unexpected door pixels outside crack region")
    return {"changed_pixels":len(changed),"darkened_pixels":len(darkened),"door_bounds":list(bounds)}

def run(frontend,core,output,timeout):
    frontend,core=Path(frontend).resolve(strict=True),Path(core).resolve(strict=True)
    output=Path(output).resolve();output.mkdir(mode=0o700)
    for name in ("saves","states","system","config","cores","screenshots"):
        (output/name).mkdir()
    fixture=output/"Imago-Semantic-Projection.mkxpz"
    fixture_hash=build(fixture)
    mailbox=output/"saves"/"mkxp-z"/"Saves"/"Imago Semantic Projection".encode("punycode").decode("ascii")/"ImagoProjection"
    mailbox.mkdir(parents=True,mode=0o700)
    runtime=secrets.token_hex(16)
    atomic_write(mailbox/"runtime",(runtime+"\n").encode())
    cfg=output/"retroarch.cfg"
    settings={k:str(output/v) for k,v in {
        "savefile_directory":"saves","savestate_directory":"states","system_directory":"system",
        "rgui_config_directory":"config","libretro_directory":"cores","screenshot_directory":"screenshots"}.items()}
    settings.update({"video_driver":"gl","video_fullscreen":"false","video_vsync":"true",
        "audio_enable":"false","config_save_on_exit":"false","sort_savefiles_enable":"false",
        "sort_savefiles_by_content_enable":"false","savefiles_in_content_dir":"false",
        "savestates_in_content_dir":"false","savestate_auto_load":"false","savestate_auto_save":"false",
        "video_font_enable":"false","video_smooth":"false"})
    if any('"' in v or "\n" in v for v in settings.values()):raise ValueError("unsupported config path")
    cfg.write_text("".join(f'{k} = "{v}"\n' for k,v in settings.items()))
    w=World(output/"world.db");l=Library(output/"library.db")
    result={"status":"failed","fixture_sha256":fixture_hash,"core_sha256":hashlib.sha256(core.read_bytes()).hexdigest(),
            "runtime":runtime,"mailbox":str(mailbox.relative_to(output)),"checks":[]}
    replica=None
    started=time.monotonic()
    def record(name,**fields):
        result["checks"].append({"check":name,"elapsed_s":round(time.monotonic()-started,3),**fields})
    try:
        seed_door_library(l)
        w.commit("seed","operator",0,[l.instantiate(PATTERN,"door.north")],role="operator")
        w.commit("unrelated","operator",1,[create("realm","realm"),create("room","area"),
            frame("room",None,[0,0,0],[4,4,3]),
            place("door.north","room",[1,1,0],[.2,1,2.2],layer="architecture")],role="operator")
        replica=DurableReplica(output/"derived",secrets.token_hex(16))
        bridge=DoorReplicaEvidence(replica)
        baseline,initial_ack,_=bridge.stage(output/"world.db",output/"library.db","intact")
        replica.apply(initial_ack["envelope_digest"])
        casting=Casting(w,l);delivery=Delivery(w,mailbox)
        with (output/"runtime.log").open("wb") as log:
            process=subprocess.Popen([str(frontend),"--verbose","--config",str(cfg),"-L",str(core),str(fixture)],
                                     cwd=output,stdout=log,stderr=subprocess.STDOUT)
            result["frontend_pid"]=process.pid
            def observation(expected):
                return wait(process,timeout,lambda:bounded_read(mailbox/"observation",128)==expected,
                            "missing guest observation "+repr(expected))
            try:
                wait(process,timeout,lambda:bounded_read(mailbox/"ready",128)==f"IMAGOP1 READY {runtime} door.north 0\n".encode(),"guest did not bind")
                delivery.bind(runtime,"door.north")
                observation(b"0 0 intact waiting 0\n")
                def initial():
                    im=capture(output/"intact.png")
                    bounds=wood_bounds(im)
                    return (im,bounds) if bounds else None
                before,bounds=wait(process,timeout,initial,"intact door not visible")
                record("intact_frame",door_bounds=list(bounds))
                preview=casting.preview("crack door",actor="operator",role="operator")
                committed=casting.cast(preview["preview_id"],actor="operator",role="operator")
                assert committed["revision"]==3 and committed["manifestation"]=="pending_projection"
                d=delivery.next()
                assert (d["sequence"],d["revision"])==(1,3)
                target,delta_ack,ref=bridge.stage(output/"world.db",output/"library.db","cracked",base=baseline)
                checksum=bridge.bind(delta_ack,d,ref,3)
                assert bridge.reconcile(checksum)["status"]=="unknown"
                # Stage wrong bytes first, then command. Guest must not acknowledge
                # or draw a different image until exact bytes arrive.
                atomic_write(mailbox/"sprite.png",b"corrupt")
                command="IMAGOP1 CAST {runtime} {sequence} {revision} {entity} {asset_hash}\n".format(**d).encode()
                atomic_write(mailbox/"projection",command)
                observation(b"0 0 intact asset_mismatch 0\n")
                assert not (mailbox/"receipt").exists()
                bad=capture(output/"rejected.png")
                assert ImageChops.difference(before.crop(bounds),bad.crop(bounds)).getbbox() is None
                record("invalid_asset_rejected")
                assert delivery.publish()==d
                observation(b"1 3 cracked ok 1\n")
                receipt=delivery.reconcile()
                assert receipt["state"]=="applied" and not receipt["duplicate"]
                def manifested():
                    after=capture(output/"cracked.png")
                    metric=crack_pixels(before,after,bounds)
                    return (after,metric) if metric else None
                after,metric=wait(process,timeout,manifested,"crack not visible in native frame")
                record("native_sprite_changed",**metric,receipt=receipt)
                observed=bridge.observe(checksum,receipt,observation=bounded_read(mailbox/"observation",128),
                                        frame_sha256=hashlib.sha256((output/"cracked.png").read_bytes()).hexdigest())
                # Recover pending replica intent and independently persisted native
                # observation after reopening; no semantic/native redispatch.
                stream=replica.stream
                replica.close()
                replica=DurableReplica.reopen(output/"derived",stream)
                bridge=DoorReplicaEvidence(replica)
                assert replica.pending()["envelope_digest"]==checksum
                assert bridge.reconcile(checksum)==observed
                applied=replica.apply(checksum)
                assert applied["durable"] and not applied["native_applied"]
                assert replica.state()["state"]==target
                record("durable_replica_and_native_sprite",derived=applied,native=observed)
                
                (mailbox/"receipt").unlink()
                wait(process,timeout,lambda:(mailbox/"receipt").is_file() and bounded_read(mailbox/"receipt",320).endswith(b"\n"),"lost receipt not restored")
                observation(b"1 3 cracked ok 1\n")
                assert delivery.reconcile()["duplicate"]
                recovered=capture(output/"recovered.png")
                assert ImageChops.difference(after.crop(bounds),recovered.crop(bounds)).getbbox() is None
                assert process.poll() is None and delivery.publish() is None and w.revision==3
                record("same_process_receipt_recovery",render_count=1,frontend_pid=process.pid)
                result["status"]="passed"
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:process.wait(timeout=5)
                    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
                result["exit_code"]=process.returncode
    except Exception as exc:
        result["error"]=repr(exc)
        raise
    finally:
        if replica is not None:replica.close()
        w.close();l.close()
        (output/"receipt.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--frontend",required=True);p.add_argument("--core",required=True)
    p.add_argument("--output",required=True);p.add_argument("--timeout",type=float,default=30)
    a=p.parse_args()
    if not 0<a.timeout<=60:p.error("timeout must be in (0,60]")
    run(a.frontend,a.core,a.output,a.timeout)
