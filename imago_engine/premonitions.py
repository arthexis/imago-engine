"""Time extrapolation from present state; Fate retains a contingent vision.

Trusted operator prototype only. Forecasts execute the ordinary simulation in
a private transaction savepoint, always rolled back, never in the real future.
"""
import json
from .ontology import Invalid,identifier
from .embodiment import Embodiment
from .gameplay import Gameplay
from .postures import Postures
from .physiology import Physiology

POLICY="time.extrapolation.v1"
MAX_HORIZON=2880
MAX_ACTORS=16
MAX_ACTOR_TICKS=4096

def encode(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)

def install(db):
    db.execute("""CREATE TABLE fate_premonitions(
        id TEXT PRIMARY KEY,
        owner TEXT NOT NULL REFERENCES entities(id),
        target TEXT NOT NULL REFERENCES embodiment_actors(actor),
        origin_revision INTEGER NOT NULL,
        origin_minute INTEGER NOT NULL,
        target_minute INTEGER NOT NULL,
        policy TEXT NOT NULL,
        prediction TEXT NOT NULL,
        assumptions TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','matched','diverged','unverified')),
        observed TEXT)""")
    db.execute("CREATE INDEX fate_premonitions_owner ON fate_premonitions(owner,origin_revision,id)")

class Premonitions:
    def __init__(self,w):
        self.w=w;self.db=w.db;self.e=Embodiment(w);self.game=Gameplay(w)

    def _minute(self):
        return self.db.execute("SELECT minute FROM simulation_clock WHERE singleton=1").fetchone()[0]

    def _snapshot(self,actor):
        a=self.e.actor(actor)
        p=self.game.g.placement(a["body"])
        row=self.db.execute("SELECT state,last_minute FROM npc_routines WHERE actor=?",(actor,)).fetchone()
        return {"body":a["body"],"frame":p["frame"] if p else None,
                "position":p["position"] if p else None,
                "posture":Postures(self.game).state(p)["stance"] if p else None,
                "routine":row["state"] if row else None,
                "autonomy":a["autonomy"]}

    def _forecast(self,target,origin,until,revision):
        if not self.db.in_transaction:raise Invalid("forecast requires transaction")
        # Same state and resolvers as real gameplay; no player input is invented.
        rows=self.db.execute("""SELECT actor,last_minute FROM npc_routines
                ORDER BY actor LIMIT ?""",(MAX_ACTORS+1,)).fetchall()
        if len(rows)>MAX_ACTORS:raise Invalid("forecast actor budget exceeded")
        actors=[]
        for row in rows:
            a=self.e.actor(row["actor"]);c=a["control"]
            if c["mode"]!="npc" or a["autonomy"]!="volitional":continue
            if row["last_minute"] is not None and row["last_minute"]>origin:
                raise Invalid("simulation clock behind NPC routine")
            actors.append((row["actor"],{k:c[k] for k in ("controller","principal","generation")}))
        if (until-origin)*len(actors)>MAX_ACTOR_TICKS:raise Invalid("forecast tick budget exceeded")
        if target not in {a for a,_ in actors}:raise Invalid("target has no supported autonomous model")
        self.db.execute("SAVEPOINT future_projection")
        try:
            for minute in range(origin+1,until+1):
                rev=revision+(minute-origin)
                Physiology(self.w).advance({"op":"time.advance","minute":minute},rev)
                for actor,context in actors:
                    self.game.apply({"op":"ordinary.action","actor":actor,"context":context,
                        "intent":{"action":"routine","minute":minute},"version":1},rev)
            prediction=self._snapshot(target)
        finally:
            self.db.execute("ROLLBACK TO future_projection")
            self.db.execute("RELEASE future_projection")
        return prediction,{"player_input":"none","autonomous_models":[a for a,_ in actors],
            "physiology":"current needs held; timed influences expire",
            "tick_minutes":1,"scope":"reviewed ordinary NPC routines; unsimulated behavior unknown"}

    def apply(self,op,revision):
        if op["op"]=="fate.premonition":
            if set(op)!={"op","id","owner","target","minute"}:raise Invalid("invalid premonition")
            id,owner,target=(identifier(op[k]) for k in ("id","owner","target"))
            self.e.actor(owner);self.e.actor(target)
            origin=self._minute();until=op["minute"]
            if type(until) is not int or not origin<until<=min(origin+MAX_HORIZON,10**12):
                raise Invalid("forecast outside horizon")
            if self.db.execute("SELECT 1 FROM fate_premonitions WHERE id=?",(id,)).fetchone():
                raise Invalid("premonition ID already exists")
            prediction,assumptions=self._forecast(target,origin,until,revision)
            self.db.execute("INSERT INTO fate_premonitions VALUES(?,?,?,?,?,?,?,?,?,'pending',NULL)",
                (id,owner,target,self.w.revision,origin,until,POLICY,encode(prediction),encode(assumptions)))
            self.w._touch(self.w.entity(owner),revision)
            return {"op":"fate.premonition","subjects":sorted({owner,target}),"before":None,"after":self._get(id)}
        if op["op"]=="fate.compare":
            if set(op)!={"op","id"}:raise Invalid("invalid premonition comparison")
            id=identifier(op["id"]);before=self._get(id)
            if before["status"]!="pending":raise Invalid("premonition already compared")
            now=self._minute()
            if now<before["target_minute"]:raise Invalid("premonition has not matured")
            observed=None
            if now==before["target_minute"]:
                row=self.db.execute("SELECT last_minute FROM npc_routines WHERE actor=?",(before["target"],)).fetchone()
                if row is None or row[0]!=now:raise Invalid("target routine has not reached observation minute")
                observed=self._snapshot(before["target"])
            status="unverified" if observed is None else "matched" if observed==before["prediction"] else "diverged"
            self.db.execute("UPDATE fate_premonitions SET status=?,observed=? WHERE id=?",
                            (status,encode(observed) if observed is not None else None,id))
            self.w._touch(self.w.entity(before["owner"]),revision)
            return {"op":"fate.compare","subjects":sorted({before["owner"],before["target"]}),
                    "before":before,"after":self._get(id)}
        raise Invalid("invalid Fate operation")

    def _get(self,id):
        row=self.db.execute("SELECT * FROM fate_premonitions WHERE id=?",(identifier(id),)).fetchone()
        if row is None:raise Invalid("unknown premonition")
        result=dict(row)
        for k in ("prediction","assumptions","observed"):
            if result[k] is not None:result[k]=json.loads(result[k])
        return result

    def list(self,owner,*,role,limit=64,offset=0):
        if role!="operator" or type(limit) is not int or not 1<=limit<=128 or type(offset) is not int or offset<0:
            raise Invalid("trusted Fate view required")
        with self.w.tx():
            self.e.actor(owner)
            rows=self.db.execute("""SELECT id FROM fate_premonitions WHERE owner=?
                ORDER BY origin_revision DESC,id LIMIT ? OFFSET ?""",(owner,limit,offset)).fetchall()
            return [self._get(r[0]) for r in rows]
