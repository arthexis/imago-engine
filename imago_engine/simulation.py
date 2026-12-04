"""Shared deterministic minute kernel for the live world and Time projections."""
from .ontology import Invalid
from .embodiment import Embodiment
from .gameplay import Gameplay,known
from .physiology import Physiology
from .postures import stance

MAX_ACTORS=16
POLICY="simulation.minute.v1"
DEFAULT_NEEDS=(("hunger",10),("thirst",5),("fatigue",3))
GENESIS_1967_NEEDS=(("hunger",6),("thirst",4),("fatigue",14))

def install(db):
    db.execute("CREATE TABLE simulation_profile(singleton INTEGER PRIMARY KEY CHECK(singleton=1),enabled INTEGER NOT NULL CHECK(enabled IN (0,1)))")
    db.execute("INSERT INTO simulation_profile VALUES(1,0)")

class Simulation:
    def __init__(self,w):
        self.w=w;self.db=w.db;self.game=Gameplay(w);self.e=Embodiment(w);self.life=Physiology(w)

    def minute(self):
        return self.db.execute("SELECT minute FROM simulation_clock").fetchone()[0]

    def enabled(self):
        # Old historical anchor snapshots predate this optional policy.
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='simulation_profile'").fetchone():return False
        return bool(self.db.execute("SELECT enabled FROM simulation_profile").fetchone()[0])

    def actors(self):
        rows=self.db.execute("SELECT actor FROM embodiment_actors ORDER BY actor LIMIT ?",(MAX_ACTORS+1,)).fetchall()
        if len(rows)>MAX_ACTORS:raise Invalid("simulation actor budget exceeded")
        return [self.e.actor(row[0]) for row in rows]

    def routines(self,actors):
        result=[]
        for a in actors:
            c=a["control"]
            if c["mode"]!="npc" or a["autonomy"]!="volitional":continue
            row=self.db.execute("SELECT last_minute FROM npc_routines WHERE actor=?",(a["actor"],)).fetchone()
            if row is None:continue
            if row[0] is not None and row[0]>self.minute():raise Invalid("simulation clock behind routine")
            result.append((a["actor"],{k:c[k] for k in ("controller","principal","generation")}))
        return result

    def needs(self,a,minute,*,quiet_period=False):
        body=self.w.entity(a["body"])
        if known(body,"life","alive") is not True:return {}
        resting=stance(self.db,a["body"])=="lying"
        changes={}
        for key,period in (GENESIS_1967_NEEDS if quiet_period else DEFAULT_NEEDS):
            old=known(body,"life",key)
            old=old if type(old) is int else 0
            if key=="fatigue" and resting:
                delta=-int(minute%6==0) if quiet_period else -2
            else:delta=int(minute%period==0)
            new=max(0,min(100,old+delta))
            # Initialize unknown state once, then avoid needless events.
            if known(body,"life",key)!=new:changes[key]=new
        return changes

    def enable(self,op,revision):
        if set(op)!={"op"}:raise Invalid("invalid simulation profile")
        if self.enabled():return None
        self.db.execute("UPDATE simulation_profile SET enabled=1")
        return {"op":"simulation.enable","subjects":[],"before":False,"after":True,"policy":POLICY}

    def step(self,op,revision,*,exclude=(),quiet_period=False):
        if set(op)!={"op","minute"} or type(op["minute"]) is not int or op["minute"]!=self.minute()+1:
            raise Invalid("one canonical simulation minute required")
        minute=op["minute"];actors=self.actors();routines=self.routines(actors)
        effects=[self.life.advance({"op":"time.advance","minute":minute},revision)]
        if self.enabled():
            for a in actors:
                needs=self.needs(a,minute,quiet_period=quiet_period)
                if needs:
                    effects.append(self.life.tick({"op":"life.tick","body":a["body"],"minute":minute,"needs":needs},revision))
        for actor,context in routines:
            if actor in exclude:continue
            effects.append(self.game.apply({"op":"ordinary.action","actor":actor,"context":context,
                    "intent":{"action":"routine","minute":minute},"version":1},revision))
        subjects=sorted({s for effect in effects for s in effect["subjects"]})
        return {"op":"simulation.step","subjects":subjects,"minute":minute,"effects":effects}
