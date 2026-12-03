"""A single durable Mind stack; rank derives attention and freshness."""
import hashlib
import json
from .ontology import Invalid, identifier
from .embodiment import Embodiment

SCHEMA=(
    """CREATE TABLE mind_known_subjects(
        mind TEXT NOT NULL REFERENCES entities(id),
        subject TEXT NOT NULL REFERENCES entities(id),
        label TEXT NOT NULL, facts TEXT NOT NULL,
        PRIMARY KEY(mind,subject))""",
    """CREATE TABLE mind_thoughts(
        mind TEXT NOT NULL REFERENCES entities(id),
        subject TEXT NOT NULL REFERENCES entities(id),
        last_revision INTEGER NOT NULL,
        PRIMARY KEY(mind,subject),
        FOREIGN KEY(mind,subject) REFERENCES mind_known_subjects(mind,subject))""",
    "CREATE INDEX mind_thoughts_recent ON mind_thoughts(mind,last_revision DESC,subject)",
)
def install(db):
    for sql in SCHEMA:db.execute(sql)

def unify(db):
    # v13 compatibility migration: retain every known subject and all actual
    # recency. Never promote a never-recalled subject ahead of a recalled one.
    db.execute("""CREATE TABLE mind_stack(
        mind TEXT NOT NULL REFERENCES entities(id),
        subject TEXT NOT NULL REFERENCES entities(id),
        label TEXT NOT NULL, facts TEXT NOT NULL,
        position INTEGER NOT NULL, last_revision INTEGER,
        PRIMARY KEY(mind,subject), UNIQUE(mind,position))""")
    db.execute("""INSERT INTO mind_stack
        SELECT k.mind,k.subject,k.label,k.facts,
               ROW_NUMBER() OVER(PARTITION BY k.mind ORDER BY
                   CASE WHEN t.last_revision IS NULL THEN 0 ELSE 1 END,
                   t.last_revision,k.subject DESC),
               t.last_revision
        FROM mind_known_subjects k LEFT JOIN mind_thoughts t
        ON k.mind=t.mind AND k.subject=t.subject""")
    db.execute("DROP TABLE mind_thoughts")
    db.execute("DROP TABLE mind_known_subjects")

def ensure_self(db,mind):
    # The Mind's own stable identity is the subject of its self-image.
    # Nothing about personality, body or soul is inferred from ontology.
    bottom=db.execute("SELECT COALESCE(MIN(position),1)-1 FROM mind_stack WHERE mind=?",(mind,)).fetchone()[0]
    db.execute("INSERT OR IGNORE INTO mind_stack VALUES(?,?,?,?,?,NULL)",
               (mind,mind,"Yo",encode([]),bottom))

def seed_self(db):
    for row in db.execute("SELECT id FROM entities WHERE json_extract(body,'$.kind')='mind' ORDER BY id"):
        ensure_self(db,row[0])

def freshness_depth(intelligence):
    # Provisional policy: one position per effective Intelligence dot.
    # Even a Mind without a sheet retains its first (active) position.
    if type(intelligence) is not int or intelligence<0:
        raise Invalid("invalid Intelligence")
    return max(1,intelligence)

def encode(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)

def text(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 for c in value):
        raise Invalid("invalid known fact")
    return value.strip()

