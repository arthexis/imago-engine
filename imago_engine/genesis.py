"""Headless character Genesis. Deterministic interview adapter and reviewed policy.

Descriptions are data, not executable instructions. The operator is trusted;
principal identifiers are bindings, not authentication credentials.
"""
import hashlib
import json
import re
from .ontology import Invalid,identifier,property_value,ARCANA
from .embodiment import Embodiment,HUMAN
from .geometry import Geometry,vector
from .traversal import Traversal

POLICY="sleeper.start.v1"
INTERPRETER="keyword.fixture.v1"
SCALE=100
ATTRIBUTES={
    "mental":("intelligence","wits","resolve"),
    "physical":("strength","dexterity","stamina"),
    "social":("presence","manipulation","composure"),
}
SKILLS={
    "mental":("academics","computer","crafts","investigation","medicine","occult","politics","science"),
    "physical":("athletics","brawl","drive","firearms","larceny","stealth","survival","weaponry"),
    "social":("animal_ken","empathy","expression","intimidation","persuasion","socialize","streetwise","subterfuge"),
}
# Independent candidate policy, not final tabletop compatibility.
POLICIES={POLICY:{"attribute_pool":(5,4,3),"skill_pool":(11,7,4),"scale":SCALE,
                  "attribute_min":1,"attribute_max":4,"skill_max":4}}
# Fixed cue IDs and bounded effects. Context-only lenses do not grant points,
# relationships, inventory, magic or executable behavior.
CUES={
    "strong":("life",("strength","strength","strength","stamina"),("athletics",),r"\b(strong|strength|weightlift(?:er|ing))\b"),
    "agile":("life",("dexterity",),("athletics",),r"\b(agile|nimble|gymnast)\b"),
    "enduring":("life",("stamina",),("survival",),r"\b(endurance|resilient|runner)\b"),
    "studious":("mind",("intelligence","resolve"),("academics","science"),r"\b(studious|scholar|scientist|researcher)\b"),
    "observant":("mind",("wits",),("investigation",),r"\b(observant|detective|perceptive)\b"),
    "sociable":("mind",("presence","composure"),("socialize","empathy"),r"\b(sociable|outgoing|friendly)\b"),
    "loss_context":("death",(),(),r"\b(loss|grief|bereavement)\b"),
    "commitment":("fate",(),(),r"\b(promise|commitment|duty|vow)\b"),
    "athletic":("forces",("dexterity","stamina"),("athletics",),r"\b(athletic|sports|swimmer|running)\b"),
    "driver":("forces",("wits","dexterity"),("drive",),r"\b(driver|driving|drives)\b"),
    "craftsperson":("matter",("dexterity","intelligence"),("crafts",),r"\b(carpenter|mechanic|artisan|crafts)\b"),
    "technician":("matter",("intelligence",),("computer","crafts"),r"\b(programmer|developer|technician|software)\b"),
    "home_context":("space",(),(),r"\b(home|apartment|neighborhood|neighbourhood)\b"),
    "adult_history":("time",(),(),r"\b(adult|years|career|grew up)\b"),
    "values_context":("spirit",(),(),r"\b(values|community|tradition|kindness)\b"),
    "meaning_context":("prime",(),(),r"\b(meaning|purpose|belief|hope)\b"),
}
QUESTIONS={
    "life":"How would you describe the character's ordinary physical abilities?",
    "mind":"How do they think, learn and interact with people?",
    "death":"Optional: has fictional loss or mortality shaped their story?",
    "fate":"What commitments or aspirations matter to them?",
    "forces":"What activities or practical physical skills do they use?",
    "matter":"What crafts, technology or material circumstances describe them?",
    "space":"What places or home are important to them?",
    "time":"What ordinary adult history or life stage do they have?",
    "spirit":"What fictional values or communities matter to them?",
    "prime":"What gives their life meaning or purpose?",
}
SCHEMA=(
    """CREATE TABLE character_sheets(
        actor TEXT PRIMARY KEY REFERENCES embodiment_actors(actor),
        policy TEXT NOT NULL, body TEXT NOT NULL)""",
    """CREATE TABLE character_profiles(
        actor TEXT PRIMARY KEY REFERENCES embodiment_actors(actor),
        display_name TEXT NOT NULL, provenance TEXT NOT NULL)""",
    """CREATE TABLE genesis_previews(
        id TEXT PRIMARY KEY, principal TEXT NOT NULL, body TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('pending','cancelled','committed')),
        committed_revision INTEGER REFERENCES events(revision))""",
    "CREATE INDEX genesis_preview_principal ON genesis_previews(principal,state,id)",
)
def install(db):
    for sql in SCHEMA:db.execute(sql)
