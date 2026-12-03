"""Bounded NPC goal resolution, using semantic home edges.

The trusted scheduler supplies simulation minutes; no wall-clock assumption
or autonomous timer. Native navigation owns walking/pathfinding.
"""
from collections import deque
from .ontology import Invalid,identifier
from .geometry import vector,contains,metres
from .thoughts import Thoughts
from .postures import Postures,stance

MAX_ROUTE_EDGES=128
MAX_ROUTE_FRAMES=64
SCHEMA=(
    """CREATE TABLE npc_routines(
        actor TEXT PRIMARY KEY REFERENCES embodiment_actors(actor),
        sleep_start INTEGER NOT NULL CHECK(sleep_start BETWEEN 0 AND 1439),
        wake_start INTEGER NOT NULL CHECK(wake_start BETWEEN 0 AND 1439),
        last_minute INTEGER, state TEXT NOT NULL,
        CHECK(sleep_start<>wake_start))""",
    "CREATE UNIQUE INDEX ordinary_one_home ON relations(source) WHERE kind='home'",
    "CREATE UNIQUE INDEX ordinary_one_sleep_place ON relations(source) WHERE kind='sleep_place'",
)
def install(db):
    for sql in SCHEMA:db.execute(sql)
def relation(db,source,kind):
    r=db.execute("SELECT target FROM relations WHERE source=? AND kind=?",(source,kind)).fetchone()
    return r[0] if r else None

