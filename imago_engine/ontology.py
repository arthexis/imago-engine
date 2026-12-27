"""Versioned semantic vocabulary; ranks are descriptive, not permission gates."""
from dataclasses import dataclass
from copy import deepcopy
import math
import re

ARCANA = ("death", "fate", "forces", "life", "matter", "mind", "prime", "space", "spirit", "time")
LESSER_PRACTICES = {
    "compelling": 1, "knowing": 1, "unveiling": 1,
    "ruling": 2, "shielding": 2, "veiling": 2,
    "fraying": 3, "perfecting": 3, "weaving": 3,
    "patterning": 4, "unraveling": 4,
    "making": 5, "unmaking": 5,
}
IMPERIAL_PRACTICES = {"dynamics":6,"entities":7,"excision":7,"dominions":8,"transfiguration":9}
PRACTICES = {**LESSER_PRACTICES,**IMPERIAL_PRACTICES}
STATES = frozenset(("known", "unknown", "inactive", "not_applicable", "not_simulated"))
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}")

class Invalid(ValueError):
    pass

def identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise Invalid("invalid identifier")
    return value

def number(x):
    return type(x) in (int, float) and abs(x) <= 1e15 and math.isfinite(x)

def nonnegative(x):
    return number(x) and x >= 0

def vector(x):
    return isinstance(x, list) and len(x) == 3 and all(number(v) for v in x)

def dimensions(x):
    return vector(x) and all(v > 0 for v in x)

def string(x):
    return isinstance(x, str) and 0 < len(x) <= 256

def boolean(x):
    return type(x) is bool

def refs(x):
    return isinstance(x, list) and len(x) <= 128 and all(isinstance(v,str) and ID.fullmatch(v) for v in x)

# Units and coordinate convention are engine-local until the simulation is defined.
# No property is deemed simulated merely because it has a value.
def resonance(value):
    """Legacy public quality or a bounded frame-local Spirit field."""
    if string(value):
        return True
    if (not isinstance(value, dict) or set(value) != {"version", "public_base", "zones"}
            or value["version"] != "resonance.v1" or not string(value["public_base"])
            or not isinstance(value["zones"], list) or len(value["zones"]) > 32):
        return False
    seen = set()
    for zone in value["zones"]:
        if not isinstance(zone, dict) or set(zone) != {
                "id", "source", "quality", "visibility", "plane", "strength", "rect_mm"}:
            return False
        key = identifier(zone["id"])
        identifier(zone["source"])
        rect = zone["rect_mm"]
        if (key in seen or not string(zone["quality"])
                or zone["visibility"] not in ("public", "hidden")
                or zone["plane"] != "physical"
                or type(zone["strength"]) is not int or not 1 <= zone["strength"] <= 1000
                or not isinstance(rect, list) or len(rect) != 4
                or not all(type(n) is int and abs(n) <= 10**9 for n in rect)
                or rect[0] >= rect[2] or rect[1] >= rect[3]):
            return False
        seen.add(key)
    return True

FIELDS = {
    "death": {"decay": nonnegative, "ghosts": refs},
    "fate": {"obligations": refs, "probability_bias": number},
    "forces": {"velocity": vector, "acceleration": vector, "applied_force": vector, "angular_velocity": vector},
    "life": {"alive": boolean, "organic_origin": string, "health": nonnegative, "hunger": nonnegative, "thirst": nonnegative, "fatigue": nonnegative, "diseases": refs},
    "matter": {"condition": lambda x: isinstance(x,str) and x in ("intact","cracked","broken"), "material": string, "mass": nonnegative, "integrity": nonnegative, "fracture_resistance": nonnegative, "hinge_resistance": nonnegative},
    "mind": {"sentient": boolean, "attention": string, "intent": string, "memories": refs},
    "prime": {"enchanted": boolean, "enchantments": refs},
    "space": {"position": vector, "orientation": vector, "dimensions": dimensions, "traversable": boolean},
    "spirit": {"resonance": resonance, "spirits": refs},
    "time": {"created_revision": nonnegative, "modified_revision": nonnegative, "age": nonnegative},
}
DERIVED = {("time","created_revision"), ("time","modified_revision")}
RELATIONS = {"contains", "part_of", "destination", "iris_destination", "operates", "located_in", "home", "sleep_place"}

def property_value(state, value=None, provenance="unspecified"):
    if state not in STATES or not string(provenance):
        raise Invalid("invalid property state or provenance")
    if state != "known" and value is not None:
        raise Invalid("only known properties carry values")
    return {"state": state, "value": deepcopy(value), "provenance": provenance}

def validate_property(aspect, name, prop, *, derived=False):
    if aspect not in FIELDS or name not in FIELDS[aspect]:
        raise Invalid("unknown semantic property")
    if (aspect,name) in DERIVED and not derived:
        raise Invalid("ledger-owned Time property")
    if not isinstance(prop, dict) or set(prop) != {"state","value","provenance"}:
        raise Invalid("invalid property envelope")
    normalized = property_value(**prop)
    if prop["state"] == "known" and not FIELDS[aspect][name](prop["value"]):
        raise Invalid("invalid typed value")
    return normalized

def new_aspects(overrides=None):
    result = {a: {"version": 1, "properties": {
        name: property_value("not_simulated" if a == "time" else "unknown")
        for name in FIELDS[a]}} for a in ARCANA}
    for a, props in (overrides or {}).items():
        if a not in ARCANA or not isinstance(props,dict):
            raise Invalid("invalid aspect override")
        for name, prop in props.items():
            result[a]["properties"][name] = validate_property(a,name,prop)
    return result

@dataclass(frozen=True)
class Classification:
    practice: str
    principal: str
    supporting: tuple[str,...] = ()
    def __post_init__(self):
        if self.practice not in PRACTICES or self.principal not in ARCANA:
            raise Invalid("unknown Practice or Arcanum")
        if any(a not in ARCANA or a == self.principal for a in self.supporting) or len(set(self.supporting)) != len(self.supporting):
            raise Invalid("invalid supporting Arcana")
    @property
    def rank(self):
        return PRACTICES[self.practice]
