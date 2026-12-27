"""P1 controlled-language interpreter and read-only, deterministic Imago planner.

Classification is provisional design metadata. No model, random roll, code
generation or commit is performed here. Only exact, bounded grammar is accepted.
"""
from dataclasses import asdict, dataclass
import re
from .ontology import Classification, Invalid, FIELDS, DERIVED, identifier, property_value, validate_property
from .world import encode
from .representation import crack_plan
from .dependencies import annotate

NUMBER = r"(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,6})?"
TOKEN = r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}"

@dataclass(frozen=True)
class Factors:
    primary: str = "potency"
    potency: str = "explicit_or_unspecified"
    duration: str = "instantaneous"
    scale: int = 1
    range: str = "unspecified"
    casting_time: str = "instant"
    # Instantaneous operation is not temporary state; no expiration simulated.

@dataclass(frozen=True)
class Imago:
    intent: str
    classification: Classification
    subject: str
    capability: str
    arguments: dict
    factors: Factors
    expected_world_revision: int
    schema_version: int = 1

    def as_dict(self):
        result = asdict(self)
        result["classification"]["rank"] = self.classification.rank
        return result

class Unresolved(Invalid):
    def __init__(self, reason, candidates=()):
        super().__init__(reason)
        self.candidates = list(candidates)

def resolve(world, phrase, kinds=None):
    term = phrase.strip().casefold()
    if term.startswith("the "):
        term = term[4:].strip()
    candidates=world.candidates(term,kinds)
    if len(candidates)!=1:
        raise Unresolved("ambiguous subject" if candidates else "unknown subject",candidates[:64])
    return candidates[0]

def classify(world, text):
    if not isinstance(text,str) or not 1 <= len(text) <= 512 or any(ord(c)<32 for c in text):
        raise Invalid("invalid intention")
    intent = text.strip()
    def make(practice, arcanum, subject, capability, args, *, potency="explicit_or_unspecified"):
        return Imago(intent, Classification(practice,arcanum),subject,capability,args,
                     Factors(potency=potency),world.revision)
    if m := re.fullmatch(r"inspect (.+?) (?:property )?([a-z]+)\.([a-z_]+)",intent,re.I):
        a,p = m[2].lower(),m[3].lower()
        if a not in FIELDS or p not in FIELDS[a]:
            raise Invalid("unknown semantic property")
        return make("knowing",a,resolve(world,m[1]),"query_property",{"arcanum":a,"property":p})
    if m := re.fullmatch(r"(?:show )?history of (.+)",intent,re.I):
        return make("knowing","time",resolve(world,m[1]),"query_history",{})
    if m := re.fullmatch(r"(reduce|increase) (?:the )?(integrity|fracture resistance|hinge resistance) of (.+?) to ("+NUMBER+r")",intent,re.I):
        prop=m[2].lower().replace(" ","_")
        # The direction is an intended effect, not permission to reverse it.
        practice="fraying" if m[1].lower()=="reduce" else "perfecting"
        return make(practice,"matter",resolve(world,m[3]),"directed_scalar",
                    {"property":prop,"direction":m[1].lower(),"value":float(m[4])},potency="explicit")
    if m := re.fullmatch(r"make (.+?) brittle(?: enough to break by hand)?",intent,re.I):
        return make("weaving","matter",resolve(world,m[1]),"brittleness_threshold",{"constraint":"breakable_by_hand" if intent.lower().endswith("by hand") else "brittle"},potency="sufficient")
    if m := re.fullmatch(r"crack (.+)",intent,re.I):
        return make("fraying","matter",resolve(world,m[1]),"crack_material",{},potency="sufficient")
    if m := re.fullmatch(r"make (.+?) lead to (.+)",intent,re.I):
        return make("weaving","space",resolve(world,m[1],{"door","iris"}),"redirect",
                    {"destination":resolve(world,m[2],{"area"})})
    if m := re.fullmatch(r"(?:apply an impulse to|throw) (.+?)(?: off (?:its|the) hinges)?",intent,re.I):
        return make("ruling","forces",resolve(world,m[1]),"impulse_simulation",{},potency="sufficient")
    if m := re.fullmatch(r"create ("+TOKEN+r") from ("+TOKEN+r")",intent,re.I):
        # New entity ID, not a resolved existing target. Pattern names are exact.
        return make("making","matter",identifier(m[1]),"instantiate_pattern",{"pattern":identifier(m[2])})
    raise Unresolved("unsupported wording or unspecified mechanism")

CAPABILITIES = {
    "query_property": ("knowing","read"),
    "query_history": ("knowing","read"),
    "directed_scalar": ("fraying/perfecting","property"),
    "redirect": ("weaving","relationship"),
    "instantiate_pattern": ("making","entity"),
    "brittleness_threshold": ("weaving","gap"),
    "crack_material": ("fraying","property+representation"),
    "impulse_simulation": ("ruling","gap"),
}