class Routines:
    def __init__(self,game):
        self.game=game;self.w=game.w;self.db=game.db;self.g=game.g;self.t=game.t;self.e=game.e
    def configure(self,op,revision):
        if set(op)!={"op","actor","sleep_start","wake_start"}:raise Invalid("invalid NPC routine")
        actor=identifier(op["actor"]);self.e.actor(actor)
        s,w=op["sleep_start"],op["wake_start"]
        if any(type(v) is not int or not 0<=v<1440 for v in (s,w)) or s==w:
            raise Invalid("invalid routine window")
        if self.db.execute("SELECT 1 FROM npc_routines WHERE actor=?",(actor,)).fetchone():
            raise Invalid("routine version already configured")
        self.db.execute("INSERT INTO npc_routines VALUES(?,?,?,NULL,'idle')",(actor,s,w))
        self.w._touch(self.w.entity(actor),revision)
        return {"op":"ordinary.schedule","subjects":[actor],"before":None,"after":{"sleep_start":s,"wake_start":w}}
    def _route(self,source,target):
        queue=deque([(source,None)]);seen={source};examined=0
        while queue:
            frame,first=queue.popleft()
            rows=list(self.db.execute("""SELECT entity FROM spatial_portals WHERE plane='physical' AND
                (source=? OR (target=? AND bidirectional=1)) ORDER BY entity LIMIT ?""",
                (frame,frame,MAX_ROUTE_EDGES-examined+1)))
            examined+=len(rows)
            if examined>MAX_ROUTE_EDGES:raise Invalid("NPC route budget exceeded")
            for r in rows:
                id=r[0]
                if not self.game._label(id):continue
                try:
                    gate=self.t.portal(id);self.t._gate(id,gate["target"],open_required=False)
                    body=self.w.entity(id);p=self.g.placement(id)
                    state=body["aspects"]["space"]["properties"]["traversable"]
                    if body["kind"]!="door" or state["state"]!="known" or type(state["value"]) is not bool or not p or p["frame"]!=gate["source"] or p["plane"]!="physical":continue
                except Invalid:continue
                dest=gate["target"] if frame==gate["source"] else gate["source"]
                if dest in seen:continue
                seen.add(dest)
                if len(seen)>MAX_ROUTE_FRAMES:raise Invalid("NPC route budget exceeded")
                step=first or (id,"source" if frame==gate["source"] else "target")
                if dest==target:return step
                queue.append((dest,step))
        return None
    def _act(self,actor,context,intent,revision):
        self.db.execute("SAVEPOINT routine_action")
        try:
            effect=self.game.apply({"op":"ordinary.action","actor":actor,"context":context,
                                    "intent":intent,"version":1},revision)
        except Invalid:
            self.db.execute("ROLLBACK TO routine_action")
            self.db.execute("RELEASE routine_action")
            return None
        self.db.execute("RELEASE routine_action")
        return effect

    def _approach(self,actor,p,context,target,revision):
        # At most one collision-checked cardinal half-metre step per tick.
        old=vector(p["position"])
        axes=sorted((0,1),key=lambda i:(-abs(target[i]-old[i]),i))
        for axis in axes:
            delta=target[axis]-old[axis]
            if not delta:continue
            new=list(old);new[axis]+=max(-500,min(500,delta))
            effect=self._act(actor,context,{"action":"move","position":metres(new)},revision)
            if effect:return effect
        return None

    def _travel(self,actor,p,context,room,revision):
        from .gameplay import bounds,center
        route=self._route(p["frame"],room)
        if route is None:return {"state":"no_route"},None
        id,side=route;gate=self.t.portal(id)
        aperture=(vector(gate[side+"_lower"]),vector(gate[side+"_upper"]))
        if not contains(aperture,bounds(p)):
            c=center(aperture);bc=center(bounds(p));old=vector(p["position"])
            target=tuple(old[i]+c[i]-bc[i] for i in range(3))
            effect=self._approach(actor,p,context,target,revision)
            return {"state":"approach_portal" if effect else "blocked","target":id},effect
        action="traverse" if self.w.entity(id)["aspects"]["space"]["properties"]["traversable"]["value"] else "open"
        effect=self._act(actor,context,{"action":action,"target":id},revision)
        return {"state":action if effect else "blocked","target":id},effect

    def _resource_rooms(self,mind,key,current):
        import json
        # Use remembered rooms from Mind, never global positions of unseen items.
        rows=self.db.execute("""SELECT s.subject,s.facts FROM mind_stack s JOIN spatial_frames f
            ON f.id=s.subject WHERE s.mind=? ORDER BY s.position DESC LIMIT 129""",(mind,)).fetchall()
        if len(rows)>128:raise Invalid("resource memory budget")
        return [r["subject"] for r in rows if r["subject"]!=current and
                any(f["property"]==key for f in json.loads(r["facts"]))]

    def _refill_goal(self,actor,p,context,mind,revision):
        from .gameplay import bounds,center
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='ordinary_refillable'").fetchone():
            return None,None
        rows=self.db.execute("""SELECT r.item,i.actor AS owner,q.frame FROM ordinary_refillable r
            JOIN ordinary_consumables c ON c.item=r.item LEFT JOIN ordinary_carried i ON i.item=r.item
            LEFT JOIN spatial_placements q ON q.entity=r.item
            WHERE c.portions=0 AND (i.actor=? OR (q.frame=? AND q.plane=?))
            ORDER BY i.actor IS NULL,r.item LIMIT 129""",(actor,p["frame"],p["plane"])).fetchall()
        if len(rows)>128:raise Invalid("container search budget")
        for row in rows:
            id=row["item"]
            if row["owner"]!=actor:
                try:q,_=self.game._view_target(p,id)
                except Invalid:continue
                effect=self._act(actor,context,{"action":"take","target":id},revision)
                if not effect:effect=self._approach(actor,p,context,center(bounds(q)),revision)
                if effect:return {"state":"collect_container","target":id},effect
                continue
            effect=self._act(actor,context,{"action":"refill","target":id},revision)
            if effect:return {"state":"refill","target":id},effect
            sources=self.db.execute("""SELECT s.item FROM ordinary_water_sources s JOIN spatial_placements q
                ON q.entity=s.item WHERE q.frame=? AND q.plane=? AND s.units>0 ORDER BY s.item LIMIT 129""",(p["frame"],p["plane"])).fetchall()
            if len(sources)>128:raise Invalid("source search budget")
            for source in sources:
                try:q,_=self.game._view_target(p,source[0])
                except Invalid:continue
                effect=self._approach(actor,p,context,center(bounds(q)),revision)
                if effect:return {"state":"approach_water_source","target":source[0]},effect
            for room in self._resource_rooms(mind,"water_source",p["frame"]):
                outcome,effect=self._travel(actor,p,context,room,revision)
                if effect:return outcome,effect
        return None,None

    def step(self,actor,p,context,minute,revision):
        if type(minute) is not int or not 0<=minute<=10**12:raise Invalid("invalid simulation minute")
        if self.e.control(actor)["mode"]!="npc":raise Invalid("routine cannot control a player")
        row=self.db.execute("SELECT * FROM npc_routines WHERE actor=?",(actor,)).fetchone()
        if row is None:raise Invalid("no reviewed routine")
        if row["last_minute"] is not None and minute<=row["last_minute"]:raise Invalid("routine minute already processed or stale")
        from .period1967 import tick as visit_tick
        visit=visit_tick(self,actor,p,context,minute,revision)
        if visit is not None:return visit
        day=minute%1440;s,w=row["sleep_start"],row["wake_start"]
        def sleep_window(m):
            day=m%1440
            return (s<=day<w) if s<w else (day>=s or day<w)
        scheduled=sleep_window(minute)
        previous=row["last_minute"]
        thoughts=Thoughts(self.w);mind=thoughts._mind(actor,context)
        active=thoughts.active_locked(actor,context)
        thought_effect=None
        # The clock introduces a thought on entering the window, rather
        # than independently forcing the NPC to execute sleep every tick.
        if scheduled and (previous is None or not sleep_window(previous) or minute-previous>=1440):
            try:thoughts.known_locked(actor,context,"concept.sleep")
            except Invalid:pass
            else:
                thought_effect=thoughts.apply({"op":"mind.think","actor":actor,"context":context,"subject":"concept.sleep"},revision)
                active="concept.sleep"
        elif not scheduled and previous is not None and sleep_window(previous) and active=="concept.sleep" and not self.db.execute("SELECT 1 FROM mind_influences WHERE mind=? AND subject='concept.sleep'",(mind,)).fetchone():
            thought_effect=thoughts.apply({"op":"mind.think","actor":actor,"context":context,"subject":mind},revision)
            active=mind
        sleeping=active=="concept.sleep"
        outcome={"state":"idle"};effect=None
        if not sleeping and row["state"]=="resting" and stance(self.db,p["entity"])=="lying":
            effect=self._act(actor,context,{"action":"stand"},revision)
            if effect is None:outcome={"state":"resting"}
        if active in ("concept.food","concept.water") and effect is None and stance(self.db,p["entity"])=="standing":
            need="hunger" if active=="concept.food" else "thirst";action="eat" if need=="hunger" else "drink"
            from .gameplay import known,bounds,center
            pressure=known(self.w.entity(p["entity"]),"life",need)
            if type(pressure) is int and pressure>40 and self.db.execute("SELECT 1 FROM sqlite_master WHERE name='ordinary_consumables'").fetchone():
                rows=self.db.execute("""SELECT c.item FROM ordinary_consumables c
                    LEFT JOIN ordinary_carried i ON i.item=c.item LEFT JOIN spatial_placements q ON q.entity=c.item
                    WHERE c.need=? AND c.portions>0 AND (i.actor=? OR (q.frame=? AND q.plane=?)) ORDER BY c.item LIMIT 129""",
                    (need,actor,p["frame"],p["plane"])).fetchall()
                if len(rows)>128:raise Invalid("consumable search budget exceeded")
                outcome={"state":"seeking_"+need}
                for supply in rows:
                    id=supply[0]
                    try:
                        if not self.game.carried(id):self.game._view_target(p,id)
                    except Invalid:continue
                    effect=self._act(actor,context,{"action":action,"target":id},revision)
                    if effect:outcome={"state":action,"target":id};break
                    q=self.g.placement(id)
                    if q:
                        effect=self._approach(actor,p,context,center(bounds(q)),revision)
                        if effect:outcome={"state":"approach_"+need,"target":id};break
                if effect is None and need=="thirst":
                    refill_outcome,effect=self._refill_goal(actor,p,context,mind,revision)
                    if refill_outcome:outcome=refill_outcome
                if effect is None:
                    for room in self._resource_rooms(mind,"food" if need=="hunger" else "water",p["frame"]):
                        travel,effect=self._travel(actor,p,context,room,revision)
                        if effect:outcome=travel;break
        if sleeping:
            home=relation(self.db,actor,"home")
            if home is None:outcome={"state":"no_home"}
            elif p["frame"]==home:
                bed=relation(self.db,home,"sleep_place")
                if bed is None:outcome={"state":"no_sleep_place"}
                else:
                    q=self.g.placement(bed)
                    if not q or q["frame"]!=home or q["plane"]!="physical" or not self.game._label(bed):
                        outcome={"state":"no_sleep_place"}
                    else:
                        state=Postures(self.game).state(p)
                        if state["stance"]=="lying" and state["support"]==bed:
                            outcome={"state":"resting","target":bed}
                        elif state["stance"]!="standing":
                            effect=self._act(actor,context,{"action":"stand"},revision)
                            outcome={"state":"standing" if effect else "blocked","target":bed}
                        else:
                            effect=self._act(actor,context,{"action":"lie","target":bed},revision)
                            if effect:outcome={"state":"resting","target":bed}
                            else:
                                from .gameplay import bounds,center
                                target=center(bounds(q))
                                effect=self._approach(actor,p,context,target,revision)
                                outcome={"state":"approach_sleep_place" if effect else "blocked","target":bed}
            else:
                route=self._route(p["frame"],home)
                if route is None:outcome={"state":"no_route"}
                else:
                    id,side=route;gate=self.t.portal(id)
                    aperture=(vector(gate[side+"_lower"]),vector(gate[side+"_upper"]))
                    from .gameplay import bounds
                    if not contains(aperture,bounds(p)):
                        from .gameplay import center
                        c=center(aperture);body_center=center(bounds(p));old=vector(p["position"])
                        target=tuple(old[i]+c[i]-body_center[i] for i in range(3))
                        effect=self._approach(actor,p,context,target,revision)
                        outcome={"state":"approach_portal" if effect else "blocked","target":id,"lower":gate[side+"_lower"],"upper":gate[side+"_upper"]}
                    else:
                        is_open=self.w.entity(id)["aspects"]["space"]["properties"]["traversable"]["value"]
                        action="traverse" if is_open else "open"
                        # Reuse the ordinary action resolver. The savepoint keeps
                        # a blocked action from partially mutating a routine tick.
                        self.db.execute("SAVEPOINT routine_action")
                        try:
                            effect=self.game.apply({"op":"ordinary.action","actor":actor,"context":context,
                                "intent":{"action":action,"target":id},"version":1},revision)
                        except Invalid:
                            self.db.execute("ROLLBACK TO routine_action")
                            self.db.execute("RELEASE routine_action")
                            outcome={"state":"blocked","target":id}
                        else:
                            self.db.execute("RELEASE routine_action")
                            outcome={"state":action,"target":id}
        self.db.execute("UPDATE npc_routines SET last_minute=?,state=? WHERE actor=?",(minute,outcome["state"],actor))
        self.w._touch(self.w.entity(actor),revision)
        subjects={actor}
        if thought_effect:subjects.update(thought_effect["subjects"])
        if effect:subjects.update(effect["subjects"])
        return {"op":"ordinary.routine","subjects":sorted(subjects),"before":{"minute":row["last_minute"],"state":row["state"]},
                "after":{"minute":minute,**outcome},"action_effect":effect,"thought_effect":thought_effect}
