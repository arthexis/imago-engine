"""Actual RGSS/WASI window and private bridge acceptance (fixture input only)."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from PIL import ImageChops
from probes.genesis.build_fixture import build
from probes.genesis.context_bridge import Bridge
from probes.projection.run_libretro import capture,wait
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.gameplay import Gameplay
from imago_engine.projection import atomic_write,bounded_read

def run(frontend,core,output):
    frontend,core=Path(frontend).resolve(strict=True),Path(core).resolve(strict=True)
    output=Path(output).resolve();output.mkdir(mode=0o700)
    for name in ("saves","states","system","config","cores","screenshots"):(output/name).mkdir()
    fixture=output/"Imago-Context.mkxpz";fixture_hash=build(fixture)
    mailbox=output/"saves"/"mkxp-z"/"Saves"/"Imago Context".encode("punycode").decode("ascii")/"ImagoContext"
    mailbox.mkdir(parents=True,mode=0o700)
    cfg=output/"retroarch.cfg"
    settings={k:str(output/v) for k,v in {"savefile_directory":"saves","savestate_directory":"states","system_directory":"system",
        "rgui_config_directory":"config","libretro_directory":"cores","screenshot_directory":"screenshots"}.items()}
    settings.update({"video_driver":"gl","video_fullscreen":"false","audio_enable":"false","config_save_on_exit":"false",
        "sort_savefiles_enable":"false","sort_savefiles_by_content_enable":"false","savefiles_in_content_dir":"false",
        "savestates_in_content_dir":"false","savestate_auto_load":"false","savestate_auto_save":"false","video_smooth":"false"})
    cfg.write_text("".join(f'{k} = "{v}"\n' for k,v in settings.items()))
    w=World(output/"world.db")
    receipt={"status":"failed","fixture_sha256":fixture_hash,"core_sha256":hashlib.sha256(core.read_bytes()).hexdigest(),"checks":[]}
    started=time.monotonic();n=0
    try:
        w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
        actor="sleeper.actor";ctx={"controller":"sleeper.npc","principal":None,"generation":1}
        game=Gameplay(w);game.execute("approach",actor,1,{"action":"move","position":[3,2,0]},context=ctx,role="adapter")
        bridge=Bridge(w,mailbox,actor,ctx)
        with (output/"runtime.log").open("wb") as log:
            process=subprocess.Popen([str(frontend),"--verbose","--config",str(cfg),"-L",str(core),str(fixture)],cwd=output,stdout=log,stderr=subprocess.STDOUT)
            receipt["pid"]=process.pid
            def observe(prefix):
                def check():
                    bridge.poll()
                    data=bounded_read(mailbox/"observation",512).decode()
                    return data if data.startswith(prefix) else None
                return wait(process,30,check,"missing context state "+prefix)
            def step(key,prefix,name):
                nonlocal n
                n+=1;atomic_write(mailbox/"fixture-input",f"{n} {key}\n".encode())
                obs=observe(prefix)
                # Observation follows Graphics.update; capture real window.
                im=capture(output/(name+".png"))
                receipt["checks"].append({"name":name,"observation":obs.strip(),"revision":w.revision,"elapsed_s":round(time.monotonic()-started,3)})
                return im
            try:
                observe("0 0 idle door.bedroom")
                before=w.revision
                look=step("look","1 2 look door.bedroom","look")
                assert w.revision==before
                step("cancel","1 2 idle door.bedroom","cancel")
                menu=step("interact","2 2 menu door.bedroom open","closed-menu")
                assert w.revision==before and ImageChops.difference(look,menu).getbbox()
                opened=step("confirm","3 3 message door.bedroom","opened")
                assert w.revision==before+1 and w.entity("door.bedroom")["aspects"]["space"]["properties"]["traversable"]["value"] is True
                # Repeated request must not mutate the world twice.
                bridge.poll();assert w.revision==before+1
                step("cancel","3 3 idle door.bedroom","return")
                menu2=step("interact","4 3 menu door.bedroom close,traverse","open-menu")
                assert ImageChops.difference(menu,menu2).getbbox()
                step("down","4 3 menu door.bedroom close,traverse 1","selected-enter")
                step("confirm","5 4 message door.bedroom","entered")
                assert game.g.placement("sleeper.body")["frame"]=="living"
                assert w.revision==4 and process.poll() is None
                receipt["status"]="passed"
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:process.wait(timeout=5)
                    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
                receipt["exit_code"]=process.returncode
    except Exception as e:
        receipt["error"]=repr(e);raise
    finally:
        w.close();(output/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps(receipt,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--frontend",required=True);p.add_argument("--core",required=True);p.add_argument("--output",required=True)
    a=p.parse_args();run(a.frontend,a.core,a.output)
