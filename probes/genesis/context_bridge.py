"""Private, single-session RGSS contextual bridge; no network or guest authority."""
import os
import re
import secrets
import time
from pathlib import Path
from imago_engine.gameplay import Gameplay
from imago_engine.interactions import Interactions
from imago_engine.ontology import Invalid
from imago_engine.projection import atomic_write,bounded_read

REQUEST=re.compile(rb"IMAGOC1 ([0-9a-f]{32}) ([1-9][0-9]{0,5}) ([0-9]{1,9}) (look|menu|open|close|traverse|take|read|eat|drink|refill|talk|operate|sync|pulse|move|slide|sit|lie|stand|crouch|under|place_book|drop_auto|drop_held|pour_glass|visit_request|visit_invite|visit_fetch|visit_refuse|visit_return|visit_dismiss|memory_peek|memory_recall|dialogue_next|dialogue_observe|dialogue_thread|dialogue_interrupt) ([A-Za-z0-9][A-Za-z0-9_.:-]{0,127})\n")
MAX_RESPONSE=8192
PERIOD_MINUTE_SECONDS=60.0
PERIOD_STRIDE_SECONDS=.75
PERIOD_ARRIVAL_DELAY=12.0
ACTIVE_MAP_GAP=3.0
def hx(s):return s.encode("utf-8").hex()