def _result(imago,status,**kwargs):
    return {"status":status,"imago":imago.as_dict(),"operations":[],
            "postconditions":[],"preserve":[],"capability_gaps":[],**kwargs}

def _plan(world, i, library=None):
    return annotate(world.db,_plan_core(world,i,library))

def _plan_core(world, i, library=None):
    if i.classification.rank>5:
        return _result(i,"rejected",reason="Imperial authority required; ordinary planner cannot execute Imperial Imagos")
    e=world.entity(i.subject) if i.capability!="instantiate_pattern" else None
    def gap(*missing):
        return _result(i,"capability_gap",capability_gaps=list(missing))
    if i.capability=="query_property":
        a,p=i.arguments["arcanum"],i.arguments["property"]
        return _result(i,"read_only",result=e["aspects"][a]["properties"].get(p,property_value("unknown")))
    if i.capability=="query_history":
        return _result(i,"read_only",result=world.history(i.subject))
    if i.capability=="brittleness_threshold":
        return gap("matter.fracture_threshold_model","interaction.break_by_hand")
    if i.capability=="crack_material":
        return _result(i,**crack_plan(e,library))
    if i.capability=="impulse_simulation":
        return gap("forces.impulse_integration","matter.constraint_failure","space.motion_and_collision")
    if i.capability=="directed_scalar":
        p=i.arguments["property"]; value=i.arguments["value"]; direction=i.arguments["direction"]
        old=e["aspects"]["matter"]["properties"][p]
        if old["state"]!="known":
            return gap("matter.known_baseline."+p)
        if p=="integrity" and not 0<=value<=1:
            return _result(i,"rejected",reason="fixture integrity is normalized to [0,1]")
        if (direction=="reduce" and value>old["value"]) or (direction=="increase" and value<old["value"]):
            return _result(i,"rejected",reason="value contradicts requested direction")
        extra = {}
        if p == "integrity" and direction == "reduce":
            from .fraying import plan
            delta = plan(world.db, i)
            value = delta["after_units"] / 1_000_000
            extra["fraying"] = delta
        prop=property_value("known",value,"imago.proposal")
        validate_property("matter",p,prop)
        ops=[] if value==old["value"] else [{"op":"set","id":i.subject,"arcanum":"matter","property":p,"value":prop}]
        return _result(i,"planned" if ops else "already_satisfied",operations=ops, **extra,
                       postconditions=[{"entity":i.subject,"property":"matter."+p,"equals":value}],
                       preserve=["all other semantic properties and relationships except derived Time metadata"],
                       manifestation={"status":"not_integrated","requires":"semantic_projection"})
    if i.capability=="redirect":
        kind="iris_destination" if e["kind"]=="iris" else "destination"
        target=i.arguments["destination"]
        current=[r for r in world.relations(i.subject) if r["source"]==i.subject and r["kind"]==kind]
        if len(current)>1:
            return _result(i,"rejected",reason="inconsistent destination graph")
        ops=[]
        if not current or current[0]["target"]!=target:
            if current:
                ops.append({"op":"unlink",**current[0]})
            ops.append({"op":"link","source":i.subject,"kind":kind,"target":target})
        return _result(i,"planned" if ops else "already_satisfied",operations=ops,
                       postconditions=[{"source":i.subject,"relation":kind,"target":target}],
                       preserve=["geometry","material","traversability","all unrelated relations"],
                       manifestation={"status":"not_integrated","requires":"spatial_projection"})
    if i.capability=="instantiate_pattern":
        if any(e["id"]==i.subject for e in world.entities()):
            return _result(i,"rejected",reason="entity ID exists")
        if library is None:
            return gap("supernal_library.pattern_lookup")
        try:
            op=library.instantiate(i.arguments["pattern"],i.subject)
        except Invalid:
            return gap("supernal_library.pattern:"+i.arguments["pattern"])
        if op["kind"].casefold()=="soul":
            return _result(i,"rejected",reason="souls cannot be created by magic")
        return _result(i,"planned",operations=[op],
                       postconditions=[{"entity":i.subject,"pattern":i.arguments["pattern"]}],
                       preserve=["all existing entities and their histories"],
                       manifestation={"status":"not_integrated","requires":"representation_lookup_and_projection"})
    raise Invalid("unsupported capability")

def propose(world,text,library=None):
    # Read a consistent world snapshot. Only the trusted deterministic parser
    # constructs executable plans; arbitrary model-supplied IR is not accepted.
    world.db.execute("BEGIN")
    try:
        try:
            i=classify(world,text)
            result=_plan(world,i,library)
        except Unresolved as exc:
            result={"status":"clarify","reason":str(exc),"candidates":exc.candidates,"operations":[]}
        except Invalid as exc:
            result={"status":"rejected","reason":str(exc),"operations":[]}
        result["expected_world_revision"]=world.revision
        result["committed"]=False
        return result
    finally:
        world.db.rollback()
