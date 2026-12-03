"""Private, single-session RGSS contextual bridge; no network or guest authority."""
import os
import re
import secrets
from pathlib import Path
from imago_engine.gameplay import Gameplay
from imago_engine.interactions import Interactions
from imago_engine.ontology import Invalid
from imago_engine.projection import atomic_write,bounded_read

REQUEST=re.compile(rb"IMAGOC1 ([0-9a-f]{32}) ([1-9][0-9]{0,5}) ([0-9]{1,9}) (look|menu|open|close|traverse|take|read|talk|operate|sync|move|survey|tilemenu|groundlook|groundmenu|groundtouch|standing|crouching|sitting|lying) ([A-Za-z0-9][A-Za-z0-9_.:-]{0,127})\n")
MAX_RESPONSE=8192
def hx(s):return s.encode("utf-8").hex()

class Bridge:
    def __init__(self,world,root,actor,context,*,native_map=False):
        self.w=world;self.game=Gameplay(world);self.interactions=Interactions(self.game)
        self.root=Path(root).resolve(strict=True)
        if not self.root.is_dir() or self.root.stat().st_uid!=os.getuid() or self.root.stat().st_mode&0o077:raise Invalid("private mailbox required")
        self.actor=actor;self.context=dict(context);self.runtime=secrets.token_hex(16);self.native_map=native_map
        self.sequence=0;self.last=None;self.response=None
        atomic_write(self.root/"runtime",(self.runtime+"\n").encode())
    def process(self,data):
        if not isinstance(data,bytes) or len(data)>320:return None
        m=REQUEST.fullmatch(data)
        if not m or m[1].decode()!=self.runtime:return None
        seq,base=int(m[2]),int(m[3]);verb,target=m[4].decode(),m[5].decode()
        if seq==self.sequence:return self.response if data==self.last else None
        if seq!=self.sequence+1:return None
        if verb in ("sync","move","survey","tilemenu","groundlook","groundmenu","groundtouch","standing","crouching","sitting","lying") and not self.native_map:return None
        kind="message";lines=[]
        try:
            if verb in ("sync","move"):
                from probes.genesis.map_contract import snapshot,move_intent,wire
                if verb=="sync":
                    if target!="map":raise Invalid("invalid sync target")
                else:
                    intent=move_intent(self.game,self.actor,self.context,target)
                    self.game.execute(self.runtime+"."+str(seq),self.actor,base,intent,context=self.context,role="adapter")
                s=snapshot(self.game,self.actor,self.context);revision=s["revision"];kind="map";lines=[wire(s)]
            elif verb in ("standing","crouching","sitting","lying"):
                from probes.genesis.ground import resolve
                from probes.genesis.map_contract import snapshot,wire
                g=resolve(self.game,self.actor,self.context,target,touch=True)
                if not g["standing"] or g["revision"]!=base:raise Invalid("posture requires current floor patch")
                result=self.game.execute(self.runtime+"."+str(seq),self.actor,base,{"action":"posture","pose":verb},context=self.context,role="adapter")
                revision=result["revision"];s=snapshot(self.game,self.actor,self.context)
                if s["revision"]!=revision:raise Invalid("native projection changed")
                lines=[hx({"standing":"You stand up.","crouching":"You crouch.","sitting":"You sit down.","lying":"You lie down."}[verb]),wire(s)]
            elif verb in ("groundlook","groundmenu","groundtouch"):
                from probes.genesis.ground import resolve
                g=resolve(self.game,self.actor,self.context,target,touch=verb=="groundtouch")
                revision=g["revision"]
                if self.w.revision!=revision:raise Invalid("selection changed")
                if verb=="groundtouch":
                    if base!=revision or not g["reachable"]:raise Invalid("ground out of reach or stale")
                    kind="look";lines=[hx(g["title"]),hx(g["feel"])]
                elif verb=="groundlook":
                    kind="look";lines=[hx(g["title"]),hx(g["description"]),
                        "GROUND %s %d %d"%(g["id"],*g["cell"])]
                else:
                    kind="menu";lines=[hx(g["title"])]
                    if g["reachable"]:lines.append("groundtouch "+hx("Touch"))
                    from imago_engine.posture import LABELS
                    for pose in g["poses"]:lines.append(pose+" "+hx(LABELS[pose]))
                    lines.append("TARGET "+g["patch"])
            elif verb in ("survey","tilemenu"):
                from probes.genesis.map_contract import select_tile
                revision,obj,distance,reason=select_tile(self.game,self.actor,self.context,target,survey=verb=="survey")
                if self.w.revision!=revision:raise Invalid("selection changed")
                if verb=="survey":
                    kind="look"
                    if obj:
                        title=obj["label"];text=obj["description"]
                        if "door_state" in obj:text+="\nIt is "+obj["door_state"]+"."
                        if "condition" in obj:text+="\nIt looks "+obj["condition"]+"."
                    else:title="Look";text=reason
                    if distance is not None:
                        if distance==0:text+="\nRight here."
                        else:
                            # Approximate natural-language metric distance.
                            n=max(0.1,round(distance,1)) if distance<1 else int(distance+0.5)
                            text+="\nAbout %s meter%s away."%(n,"" if n==1 else "s")
                    lines=[hx(title),hx(text)]
                    if obj:
                        if target.startswith("ray"):lines.append("SEENM %s %d"%(obj["id"],round(distance*1000)))
                        else:lines.append("SEEN %s %d"%(obj["id"],distance))
                else:
                    kind="menu"
                    if obj:
                        result=self.interactions.menu(self.actor,obj["id"],context=self.context,role="adapter")
                        if result["revision"]!=revision:raise Invalid("selection changed")
                        lines=[hx(obj["label"])]
                        for cmd in result["commands"]:
                            if not cmd["parameters"]:lines.append(cmd["intent"]["action"]+" "+hx(cmd["label"]))
                        lines.append("TARGET "+obj["id"])
                    else:lines=[hx(reason)]
            elif verb=="look":
                result=self.interactions.look(self.actor,target,context=self.context,role="adapter")
                obj=result["object"];text=obj["description"]
                if "door_state" in obj:text+="\nIt is "+obj["door_state"]+"."
                if "condition" in obj:text+="\nIt looks "+obj["condition"]+"."
                kind="look";revision=result["revision"];lines=[hx(obj["label"]),hx(text)]
            elif verb=="menu":
                result=self.interactions.menu(self.actor,target,context=self.context,role="adapter")
                kind="menu";revision=result["revision"];lines=[hx(result["target"]["label"])]
                # Parameterized inventory Drop is intentionally outside this
                # map-event bridge; never invent a drop coordinate.
                for cmd in result["commands"]:
                    if not cmd["parameters"]:
                        lines.append(cmd["intent"]["action"]+" "+hx(cmd["label"]))
            else:
                result=self.game.execute(self.runtime+"."+str(seq),self.actor,base,
                    {"action":verb,"target":target},context=self.context,role="adapter")
                revision=result["revision"];out=result["outcome"]
                text=out.get("message") or {"open":"Opened.","close":"Closed.","traverse":"Entered.",
                    "take":"Taken."}.get(verb,"Done.")
                lines=[hx(text)]
                if self.native_map:
                    from probes.genesis.map_contract import snapshot,wire
                    s=snapshot(self.game,self.actor,self.context)
                    if s["revision"]!=revision:raise Invalid("native projection changed")
                    lines.append(wire(s))
        except Invalid:
            revision=self.w.revision;kind="error";lines=[hx("That action is unavailable. Try again.")]
            if self.native_map:
                from probes.genesis.map_contract import snapshot,wire
                try:
                    s=snapshot(self.game,self.actor,self.context)
                    revision=s["revision"];lines.append(wire(s))
                except Invalid:pass
        if not 0<=revision<=999999999:raise Invalid("context revision exhausted")
        response=("IMAGOC1 %s %d %d %s\n"%(self.runtime,seq,revision,kind)+"\n".join(lines)+"\n").encode("ascii")
        if len(response)>MAX_RESPONSE:raise Invalid("context response too large")
        self.sequence,self.last,self.response=seq,data,response
        return response
    def poll(self):
        try:data=bounded_read(self.root/"request",320)
        except (FileNotFoundError,Invalid):return
        response=self.process(data)
        if response is not None:
            path=self.root/"response"
            try:old=bounded_read(path,MAX_RESPONSE)
            except (FileNotFoundError,Invalid):old=None
            if old!=response:atomic_write(path,response)