class Bridge:
    def __init__(self,world,root,actor,context,*,native_map=False,clock=time.monotonic,minute_seconds=2.0,period_realtime=False):
        self.w=world;self.game=Gameplay(world);self.interactions=Interactions(self.game)
        self.root=Path(root).resolve(strict=True)
        if not self.root.is_dir() or self.root.stat().st_uid!=os.getuid() or self.root.stat().st_mode&0o077:raise Invalid("private mailbox required")
        self.actor=actor;self.context=dict(context);self.runtime=secrets.token_hex(16);self.native_map=native_map
        self.sequence=0;self.last=None;self.response=None;self.extended=False;self.audio=False;self.dialogues=False;self.multiple=False;self.overlay=False;self.carrying=False;self.manipulation=False;self.live=False;self.supplies=False;self.refills=False;self.memories=False;self.period=False;self.memory_page=None;self.conversation=None
        self.clock=clock;self.minute_seconds=minute_seconds;self.last_tick=None
        self.period_realtime=period_realtime
        self.period_active=0.0;self.period_last_active=None
        self.period_minute_at=PERIOD_MINUTE_SECONDS;self.period_stride_at=PERIOD_ARRIVAL_DELAY
        atomic_write(self.root/"runtime",(self.runtime+"\n").encode())
    def _observe_period_play(self,verb):
        # Excess gaps mean no live observations (pause/disconnect), not catch-up.
        if verb not in ("pulse","move","slide","drop_held"):
            self.period_last_active=None
            return
        now=self.clock();last=self.period_last_active
        if last is not None and 0<=now-last<=ACTIVE_MAP_GAP:
            self.period_active+=now-last
        self.period_last_active=now
    def _period_pulse(self,seq):
        from imago_engine.period1967 import MOTION_PHASES,state
        prior=state(self.w.db)
        elapsed=self.period_active
        minute_due=elapsed>=self.period_minute_at
        stride_due=prior["phase"] in MOTION_PHASES and elapsed>=self.period_stride_at
        ops=[]
        if minute_due:ops.append({"op":"period.minute"})
        if stride_due:ops.append({"op":"period.walk"})
        if ops:
            self.w.commit("cadence."+self.runtime+"."+str(seq),"operator",self.w.revision,ops,role="operator")
        if minute_due:self.period_minute_at+=PERIOD_MINUTE_SECONDS
        if stride_due:
            next_due=self.period_stride_at+PERIOD_STRIDE_SECONDS
            self.period_stride_at=next_due if next_due>elapsed else elapsed+PERIOD_STRIDE_SECONDS
        if prior["phase"]!="knocking" and state(self.w.db)["phase"]=="knocking":
            with self.w.tx():
                return self.game._body(self.actor,self.context)["frame"] in ("living","bedroom")
        return False
    def authorize_request(self,verb,target):
        """Optional stricter policy for shared, single-writer sessions."""
        pass
    def look_note(self,target):
        return ""
    def process(self,data):
        if not isinstance(data,bytes) or len(data)>320:return None
        m=REQUEST.fullmatch(data)
        if not m or m[1].decode()!=self.runtime:return None
        seq,base=int(m[2]),int(m[3]);verb,target=m[4].decode(),m[5].decode()
        if seq==self.sequence:return self.response if data==self.last else None
        if seq!=self.sequence+1:return None
        if verb in ("sync","move") and not self.native_map:return None
        if verb in ("sit","lie","stand","crouch","under","place_book") and not self.extended:return None
        if verb in ("drop_auto","drop_held") and not self.carrying:return None
        if verb=="slide" and not self.manipulation:return None
        if verb=="pulse" and not self.live:return None
        if verb in ("eat","drink") and not self.supplies:return None
        if verb=="refill" and not self.refills:return None
        if verb in ("memory_peek","memory_recall") and not self.memories:return None
        if (verb.startswith("visit_") or verb=="pour_glass") and not self.period:return None
        dialogue_request=verb.startswith("dialogue_")
        if dialogue_request and not self.dialogues:return None
        if not dialogue_request:self.conversation=None
        realtime=self.period and self.period_realtime
        if realtime:self._observe_period_play(verb)
        kind="message";lines=[];failed=False;knock=False
        try:
            self.authorize_request(verb,target)
            if dialogue_request:
                focus=None
                if self.multiple and verb=="dialogue_thread" and re.fullmatch(r"active\.[0-3]",target):
                    focus=int(target[-1])
                elif target!="active":raise Invalid("invalid dialogue target")
                if self.conversation is None:raise Invalid("no active dialogue")
                response=self.conversation.step(verb,base,focus,request=self.runtime+"."+str(seq))
                revision=self.conversation.revision;kind=response["kind"]
                lines=self._dialogue_lines(response)
                if kind=="ended":self.conversation=None
            elif verb in ("sync","pulse","move","drop_held","slide"):
                from probes.genesis.map_contract import snapshot,move_intent,wire
                if verb=="sync":
                    if target not in ("map","map2","map3","map4","map5","map6","map7","map8","map9","map10","map11","map12","map13"):raise Invalid("invalid sync target")
                    if self.period and target!="map13":raise Invalid("cannot downgrade period session")
                    if self.memories and target not in ("map12","map13"):raise Invalid("cannot downgrade memories session")
                    if self.refills and target not in ("map11","map12","map13"):raise Invalid("cannot downgrade refill session")
                    if self.supplies and target not in ("map10","map11","map12","map13"):raise Invalid("cannot downgrade supplies session")
                    if self.live and target not in ("map9","map10","map11","map12","map13"):raise Invalid("cannot downgrade live session")
                    if self.manipulation and target not in ("map8","map9","map10","map11","map12","map13"):raise Invalid("cannot downgrade manipulation session")
                    if self.carrying and target not in ("map7","map8","map9","map10","map11","map12","map13"):raise Invalid("cannot downgrade carrying session")
                    if self.overlay and target not in ("map6","map7","map8","map9","map10","map11","map12","map13"):raise Invalid("cannot downgrade overlay dialogue session")
                    if self.multiple and target not in ("map5","map6","map7","map8","map9","map10","map11","map12","map13"):raise Invalid("cannot downgrade nested dialogue session")
                    if self.dialogues and target not in ("map4","map5","map6","map7","map8","map9","map10","map11","map12","map13"):raise Invalid("cannot downgrade dialogue session")
                    if self.audio and target not in ("map3","map4","map5","map6","map7","map8","map9","map10","map11","map12","map13"):raise Invalid("cannot downgrade audio session")
                    if target in ("map2","map3","map4","map5","map6","map7","map8","map9","map10","map11","map12","map13"):self.extended=True
                    elif self.extended:raise Invalid("cannot downgrade native session")
                    if target in ("map3","map4","map5","map6","map7","map8","map9","map10","map11","map12","map13"):self.audio=True
                    if target in ("map4","map5","map6","map7","map8","map9","map10","map11","map12","map13"):self.dialogues=True
                    if target in ("map5","map6","map7","map8","map9","map10","map11","map12","map13"):self.multiple=True
                    if target in ("map6","map7","map8","map9","map10","map11","map12","map13"):self.overlay=True
                    if target in ("map7","map8","map9","map10","map11","map12","map13"):self.carrying=True
                    if target in ("map8","map9","map10","map11","map12","map13"):self.manipulation=True
                    if target=="map13":
                        from imago_engine.period1967 import state
                        if not state(self.w.db):
                            self.w.commit("period."+self.runtime,"operator",self.w.revision,[{"op":"period.setup","actor":self.actor,"context":self.context}],role="operator")
                        self.period=True
                    if target in ("map10","map11","map12","map13"):
                        from imago_engine.consumption import live_items
                        if not self.supplies and not self.w.db.execute("SELECT 1 FROM entities WHERE id='wristwatch'").fetchone():
                            if self.actor!="sleeper.actor":raise Invalid("unsupported demo inventory")
                            self.w.commit("supplies."+self.runtime,"operator",self.w.revision,live_items(self.game,self.actor,self.context),role="operator")
                        self.supplies=True
                    if target in ("map11","map12","map13"):
                        from imago_engine.consumption import live_refills
                        if not self.refills and not self.w.db.execute("SELECT 1 FROM entities WHERE id='water.dispenser'").fetchone():
                            self.w.commit("refills."+self.runtime,"operator",self.w.revision,live_refills(self.game),role="operator")
                        self.refills=True
                    if target in ("map12","map13"):self.memories=True
                    if target in ("map9","map10","map11","map12","map13"):
                        from imago_engine.simulation import Simulation
                        if not self.live:
                            if not Simulation(self.w).enabled():
                                self.w.commit("live."+self.runtime,"operator",self.w.revision,[{"op":"simulation.enable"}],role="operator")
                            self.live=True;self.last_tick=self.clock()
                elif verb=="pulse":
                    if target!=("map13" if self.period else "map12" if self.memories else "map11" if self.refills else "map10" if self.supplies else "map9"):raise Invalid("invalid live pulse")
                    now=self.clock()
                    if realtime:
                        knock=self._period_pulse(seq)
                    elif now-self.last_tick>=self.minute_seconds:
                        from imago_engine.simulation import Simulation
                        minute=Simulation(self.w).minute()+1
                        from imago_engine.period1967 import state
                        prior=state(self.w.db) if self.period else None
                        self.w.commit("tick."+self.runtime+"."+str(seq),"operator",self.w.revision,[{"op":"simulation.step","minute":minute}],role="operator")
                        if prior and prior["phase"]!="knocking" and state(self.w.db)["phase"]=="knocking":
                            with self.w.tx():
                                knock=self.game._body(self.actor,self.context)["frame"] in ("living","bedroom")
                        self.last_tick=now
                elif verb=="drop_held":
                    if target!="self":raise Invalid("invalid hand release")
                    from imago_engine.carrying import held,nearby_drop
                    with self.w.tx():
                        p=self.game._body(self.actor,self.context);load=held(self.game.db,self.actor)
                        if not load:raise Invalid("nothing held")
                        position=nearby_drop(self.game,p,load[0],load[1],grid_only=True)
                    self.game.execute(self.runtime+"."+str(seq),self.actor,base,{"action":"drop","target":load[0],"position":position},context=self.context,role="adapter")
                elif verb=="slide":
                    parts=target.split(":")
                    if len(parts)!=2 or parts[0]!="chair":raise Invalid("unsupported native slide target")
                    intent=move_intent(self.game,self.actor,self.context,parts[1]);intent.update({"action":"slide","target":parts[0]})
                    self.game.execute(self.runtime+"."+str(seq),self.actor,base,intent,context=self.context,role="adapter")
                else:
                    intent=move_intent(self.game,self.actor,self.context,target,period=self.period)
                    self.game.execute(self.runtime+"."+str(seq),self.actor,base,intent,context=self.context,role="adapter")
                    if realtime:knock=self._period_pulse(seq)
                s=snapshot(self.game,self.actor,self.context,extended=self.extended,carrying=self.carrying,manipulation=self.manipulation,live=self.live,supplies=self.supplies,refills=self.refills,period=self.period);revision=s["revision"];kind="map";lines=[wire(s)]
            elif verb=="under":
                from imago_engine.postures import Postures
                result=Postures(self.game).look_under(self.actor,target,context=self.context,role="adapter")
                names=[v["label"] for v in result["visible"]]
                text="Underneath: "+(", ".join(names) if names else "Nothing visible.")
                kind="look";revision=result["revision"];lines=[hx("Underneath"),hx(text)]
            elif verb=="visit_request":
                from imago_engine.period1967 import options
                with self.w.tx():
                    p=self.game._body(self.actor,self.context)
                    if base!=self.w.revision or target!="door.entrance" or "visit_request" not in options(self.game,self.actor,p,target):raise Invalid("no visitor")
                    revision=self.w.revision
                kind="menu";lines=[hx("Could I have some water? The pipes have failed again."),
                    "visit_invite "+hx("Come in."),"visit_fetch "+hx("I'll fill it for you."),"visit_refuse "+hx("I'm out of water.")]
            elif verb in ("memory_peek","memory_recall"):
                from imago_engine.thoughts import Thoughts
                thoughts=Thoughts(self.w)
                with self.w.tx():
                    page=self.memory_page
                    if not page or base!=page[0] or base!=self.w.revision or not re.fullmatch(r"memory\.[0-9]{1,2}",target):raise Invalid("stale memory selection")
                    index=int(target.split(".")[1])
                    if not 0<=index<len(page[1]):raise Invalid("unknown memory selection")
                    subject=page[1][index]
                    if verb=="memory_recall":
                        receipt=thoughts.record_locked(self.runtime+"."+str(seq),self.actor,self.context,base,subject)
                        thought=receipt["thought"];revision=receipt["revision"]
                    else:
                        thought=thoughts.known_locked(self.actor,self.context,subject);revision=self.w.revision
                text=thought["text"] or "No further details come to mind."
                if verb=="memory_peek":
                    kind="look";lines=[hx(thought["label"]),hx(text)]
                else:
                    kind="message";lines=[hx(thought["label"]+"\n"+text)]
                    from probes.genesis.map_contract import snapshot,wire
                    s=snapshot(self.game,self.actor,self.context,extended=self.extended,carrying=self.carrying,manipulation=self.manipulation,live=self.live,supplies=self.supplies,refills=self.refills,period=self.period)
                    if s["revision"]!=revision:raise Invalid("memory projection changed")
                    lines.append(wire(s));self.memory_page=None
            elif verb=="look" and target=="inventory" and self.extended:
                with self.w.tx():
                    self.game._body(self.actor,self.context)
                    items=self.game.inventory(self.actor);revision=self.w.revision
                text="\n".join(v["label"] for v in items) if items else "You are carrying nothing."
                kind="look";lines=[hx("Inventory"),hx(text+self.look_note("inventory"))]
            elif verb=="look":
                distance=None;aim_revision=None
                if target.startswith(("aim.","ground.")) and not self.period:
                    raise Invalid("period observation unavailable")
                if target.startswith("ground."):
                    from probes.genesis.period_aim import ground
                    with self.w.tx():
                        text=ground(self.game,self.actor,self.context,target)
                        title="Floor";revision=self.w.revision
                    details=None
                elif target.startswith("aim."):
                    from probes.genesis.period_aim import ray
                    with self.w.tx():
                        hit=ray(self.game,self.actor,self.context,target)
                        aim_revision=self.w.revision
                    if hit:
                        obj,distance=hit
                        details=self.interactions.look(self.actor,obj,context=self.context,role="adapter")
                        if details["revision"]!=aim_revision:raise Invalid("observation changed")
                    else:
                        title="Look";text="Nothing catches your eye that way.";revision=aim_revision
                        details=None
                else:
                    details=self.interactions.look(self.actor,target,context=self.context,role="adapter")
                if details is not None:
                    obj=details["object"];text=obj["description"];title=obj["label"];revision=details["revision"]
                    if "door_state" in obj:text+="\nIt is "+obj["door_state"]+"."
                    if "condition" in obj:text+="\nIt looks "+obj["condition"]+"."
                    if distance:text+="\nAbout %d %s away."%(distance,"meter" if distance==1 else "meters")
                text+=self.look_note(obj["id"] if details is not None else target)
                kind="look";lines=[hx(title),hx(text)]
            elif verb=="menu":
                if target=="inner" and self.extended:
                    with self.w.tx():
                        self.game._body(self.actor,self.context);revision=self.w.revision
                    kind="menu";lines=[hx("Inner menu")]
                    if self.period:
                        from imago_engine.postures import Postures
                        if {"action":"stand"} in Postures(self.game).options(self.actor,context=self.context,role="adapter")["intents"]:
                            lines.append("stand "+hx("Stand up"))
                    else:
                        lines.append("posture "+hx("Posture"))
                    lines.append("inventory "+hx("Inventory"))
                    if self.memories:lines.append("memories "+hx("Memories"))
                elif self.memories and (target=="memories" or re.fullmatch(r"memories\.[0-9]{1,6}",target)):
                    from imago_engine.thoughts import Thoughts
                    offset=0 if target=="memories" else int(target.split(".")[1])
                    if offset%12:raise Invalid("invalid memory page")
                    with self.w.tx():
                        thoughts=Thoughts(self.w);mind=thoughts._mind(self.actor,self.context)
                        entries=thoughts._ranked(mind,thoughts._depth(self.actor),13,offset)
                        revision=self.w.revision
                    if offset and not entries:raise Invalid("empty memory page")
                    self.memory_page=(revision,[e["subject"] for e in entries[:12]])
                    kind="menu";lines=[hx("Memories")]
                    for i,e in enumerate(entries[:12]):
                        label=e["label"].encode("utf-8")[:80].decode("utf-8",errors="ignore")
                        lines.append("memory:"+str(i)+" "+hx(label))
                    if offset:lines.append("mempage:"+str(offset-12)+" "+hx("Previous"))
                    if len(entries)>12:lines.append("mempage:"+str(offset+12)+" "+hx("Next"))
                elif target=="inventory" and self.carrying:
                    with self.w.tx():
                        self.game._body(self.actor,self.context)
                        items=self.game.inventory(self.actor);revision=self.w.revision
                    kind="menu";lines=[hx("Inventory")]
                    for item in items:
                        lines.append("item:"+item["id"]+" "+hx(item["label"]))
                elif target=="self" and self.extended:
                    from imago_engine.postures import Postures
                    result=Postures(self.game).options(self.actor,context=self.context,role="adapter")
                    kind="menu";revision=result["revision"];lines=[hx("Posture")]
                    for intent in result["intents"]:
                        a=intent["action"]
                        if not self.period or a=="stand":
                            lines.append(a+" "+hx("Crouch" if a=="crouch" else "Stand up"))
                else:
                    result=self.interactions.menu(self.actor,target,context=self.context,role="adapter")
                    kind="menu";revision=result["revision"];lines=[hx(result["target"]["label"])]
                    allowed=("open","close","traverse","take","read","talk","operate")+(("eat","drink") if self.supplies else ())+(("refill",) if self.refills else ())+(("sit","lie") if self.extended else ())
                    if self.period:
                        from imago_engine.period1967 import options
                        with self.w.tx():
                            p=self.game._body(self.actor,self.context)
                            actions=options(self.game,self.actor,p,target)
                        labels={"pour_glass":"Fill a glass","visit_request":"Answer the knock","visit_return":"Return the jug","visit_dismiss":"Say goodbye"}
                        lines.extend(a+" "+hx(labels[a]) for a in actions)
                    for cmd in result["commands"]:
                        if self.period and target in ("stairs.exit","stairs.up") and cmd["intent"]["action"] in ("open","close","traverse"):continue
                        if not cmd["parameters"] and cmd["intent"]["action"] in allowed:
                            if cmd["intent"]["action"]=="take" and self.native_map and target not in (("book","crate","wristwatch","water.bottle","food.packet","water.glass","neighbor.jug") if self.period else ("book","crate","wristwatch","water.bottle","food.packet") if self.supplies else ("book","crate") if self.carrying else ("book",)):continue
                            lines.append(cmd["intent"]["action"]+" "+hx(cmd["label"]))
                        elif self.carrying and cmd["intent"]["action"]=="drop" and target in (("book","crate","wristwatch","water.bottle","food.packet","water.glass","neighbor.jug") if self.period else ("book","crate","wristwatch","water.bottle","food.packet") if self.supplies else ("book","crate")):
                            lines.append("drop_auto "+hx("Drop"))
                    if self.extended:
                        from imago_engine.postures import Postures
                        from imago_engine.surfaces import Surfaces
                        try:Postures(self.game).look_under(self.actor,target,context=self.context,role="adapter")
                        except Invalid:pass
                        else:lines.append("under "+hx("Look underneath"))
                        if target=="table":
                            try:Surfaces(self.game).candidate(self.actor,self.game._body(self.actor,self.context),"book",target)
                            except Invalid:pass
                            else:lines.append("place_book "+hx("Place book"))
                        # Standing must remain reachable even while facing furniture.
                        options=Postures(self.game).options(self.actor,context=self.context,role="adapter")
                        if not self.period and {"action":"stand"} in options["intents"]:
                            lines.append("stand "+hx("Stand up"))
            else:
                if verb=="take" and self.native_map and target not in (("book","crate","wristwatch","water.bottle","food.packet","water.glass","neighbor.jug") if self.period else ("book","crate","wristwatch","water.bottle","food.packet") if self.supplies else ("book","crate") if self.carrying else ("book",)):raise Invalid("unsupported native item")
                if verb=="drop_auto" and target not in (("book","crate","wristwatch","water.bottle","food.packet","water.glass","neighbor.jug") if self.period else ("book","crate","wristwatch","water.bottle","food.packet") if self.supplies else ("book","crate")):raise Invalid("unsupported native item")
                intent={"action":verb,"target":target}
                if verb=="drop_auto":
                    import json
                    from imago_engine.carrying import nearby_drop
                    with self.w.tx():
                        p=self.game._body(self.actor,self.context)
                        row=self.game.db.execute("SELECT placement FROM ordinary_carried WHERE actor=? AND item=?",(self.actor,target)).fetchone()
                        if not row:raise Invalid("item not carried")
                        position=nearby_drop(self.game,p,target,json.loads(row[0]),grid_only=True)
                    intent={"action":"drop","target":target,"position":position}
                if verb in ("sit","lie") and target!={"sit":"chair","lie":"bed"}[verb]:
                    raise Invalid("unsupported native furniture anchor")
                if verb in ("stand","crouch"):
                    if target!="self":raise Invalid("invalid posture target")
                    intent={"action":verb}
                elif verb=="place_book":
                    if target!="table":raise Invalid("invalid fixture support")
                    intent={"action":"place_on","target":"book","support":target}
                result=self.game.execute(self.runtime+"."+str(seq),self.actor,base,
                    intent,context=self.context,role="adapter")
                revision=result["revision"];out=result["outcome"];failed=out.get("result")=="failure"
                text=out.get("message") or {"open":"Opened.","close":"Closed.","traverse":"Entered.",
                    "take":"Taken.","drop_auto":"Dropped.","sit":"Seated.","lie":"Lying down.","stand":"Standing.",
                    "crouch":"Crouched.","place_book":"Book placed."}.get(verb,"Done.")
                lines=[hx(text)]
                if self.native_map:
                    from probes.genesis.map_contract import snapshot,wire
                    s=snapshot(self.game,self.actor,self.context,extended=self.extended,carrying=self.carrying,manipulation=self.manipulation,live=self.live,supplies=self.supplies,refills=self.refills,period=self.period)
                    if s["revision"]!=revision:raise Invalid("native projection changed")
                    lines.append(wire(s))
                if self.dialogues and verb=="talk" and target=="neighbor.body":
                    from imago_engine.dialogue import Dialogue
                    with self.w.tx():
                        if self.w.revision!=revision:raise Invalid("conversation revision changed")
                        self.conversation=Dialogue(self.game,self.actor,self.context,target,revision,text,multiple=self.multiple,overlay=self.overlay,period=self.period)
                        kind="dialogue";lines=self._dialogue_lines(self.conversation.current())
        except Invalid:
            self.conversation=None
            revision=self.w.revision;kind="error";lines=[hx("That action is unavailable. Try again.")]
            if self.native_map:
                from probes.genesis.map_contract import snapshot,wire
                try:
                    s=snapshot(self.game,self.actor,self.context,extended=self.extended,carrying=self.carrying,manipulation=self.manipulation,live=self.live,supplies=self.supplies,refills=self.refills,period=self.period)
                    revision=s["revision"];lines.append(wire(s))
                except Invalid:pass
        if self.audio:
            from imago_engine.soundscape import resolve,cue
            with self.w.tx():
                try:
                    p=self.game._body(self.actor,self.context)
                    from imago_engine.gameplay import bounds, center
                    track=resolve(self.w,p["frame"],listener_mm=center(bounds(p)))["track"]
                except Invalid:track="silence"
                # Do not mix a later revision into a prior gameplay receipt.
                if self.w.revision!=revision:track="silence"
            lines.append("AUDIO "+track+" "+("knock" if knock and kind=="map" else cue(verb,kind,failed=failed)))
        if not 0<=revision<=999999999:raise Invalid("context revision exhausted")
        response=("IMAGOC1 %s %d %d %s\n"%(self.runtime,seq,revision,kind)+"\n".join(lines)+"\n").encode("ascii")
        if len(response)>MAX_RESPONSE:raise Invalid("context response too large")
        self.sequence,self.last,self.response=seq,data,response
        return response
    def _dialogue_lines(self,response):
        if response["kind"]=="ended":return [hx(response["text"])]
        lines=[hx(response["title"]),hx(response["text"])]
        if self.multiple:
            lines.append("WORDS "+(" ".join(hx(w) for w in response["words"]) or "-"))
        elif response["kind"]=="dialogue":lines.append("WORD "+(hx(response["word"]) if response["word"] else "-"))
        return lines
    def poll(self):
        try:data=bounded_read(self.root/"request",320)
        except (FileNotFoundError,Invalid):return
        response=self.process(data)
        if response is not None:
            path=self.root/"response"
            try:old=bounded_read(path,MAX_RESPONSE)
            except (FileNotFoundError,Invalid):old=None
            if old!=response:atomic_write(path,response)