class Thoughts:
    def __init__(self,world):
        self.w=world;self.db=world.db;self.e=Embodiment(world)

    def _mind(self,actor,context):
        if not isinstance(context,dict) or set(context)!={"controller","principal","generation"}:
            raise Invalid("invalid thought authority")
        self.e.controlled_body(actor,**context)
        mind=self.e.actor(actor)["mind"]
        if mind is None:raise Invalid("Mind unavailable")
        return mind

    def _subject(self,mind,subject):
        row=self.db.execute("SELECT label,facts FROM mind_stack WHERE mind=? AND subject=?",
                            (mind,identifier(subject))).fetchone()
        if row is None:raise Invalid("subject not known")
        facts=json.loads(row["facts"])
        return {"subject":subject,"label":row["label"],"facts":facts,"text":" ".join(v["value"] for v in facts)}

    def known_locked(self,actor,context,subject):
        return self._subject(self._mind(actor,context),subject)

    def apply(self,op,revision):
        if not self.db.in_transaction:raise Invalid("thought transaction required")
        if op.get("op")=="mind.knowledge":
            if set(op)!={"op","mind","subject","label","facts"}:raise Invalid("invalid knowledge grant")
            mind=identifier(op["mind"]);subject=identifier(op["subject"])
            if self.w.entity(mind)["kind"]!="mind":raise Invalid("knowledge owner must be Mind")
            self.w.entity(subject)
            label=text(op["label"],80)
            if subject==mind and label!="Yo":raise Invalid("self subject must be Yo")
            raw=op["facts"]
            if not isinstance(raw,list) or not 1<=len(raw)<=6:raise Invalid("invalid known facts")
            facts=[]
            for item in raw:
                if not isinstance(item,dict) or set(item)!={"property","value"}:raise Invalid("invalid known fact")
                facts.append({"property":identifier(item["property"]),"value":text(item["value"],180)})
            if len({v["property"] for v in facts})!=len(facts) or len(" ".join(v["value"] for v in facts))>180:
                raise Invalid("known facts must fit a single note")
            try:before=self._subject(mind,subject)
            except Invalid:before=None
            bottom=self.db.execute("SELECT COALESCE(MIN(position),1)-1 FROM mind_stack WHERE mind=?",(mind,)).fetchone()[0]
            self.db.execute("""INSERT INTO mind_stack VALUES(?,?,?,?,?,NULL)
                ON CONFLICT(mind,subject) DO UPDATE SET label=excluded.label,facts=excluded.facts""",
                (mind,subject,label,encode(facts),bottom))
            return {"op":"mind.knowledge","subjects":[mind,subject],"before":before,"after":self._subject(mind,subject)}
        if set(op)!={"op","actor","context","subject"} or op["op"]!="mind.think":
            raise Invalid("invalid thought")
        mind=self._mind(op["actor"],op["context"]);subject=identifier(op["subject"])
        known=self._subject(mind,subject)
        previous=self.db.execute("SELECT last_revision FROM mind_stack WHERE mind=? AND subject=?",(mind,subject)).fetchone()
        top=self.db.execute("SELECT COALESCE(MAX(position),0)+1 FROM mind_stack WHERE mind=?",(mind,)).fetchone()[0]
        self.db.execute("UPDATE mind_stack SET position=?,last_revision=? WHERE mind=? AND subject=?",
                        (top,revision,mind,subject))
        return {"op":"mind.think","subjects":[op["actor"],mind,subject],"before":previous[0] if previous else None,
                "after":revision,"thought":known}

    def active_locked(self,actor,context):
        mind=self._mind(actor,context)
        row=self.db.execute("SELECT subject FROM mind_stack WHERE mind=? ORDER BY position DESC LIMIT 1",(mind,)).fetchone()
        return row[0] if row else None

    def record_locked(self,request,actor,context,base,subject):
        identifier(request)
        self._mind(actor,context)
        op={"op":"mind.think","actor":actor,"context":context,"subject":subject}
        key="thought."+hashlib.sha256((actor+"\0"+request).encode()).hexdigest()
        fp=hashlib.sha256(encode({"actor":actor,"base":base,"ops":[op]}).encode()).hexdigest()
        result=self.w._commit_locked(key,actor,base,[op],fp)
        event=self.db.execute("SELECT changes FROM events WHERE revision=? AND request_id=? AND actor=?",
                              (result["revision"],key,actor)).fetchone()
        if event is None:raise Invalid("thought receipt missing")
        change=json.loads(event[0])
        if len(change)!=1 or change[0]["op"]!="mind.think":raise Invalid("thought receipt invalid")
        return {"revision":result["revision"],"thought":change[0]["thought"]}

    def _depth(self,actor):
        from .genesis import Genesis,effective_dots
        sheet=Genesis(self.w).sheet(actor)
        return freshness_depth(effective_dots(sheet["attributes"]["intelligence"],scale=sheet["scale"]) if sheet else 0)

    def _ranked(self,mind,depth,limit,offset):
        rows=self.db.execute("""SELECT subject,label,last_revision FROM mind_stack
            WHERE mind=? ORDER BY position DESC LIMIT ? OFFSET ?""",(mind,limit,offset)).fetchall()
        return [{"subject":row["subject"],"label":row["label"],"last_revision":row["last_revision"],
                 "rank":offset+i+1,"active":offset+i==0,"fresh":offset+i<depth}
                for i,row in enumerate(rows)]

    def stack(self,actor,*,context,role,limit=64,offset=0):
        if role!="adapter" or type(limit) is not int or not 1<=limit<=128 or type(offset) is not int or offset<0:
            raise Invalid("invalid Mind view")
        with self.w.tx():
            mind=self._mind(actor,context)
            depth=self._depth(actor)
            return {"mind":mind,"fresh_depth":depth,"entries":self._ranked(mind,depth,limit,offset)}

    def recent(self,actor,*,context,role,limit=64):
        # Compatibility name: the ordered stack contains all known subjects.
        return self.stack(actor,context=context,role=role,limit=limit)["entries"]

    def knows(self,actor,subject,*,context,role):
        if role!="adapter":raise Invalid("invalid Mind view")
        with self.w.tx():
            mind=self._mind(actor,context)
            return self.db.execute("SELECT 1 FROM mind_stack WHERE mind=? AND subject=?",
                                   (mind,identifier(subject))).fetchone() is not None
