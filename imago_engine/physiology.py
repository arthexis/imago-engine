"""Life pressure and explicit simulation time; no real-world medical model."""
from .ontology import Invalid, identifier, property_value
from .thoughts import Thoughts

NEEDS={"hunger":("concept.food","Food"),"thirst":("concept.water","Water"),"fatigue":("concept.sleep","Sleep")}
THRESHOLD=70
RECOVERY=40

def install(db):
    db.execute("CREATE TABLE simulation_clock(singleton INTEGER PRIMARY KEY CHECK(singleton=1),minute INTEGER NOT NULL)")
    db.execute("INSERT INTO simulation_clock VALUES(1,0)")
    db.execute("""CREATE TABLE life_pressure(body TEXT PRIMARY KEY REFERENCES entities(id),last_minute INTEGER NOT NULL)""")

class Physiology:
    def __init__(self,w):self.w=w;self.db=w.db;self.thoughts=Thoughts(w)

    def advance(self,op,revision):
        if set(op)!={"op","minute"}:raise Invalid("invalid simulation clock")
        minute=op["minute"];old=self.db.execute("SELECT minute FROM simulation_clock").fetchone()[0]
        if type(minute) is not int or not old<minute<=10**12:raise Invalid("simulation minute must advance")
        self.db.execute("UPDATE simulation_clock SET minute=?",(minute,))
        changes=self.thoughts.expire_locked(minute)
        subjects=sorted({s for change in changes for s in change["subjects"]})
        return {"op":"time.advance","subjects":subjects,"before":old,"after":minute,"effects":changes}

    def tick(self,op,revision):
        return self.apply_needs(op,revision,scheduled=True)

    def apply_needs(self,op,revision,*,scheduled):
        if set(op)!={"op","body","minute","needs"}:raise Invalid("invalid physiology tick")
        body=identifier(op["body"]);entity=self.w.entity(body)
        if entity["kind"]!="body":raise Invalid("Life requires creature body")
        life=entity["aspects"]["life"]["properties"]
        alive=life.get("alive",{})
        if alive.get("state")!="known" or alive.get("value") is not True:raise Invalid("living body required")
        minute=op["minute"];clock=self.db.execute("SELECT minute FROM simulation_clock").fetchone()[0]
        if type(minute) is not int or not 0<=minute<=clock:raise Invalid("physiology time outside simulation")
        last=self.db.execute("SELECT last_minute FROM life_pressure WHERE body=?",(body,)).fetchone()
        if scheduled and last and minute<=last[0]:raise Invalid("stale physiology tick")
        needs=op["needs"]
        if not isinstance(needs,dict) or not needs or not set(needs)<=set(NEEDS)|{"diseases"}:raise Invalid("invalid Life needs")
        changes=[];subjects={body}
        row=self.db.execute("SELECT mind FROM embodiment_actors WHERE body=?",(body,)).fetchone()
        mind=row[0] if row else None
        for key,value in needs.items():
            if key=="diseases":
                if not isinstance(value,list) or len(value)>128:raise Invalid("invalid disease references")
                for disease in value:self.w.entity(identifier(disease))
                if len(set(value))!=len(value):raise Invalid("duplicate disease")
            elif type(value) is not int or not 0<=value<=100:raise Invalid("need must be 0..100")
        for key,value in sorted(needs.items(),key=lambda kv:(-1 if kv[0]=="diseases" else kv[1],kv[0])):
            previous=life.get(key,property_value("unknown"))
            current=property_value("known",value,"life.pressure.v1")
            life[key]=current
            changes.append({"op":"life.need","subjects":[body],"property":key,"before":previous,"after":current})
            if not mind or key not in NEEDS:continue
            subject,label=NEEDS[key];source="life."+key
            held=self.db.execute("SELECT 1 FROM mind_influences WHERE mind=? AND subject=? AND source=?",(mind,subject,source)).fetchone()
            if value>=THRESHOLD and not held:
                if not self.db.execute("SELECT 1 FROM entities WHERE id=?",(subject,)).fetchone():continue
                effect=self.thoughts.apply({"op":"mind.influence","mind":mind,"subject":subject,
                    "source":source,"label":label,"facts":[],"expires_minute":None},revision)
            elif value<=RECOVERY and held:
                effect=self.thoughts._release(mind,subject,source,"life.recovered")
            else:effect=None
            if effect:changes.append(effect);subjects.update(effect["subjects"])
        self.w._touch(entity,revision)
        if scheduled:self.db.execute("INSERT INTO life_pressure VALUES(?,?) ON CONFLICT(body) DO UPDATE SET last_minute=excluded.last_minute",(body,minute))
        return {"op":"life.tick","subjects":sorted(subjects),"minute":minute,"effects":changes}