def encode(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
def digest(v):return hashlib.sha256(encode(v).encode()).hexdigest()
def text(value,maxlen):
    if not isinstance(value,str) or not value.strip() or len(value)>maxlen or any(ord(c)<32 and c not in "\n\t" for c in value):
        raise Invalid("invalid description")
    return value.strip()
def ordinary_description(description):
    description=text(description,4096)
    # A conservative prototype, not a general semantic classifier. Unsupported
    # prose never grants any property. Normal human confirmation remains explicit.
    if re.search(r"\b(vampire|werewolf|dragon|elf|demon|immortal|superhuman|awakened|archmaster|godlike|teleport(?:ation)?|spellcasting|superpowers?)\b",description,re.I):
        raise Invalid("ordinary adult human required; exotic or supernatural description unsupported")
    return description
def analyze(description,answers=None):
    description=ordinary_description(description)
    if answers is None:answers={}
    if not isinstance(answers,dict) or any(k not in ARCANA for k in answers):raise Invalid("unknown interview lens")
    extracted={a:[] for a in ARCANA}
    for cue,(lens,_,__,pattern) in CUES.items():
        if re.search(pattern,description,re.I):extracted[lens].append(cue)
    evidence={};defaults=[];missing=[]
    for lens in ARCANA:
        if lens in answers:
            answer=answers[lens]
            if answer=="skip":defaults.append(lens);continue
            if (not isinstance(answer,list) or not 1<=len(answer)<=4 or any(not isinstance(c,str) or c not in CUES or CUES[c][0]!=lens for c in answer)):
                raise Invalid("invalid reviewed interview answer")
            evidence[lens]=sorted(set(answer))
        elif extracted[lens]:evidence[lens]=sorted(extracted[lens])
        else:missing.append(lens)
    return {"interpreter":INTERPRETER,"evidence":evidence,"defaults":defaults,
            "questions":[{"lens":a,"prompt":QUESTIONS[a],"choices":[k for k,v in CUES.items() if v[0]==a],"may_skip":True} for a in missing]}
def _scores(evidence,groups,index):
    result={k:0 for group in groups.values() for k in group}
    for cues in evidence.values():
        for cue in cues:
            for trait in CUES[cue][index]:result[trait]+=1
    return result
def _allocate(groups,points,scores,minimum,maximum):
    # Equal total points, priority order selected by evidence, deterministic tie
    # breaking. Round robin among equal weights rather than filling one stat.
    order=sorted(groups,key=lambda g:(-sum(scores[k] for k in groups[g]),g))
    result={k:minimum for group in groups.values() for k in group}
    for group,budget in zip(order,points):
        for _ in range(budget):
            eligible=[k for k in groups[group] if result[k]<maximum]
            if not eligible:raise Invalid("allocation policy cannot satisfy budget")
            k=min(eligible,key=lambda k:(-FractionScore(scores[k],result[k]-minimum),result[k],k))
            result[k]+=1
    return {k:v*SCALE for k,v in result.items()}
def FractionScore(score,allocated):
    # Integer score attenuation; no float ties. Maximum cue count is bounded.
    return (score*1000)//(1+allocated)
def validate_sheet(sheet):
    if not isinstance(sheet,dict) or set(sheet)!={"policy","attributes","skills","scale","awakening"} or sheet["policy"] not in POLICIES:
        raise Invalid("invalid character sheet policy")
    p=POLICIES[sheet["policy"]]
    if type(sheet["scale"]) is not int or sheet["scale"]!=p["scale"] or sheet["awakening"]!="sleeper":
        raise Invalid("invalid initial sheet scale or supernatural status")
    for key,groups,minimum,maximum,budgets in (
        ("attributes",ATTRIBUTES,p["attribute_min"],p["attribute_max"],p["attribute_pool"]),
        ("skills",SKILLS,0,p["skill_max"],p["skill_pool"])):
        values=sheet[key]
        if not isinstance(values,dict) or set(values)!={v for group in groups.values() for v in group}:raise Invalid("incomplete trait vocabulary")
        if any(type(v) is not int or v%p["scale"] or not minimum*p["scale"]<=v<=maximum*p["scale"] for v in values.values()):
            raise Invalid("initial traits require bounded whole dots")
        totals=[sum(values[v]//p["scale"]-minimum for v in group) for group in groups.values()]
        if sorted(totals)!=sorted(budgets):raise Invalid("initial trait budgets violated")
    return sheet
def generate(evidence):
    if not isinstance(evidence,dict) or any(k not in ARCANA or not isinstance(v,list) or not v or len(v)>4 or len(set(v))!=len(v) or any(c not in CUES or CUES[c][0]!=k for c in v) for k,v in evidence.items()):
        raise Invalid("invalid evidence")
    p=POLICIES[POLICY]
    return validate_sheet({"policy":POLICY,"scale":SCALE,"awakening":"sleeper",
        "attributes":_allocate(ATTRIBUTES,p["attribute_pool"],_scores(evidence,ATTRIBUTES,1),p["attribute_min"],p["attribute_max"]),
        "skills":_allocate(SKILLS,p["skill_pool"],_scores(evidence,SKILLS,2),0,p["skill_max"])})
def effective_dots(value,*,scale=SCALE):
    if type(value) is not int or not 0<=value<=100000 or type(scale) is not int or scale<=0:raise Invalid("invalid trait value")
    return value//scale

class Genesis:
    def __init__(self,world):self.w=world;self.db=world.db
    def sheet(self,actor):
        Embodiment(self.w)._row(actor)
        r=self.db.execute("SELECT body FROM character_sheets WHERE actor=?",(actor,)).fetchone()
        return validate_sheet(json.loads(r[0])) if r else None
    def profile(self,actor):
        Embodiment(self.w)._row(actor)
        row=self.db.execute("SELECT display_name,provenance FROM character_profiles WHERE actor=?",(actor,)).fetchone()
        return dict(row) if row else None
    def apply(self,op,revision):
        if not self.db.in_transaction or op.get("op")!="genesis.sheet" or set(op) not in ({"op","actor","sheet"},{"op","actor","sheet","display_name"}):
            raise Invalid("invalid initial sheet operation")
        actor=identifier(op["actor"]);a=Embodiment(self.w).actor(actor)
        sheet=validate_sheet(op["sheet"])
        if self.sheet(actor) is not None:raise Invalid("initial sheet already assigned; no rebalance")
        if a["species"]!="human" or a["autonomy"]!="volitional":raise Invalid("ordinary human character required")
        self.db.execute("INSERT INTO character_sheets VALUES(?,?,?)",(actor,sheet["policy"],encode(sheet)))
        profile=None
        if "display_name" in op:
            name=text(op["display_name"],80)
            if any(ord(c)<32 for c in name):raise Invalid("invalid display name")
            from .patterns import ensure
            ensure(self.db, actor, "space")
            self.db.execute("INSERT INTO character_profiles VALUES(?,?,?)",(actor,name,"genesis.v1"))
            profile={"display_name":name,"provenance":"genesis.v1"}
        self.w._touch(self.w.entity(actor),revision)
        return {"op":"genesis.sheet","subjects":[actor],"before":None,"after":sheet,**({"profile":profile} if profile else {})}
    def preview(self,description,*,answers,principal,actor,frame,position,controller,name,normal_human,role):
        if role!="operator":raise Invalid("trusted Genesis adapter required")
        principal,actor,frame,controller=map(identifier,(principal,actor,frame,controller))
        # Generated body/Mind/soul IDs are derived from actor ID, not names or prose.
        for suffix in (".body",".mind",".soul",".npc"):identifier(actor+suffix)
        if normal_human is not True:raise Invalid("explicit normal adult human confirmation required")
        name=text(name,80)
        if any(ord(c)<32 for c in name):raise Invalid("invalid display name")
        interview=analyze(description,answers)
        if interview["questions"]:return {"status":"interview","interview":interview,"committed":False}
        vector(position)
        sheet=generate(interview["evidence"])
        with self.w.tx():
            self._available(actor,principal,controller)
            Geometry(self.w).frame(frame)
            self._check_spawn(frame,position,actor+".body")
            body={"version":1,"base":self.w.revision,"principal":principal,"actor":actor,"controller":controller,
                  "frame":frame,"position":position,"display_name":name,"interview":interview,"sheet":sheet,
                  "human_pattern":HUMAN,"normal_human":True,"initialization":"natural_adult_history",
                  "body_dimensions":[.6,.6,1.75],"size_scaled":500}
            # No raw descriptions or private biographical details stored.
            id=digest(body)
            self.db.execute("INSERT OR IGNORE INTO genesis_previews VALUES(?,?,?,'pending',NULL)",(id,principal,encode(body)))
            row=self.db.execute("SELECT state,body FROM genesis_previews WHERE id=?",(id,)).fetchone()
            if row["state"]!="pending" or row["body"]!=encode(body):raise Invalid("preview unavailable; use revised input")
            # One current pending proposal per principal; revisions invalidate older approvals.
            self.db.execute("UPDATE genesis_previews SET state='cancelled' WHERE principal=? AND state='pending' AND id<>?",(principal,id))
            return {"status":"preview","preview_id":id,"proposal":body,"committed":False}
    def _available(self,actor,principal,controller):
        for id in (actor,actor+".body",actor+".mind",actor+".soul"):
            if self.db.execute("SELECT 1 FROM entities WHERE id=?",(id,)).fetchone():raise Invalid("Genesis identity already exists")
        if self.db.execute("SELECT 1 FROM embodiment_controllers WHERE id IN (?,?) OR principal=?",(controller,actor+".npc",principal)).fetchone() or controller==actor+".npc":
            raise Invalid("controller or principal already used")
    def _check_spawn(self,frame,position,body):
        p=vector(position);d=vector([.6,.6,1.75])
        from .geometry import add
        Traversal(self.w)._clear(frame,"physical",(p,add(p,d)),body)
    def _preview_row(self,id,principal,role):
        if role!="operator":raise Invalid("trusted Genesis adapter required")
        identifier(principal)
        if not isinstance(id,str) or not re.fullmatch(r"[0-9a-f]{64}",id):raise Invalid("invalid Genesis preview")
        row=self.db.execute("SELECT * FROM genesis_previews WHERE id=? AND principal=?",(id,principal)).fetchone()
        if row is None:raise Invalid("unknown Genesis preview")
        body=json.loads(row["body"])
        if digest(body)!=id or body["principal"]!=principal:raise Invalid("preview integrity failure")
        return row,body
    def cancel(self,id,*,principal,role):
        with self.w.tx():
            row,_=self._preview_row(id,principal,role)
            if row["state"]=="committed":raise Invalid("committed Genesis cannot be cancelled")
            self.db.execute("UPDATE genesis_previews SET state='cancelled' WHERE id=?",(id,))
            return {"status":"cancelled","committed":False}
    def confirm(self,id,*,principal,role):
        with self.w.tx():
            row,p=self._preview_row(id,principal,role)
            actor=p["actor"];request="genesis."+id
            if row["state"]=="committed":
                event=self.db.execute("SELECT actor,request_id FROM events WHERE revision=?",(row["committed_revision"],)).fetchone()
                if not event or (event["actor"],event["request_id"])!=(principal,request):raise Invalid("Genesis receipt integrity failure")
                return {"status":"committed","actor":actor,"revision":row["committed_revision"],"duplicate":True}
            if row["state"]!="pending" or p["version"]!=1 or p["base"]!=self.w.revision:
                raise Invalid("cancelled or stale Genesis preview")
            if p["human_pattern"]!=HUMAN or p["normal_human"] is not True or p["initialization"]!="natural_adult_history" or p["body_dimensions"]!=[.6,.6,1.75] or p["size_scaled"]!=500:
                raise Invalid("Genesis policy mismatch")
            sheet=validate_sheet(p["sheet"])
            if generate(p["interview"]["evidence"])!=sheet:raise Invalid("allocation changed; preview again")
            self._available(actor,principal,p["controller"])
            self._check_spawn(p["frame"],p["position"],actor+".body")
            body,mind,soul=actor+".body",actor+".mind",actor+".soul"
            ops=[
                {"op":"create","id":actor,"kind":"actor"},
                {"op":"create","id":body,"kind":"body","pattern":HUMAN,"properties":{"life":{
                    "alive":property_value("known",True,"genesis.v1"),"organic_origin":property_value("known","human","genesis.v1")}}},
                {"op":"create","id":mind,"kind":"mind","properties":{"mind":{"sentient":property_value("known",True,"genesis.v1")}}},
                {"op":"geometry.place","id":body,"frame":p["frame"],"plane":"physical","layer":"inhabitants",
                 "position":p["position"],"dimensions":p["body_dimensions"],"yaw":0,"size_scaled":p["size_scaled"],"solid":True,"provenance":"genesis.v1"},
                {"op":"embodiment.bind","actor":actor,"body":body,"mind":mind,"controller":actor+".npc","selectable":True},
                {"op":"embodiment.recognize_soul","actor":actor,"soul":soul,"origin":"natural_development","provenance":"approved fictional adult natural history; Genesis v1"},
                {"op":"genesis.sheet","actor":actor,"sheet":sheet,"display_name":p["display_name"]},
                {"op":"embodiment.claim","actor":actor,"controller":p["controller"],"principal":principal,"generation":1},
            ]
            if self.db.execute("SELECT 1 FROM events WHERE request_id=?",(request,)).fetchone():raise Invalid("Genesis request already occupied")
            receipt=self.w._commit_locked(request,principal,p["base"],ops,digest({"actor":principal,"base":p["base"],"ops":ops}))
            self.db.execute("UPDATE genesis_previews SET state='committed',committed_revision=? WHERE id=?",(receipt["revision"],id))
            return {"status":"committed","actor":actor,"revision":receipt["revision"],"duplicate":False}
