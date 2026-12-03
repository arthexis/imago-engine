"""Local authoring prototype with a bounded controlled-language preview."""
import argparse
import json
from pathlib import Path
from .compiler import propose
from .casting import Casting
from .library import Library
from .dependencies import footprint, related
from .representation import seed_door_library, ProjectionQueue
from .world import World
from .ontology import ARCANA,PRACTICES,property_value

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--world",required=True)
    sub=p.add_subparsers(dest="op",required=True)
    sub.add_parser("vocabulary")
    seed=sub.add_parser("seed");seed.add_argument("--library")
    sub.add_parser("projections")
    inspect=sub.add_parser("inspect"); inspect.add_argument("id",nargs="?")
    history=sub.add_parser("history");history.add_argument("id",nargs="?")
    preview=sub.add_parser("propose");preview.add_argument("intent");preview.add_argument("--library")
    save=sub.add_parser("preview");save.add_argument("intent");save.add_argument("--library")
    cast=sub.add_parser("cast");cast.add_argument("preview_id");cast.add_argument("--library")
    deps=sub.add_parser("dependencies");deps.add_argument("signals",nargs="+")
    graph=sub.add_parser("related");graph.add_argument("id");graph.add_argument("--kind",action="append",required=True);graph.add_argument("--depth",type=int,default=2)
    a=p.parse_args()
    if a.op=="vocabulary":
        print(json.dumps({"arcana":ARCANA,"practices":PRACTICES},indent=2))
        return
    if a.op in ("propose","preview","cast") and (not Path(a.world).is_file() or (a.library and not Path(a.library).is_file())):
        p.error("propose requires existing world and optional library databases")
    w=World(a.world)
    try:
        if a.op=="seed":
            known=lambda value: property_value("known",value,"fixture")
            door={"op":"create","id":"door.north","kind":"door","properties":{"matter":{"material":known("oak"),"integrity":known(1),"hinge_resistance":known(70)},"forces":{"velocity":known([0,0,0])},"space":{"traversable":known(False)},"life":{"alive":known(False)}}}
            if a.library:
                library=Library(a.library)
                try:
                    seed_door_library(library)
                    door=library.instantiate("oak-door.v1","door.north")
                finally:
                    library.close()
            result=w.commit("genesis.fixture","local.operator",0,[
                {"op":"create","id":"chamber","kind":"area","properties":{"space":{"dimensions":known([6,8,3])}}},
                {"op":"create","id":"sleeper","kind":"character","properties":{"life":{"alive":known(True)},"mind":{"sentient":known(True)}}},
                door,
                {"op":"create","id":"lock","kind":"lock","properties":{"matter":{"material":known("iron"),"fracture_resistance":known(100)}}},
                {"op":"create","id":"key","kind":"key"},
                {"op":"create","id":"candle","kind":"candle"},
                {"op":"link","source":"chamber","kind":"contains","target":"door.north"},
                {"op":"link","source":"lock","kind":"part_of","target":"door.north"},
                {"op":"link","source":"key","kind":"operates","target":"lock"},
            ],role="operator")
        elif a.op in ("propose","preview","cast"):
            library=Library(a.library) if a.library else None
            try:
                if a.op=="propose":
                    result=propose(w,a.intent,library)
                else:
                    casting=Casting(w,library)
                    if a.op=="preview":
                        result=casting.preview(a.intent,actor="local.operator",role="operator")
                    else:
                        result=casting.cast(a.preview_id,actor="local.operator",role="operator")
            finally:
                if library: library.close()
        elif a.op=="projections":
            result=ProjectionQueue(w).pending()
        elif a.op=="dependencies":
            result=footprint(w.db,a.signals)
        elif a.op=="related":
            result=related(w.db,a.id,kinds=a.kind,depth=a.depth)
        elif a.op=="inspect":
            result={"revision":w.revision,"entity":w.entity(a.id),"relations":w.relations(a.id)} if a.id else {"revision":w.revision,"entities":w.entities()}
        else:
            result=w.history(a.id)
        print(json.dumps(result,indent=2))
    finally:
        w.close()

if __name__=="__main__":
    main()
