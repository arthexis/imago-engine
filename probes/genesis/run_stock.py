"""Run stock VX Ace maps/windows in the pinned real RGSS/WASI guest.

Licensed donor stays in its original private checkout. Upload only screenshots
and bounded receipts/logs, never the generated package or donor source.
"""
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
from probes.genesis.build_stock import build
from probes.genesis.context_bridge import Bridge, REQUEST
from probes.genesis.native_trace import NativeTrace, FIELDS, assert_same_fixture_trace
from probes.genesis.bridge_evidence import BridgeEvidence
from probes.projection.run_libretro import capture,wait
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.gameplay import Gameplay
from imago_engine.projection import atomic_write,bounded_read

def run(project,frontend,core,output,reference_trace=None,*,period=False):
    frontend,core=Path(frontend).resolve(strict=True),Path(core).resolve(strict=True)
    output=Path(output).resolve();output.mkdir(mode=0o700)
    for name in ("saves","states","system","config","cores","screenshots"):(output/name).mkdir()
    receipt={"status":"failed","core_sha256":hashlib.sha256(core.read_bytes()).hexdigest(),"checks":[]}
    fixture=output/"Imago-Apartment.mkxpz"
    started=time.monotonic();last=None;w=None;trace=NativeTrace("stock-map13-v1" if period else "stock-apartment-v1")
    try:
        receipt["build"]=build(Path(project),fixture,acceptance=not period,period_acceptance=period)
        mailbox=output/"saves"/"mkxp-z"/"Saves"/"Imago Apartment".encode("punycode").decode("ascii")/"ImagoContext"
        mailbox.mkdir(parents=True,mode=0o700)
        cfg=output/"retroarch.cfg"
        settings={k:str(output/v) for k,v in {"savefile_directory":"saves","savestate_directory":"states","system_directory":"system",
            "rgui_config_directory":"config","libretro_directory":"cores","screenshot_directory":"screenshots"}.items()}
        settings.update({"video_driver":"gl","video_fullscreen":"false","audio_enable":"false","config_save_on_exit":"false",
            "sort_savefiles_enable":"false","sort_savefiles_by_content_enable":"false","savefiles_in_content_dir":"false",
            "savestates_in_content_dir":"false","savestate_auto_load":"false","savestate_auto_save":"false","video_smooth":"false"})
        cfg.write_text("".join(f'{k} = "{v}"\n' for k,v in settings.items()))
        w=World(output/"world.db")
        w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
        actor="sleeper.actor";ctx={"controller":"sleeper.npc","principal":None,"generation":1}
        game=Gameplay(w);bridge=Bridge(w,mailbox,actor,ctx,native_map=True,clock=(lambda: 0.0) if period else time.monotonic)
        evidence=BridgeEvidence(bridge)
        gate={"hold":False,"release_input":None,"request":None}
        receipt["bridge_requests"]=evidence.records
        with (output/"runtime.log").open("wb") as log:
            process=subprocess.Popen([str(frontend),"--verbose","--config",str(cfg),"-L",str(core),str(fixture)],cwd=output,stdout=log,stderr=subprocess.STDOUT)
            receipt["pid"]=process.pid
            def read_observation():
                raw=bounded_read(mailbox/"observation",512).decode()
                parts=raw.split()
                if len(parts)!=len(FIELDS):return None
                return {k: v if k in ("scene","state","commands") else int(v)
                        for k,v in zip(FIELDS,parts)}
            def observe(**expected):
                nonlocal last
                def check():
                    nonlocal last
                    if gate["hold"]:
                        try: raw=bounded_read(mailbox/"request",320)
                        except FileNotFoundError:raw=b""
                        m=REQUEST.fullmatch(raw)
                        if m and m[1].decode()==bridge.runtime and int(m[2])==bridge.sequence+1:
                            if m.group(4,5)==(b"move",b"right"):
                                gate["request"]=raw
                            elif gate["request"] is not None:
                                raise AssertionError("held portal request changed")
                            else:evidence.poll()
                    else:evidence.poll()
                    last=read_observation()
                    if last is None:return None
                    if gate["hold"] and gate["release_input"]==last["input"]:
                        if gate["request"] is None or bounded_read(mailbox/"request",320)!=gate["request"]:
                            raise AssertionError("missing exact held portal request")
                        gate.update(hold=False,release_input=None,request=None)
                        evidence.poll()
                    if last["blocked"] or last["state"]=="uncertain":raise AssertionError("stock adapter blocked: "+str(last))
                    evidence.observe_guest(last)
                    return last if all(last[k]==v for k,v in expected.items()) else None
                try:return wait(process,25,check,"missing stock state "+str(expected))
                except TimeoutError as exc:raise TimeoutError(str(exc)+"; last="+str(last)) from exc
            def snap(name,obs):
                time.sleep(.15)
                pre=read_observation()
                im=capture(output/(name+".png"))
                post=read_observation()
                fields=("scene","map","x","y","stance","revision")
                stable=bool(pre and post and all(pre[k]==obs[k]==post[k] for k in fields))
                if not stable:raise AssertionError("visual checkpoint changed during capture")
                receipt["checks"].append({"name":name,"observation":obs,"revision":w.revision,
                    "sha256":hashlib.sha256((output/(name+".png")).read_bytes()).hexdigest(),
                    "bridge_sequence":obs["sequence"],"capture_before":pre,"capture_after":post,
                    "semantic_checkpoint_stable":stable,"elapsed_s":round(time.monotonic()-started,3)})
                return im
            def step(key,name=None,*,hold=False,release=False,**expected):
                n=trace.start(key,w.revision)
                if hold:
                    if not period or gate["hold"]:raise AssertionError("invalid fixture gate")
                    gate["hold"]=True
                    expected["released_input"]=n
                if release:
                    if not period or not gate["hold"]:raise AssertionError("invalid fixture release")
                    gate["release_input"]=n
                atomic_write(mailbox/"fixture-input",f"{n} {key}\n".encode())
                obs=observe(input=n,**expected)
                trace.observe(n,obs,w.revision)
                if name:return snap(name,obs)
                return obs
            def mapstate(x,y,rev,mid=1):
                return dict(scene="Scene_Map",state="idle",map=mid,x=x,y=y,revision=rev,moving=0)
            def menu(rev,commands):
                return dict(scene="Scene_ImagoContext",state="menu",revision=rev,commands=commands)
            def message(rev):
                return dict(scene="Scene_ImagoContext",state="message",revision=rev)
            try:
                if period:
                    from probes.genesis.period_acceptance import run_scenario
                    run_scenario(w,game,observe,step,snap)
                    if reference_trace is not None:
                        assert_same_fixture_trace(reference_trace,trace.document())
                    receipt["status"]="passed"
                    return
                initial=snap("initial",observe(**mapstate(6,5,1)))
                # Physical Cup opens internal menu; Thread enters its Posture
                # branch without executing a posture; Dagger exits the branch.
                step("confirm","inner-menu",**menu(1,"posture,inventory"))
                step("interact","inner-posture",**menu(1,"crouch"))
                step("cancel","inner-exit",**mapstate(6,5,1))
                # Native initial direction is down. Right input turns and advances
                # to the book tile, so use the blocked left edge or move back to
                # face the book from its west neighbor. First approach the door.
                step("right","walk-one",**mapstate(7,5,2))
                step("right","walk-two",**mapstate(8,5,3))
                # Right is now blocked by the native wall/door tile.
                before=w.revision;seq=last["sequence"]
                step("right","native-wall",sequence=seq,**mapstate(8,5,3))
                assert w.revision==before
                look=step("look","look",scene="Scene_ImagoContext",state="look",revision=3)
                assert w.revision==3
                step("cancel",**mapstate(8,5,3))
                closed=step("interact","closed-menu",**menu(3,"open"))
                assert w.revision==3 and ImageChops.difference(look,closed).getbbox()
                step("interact","door-decision",preview=1,**menu(3,"open"))
                assert w.revision==3
                step("cancel","door-decision-cancel",**mapstate(8,5,3))
                assert w.revision==3
                step("interact",preview=0,**menu(3,"open"))
                step("interact",preview=1,**menu(3,"open"))
                step("confirm","opened",**message(4))
                assert w.entity("door.bedroom")["aspects"]["space"]["properties"]["traversable"]["value"] is True
                step("cancel",**mapstate(8,5,4))
                opened=step("interact","open-menu",**menu(4,"close,traverse"))
                assert ImageChops.difference(closed,opened).getbbox()
                step("down",index=1,**menu(4,"close,traverse"))
                step("confirm","enter",**message(5))
                step("cancel","living",**mapstate(5,5,5,2))
                assert game.g.placement("sleeper.body")["frame"]=="living"
                # Face reverse-side door from landing tile; left native tile blocked.
                step("left",direction=4,**mapstate(5,5,5,2))
                step("interact",**menu(5,"close,traverse"))
                step("down",index=1,**menu(5,"close,traverse"))
                step("confirm",**message(6))
                step("cancel","bedroom-return",**mapstate(8,5,6))
                # At x=8 the book is just beyond metric reach; move onto its
                # non-solid tile, then use the same-tile through-event fallback.
                step("left","approach-book",**mapstate(7,5,7))
                step("interact","book-menu",**menu(7,"read,take"))
                step("down",index=1,**menu(7,"read,take"))
                step("confirm","taken",**message(8))
                assert game.inventory(actor)==[{"id":"book","label":"Book"}]
                assert game.g.placement("book") is None
                step("cancel","book-hidden",book=1,**mapstate(7,5,8))
                assert w.revision==8 and process.poll() is None
                if reference_trace is not None:
                    assert_same_fixture_trace(reference_trace,trace.document())
                receipt["status"]="passed"
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:process.wait(timeout=5)
                    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
                receipt["exit_code"]=process.returncode
                if last is not None:receipt["last_observation"]=last
                if (mailbox/"observation").exists():
                    (output/"guest-observation.txt").write_bytes(bounded_read(mailbox/"observation",512))
    except Exception as e:
        receipt["error"]=repr(e);raise
    finally:
        if w is not None:w.close()
        receipt["native_trace"]=trace.document()
        (output/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
        fixture.unlink(missing_ok=True)
    print(json.dumps(receipt,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--project",required=True);p.add_argument("--frontend",required=True);p.add_argument("--core",required=True);p.add_argument("--output",required=True)
    p.add_argument("--reference-receipt",type=Path,help="Compare a previous successful disposable fixture run; never source input from it")
    p.add_argument("--period",action="store_true",help="Run isolated map13 scenario with fixed host clock")
    a=p.parse_args();reference=None
    if a.reference_receipt is not None:
        prior=json.loads(bounded_read(a.reference_receipt,262144))
        if prior["status"]!="passed":p.error("reference fixture must have passed")
        reference=prior["native_trace"]
    run(a.project,a.frontend,a.core,a.output,reference,period=a.period)
