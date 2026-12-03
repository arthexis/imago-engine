"""Imperial scope classification and authorization contract.

Inputs are typed impact assessments produced by trusted compiler code, NOT
self-reported ranks or permissions from a spell payload. No Imperial executor.
"""
from dataclasses import dataclass
from .ontology import ARCANA, Classification, Invalid, identifier

SCOPES={
    "instance_script":"dynamics",
    "individual_pattern":"entities",
    "new_archetype":"entities",
    "finite_pattern_set":"entities",
    "specific_reference_erasure":"excision",
    "class_rule":"dominions",
    "domain_rule":"dominions",
    "arcanum_window":"transfiguration",
}

@dataclass(frozen=True)
class Impact:
    scope: str
    arcanum: str
    target: str
    duration_ticks: int|None=None
    def __post_init__(self):
        if self.scope=="new_game":
            raise Invalid("tenth-dot creation outside project scope")
        if self.scope not in SCOPES or self.arcanum not in ARCANA:
            raise Invalid("unclassified Imperial impact")
        identifier(self.target)
        if self.scope=="arcanum_window":
            if self.target!=self.arcanum or type(self.duration_ticks) is not int or self.duration_ticks<=0:
                raise Invalid("Transfiguration requires one Arcanum and a finite positive duration")
        elif self.duration_ticks is not None:
            raise Invalid("authority window only applies to Transfiguration")
    @property
    def classification(self):
        return Classification(SCOPES[self.scope],self.arcanum)

@dataclass(frozen=True)
class Authority:
    """Trusted local adapter contract; remote identity verification is not implemented."""
    role: str
    limits: tuple[tuple[str,int],...]=()
    def __post_init__(self):
        if self.role not in ("player","operator","archmaster"):
            raise Invalid("unknown authority")
        seen=set()
        for a,n in self.limits:
            if a not in ARCANA or a in seen or type(n) is not int or not 0<=n<=9:
                raise Invalid("invalid Arcanum limit")
            seen.add(a)
    def check(self,impacts):
        if self.role!="archmaster":
            raise Invalid("Imperial authority required")
        if not isinstance(impacts,tuple) or not impacts or not all(isinstance(i,Impact) for i in impacts):
            raise Invalid("typed impact assessments required")
        if any(i.scope=="arcanum_window" for i in impacts) and len(impacts)!=1:
            raise Invalid("combined Transfiguration not supported")
        for i in impacts:
            if dict(self.limits).get(i.arcanum,0)<i.classification.rank:
                raise Invalid("insufficient authorized Arcanum dots")
        return tuple(i.classification for i in impacts)
