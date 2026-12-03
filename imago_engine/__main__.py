"""Local authoring prototype; not a natural-language compiler or remote endpoint."""
import argparse
import json
from .world import World
from .ontology import ARCANA,PRACTICES,property_value

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--world",required=True)
    sub=p.add_subparsers(dest="op",required=True)
    sub.add_parser("vocabulary")
    sub.add_parser("seed")
    inspect=sub.add_parser("inspect"); inspect.add_argument("id",nargs="?")
    history=sub.add_parser("history");history.add_argument("id",nargs="?")
    a=p.parse_args()
    if a.op=="vocabulary":
        print(json.dumps({"arcana":ARCANA,"practices":PRACTICES},indent=2))
        return
    w=World(a.world)
    try:
        if a.op=="seed":
            known=lambda value: property_value("known",value,"fixture")
            result=w.commit("genesis.fixture","local.operator",0,[
                {"op":"create","id":"chamber","kind":"area","properties":{"space":{"dimensions":known([6,8,3])}}},
                {"op":"create","id":"sleeper","kind":"character","properties":{"life":{"alive":known(True)},"mind":{"sentient":known(True)}}},
                {"op":"create","id":"door.north","kind":"door","properties":{"matter":{"material":known("oak"),"integrity":known(1),"hinge_resistance":known(70)},"forces":{"velocity":known([0,0,0])},"space":{"traversable":known(False)},"life":{"alive":known(False)}}},
                {"op":"create","id":"lock","kind":"lock","properties":{"matter":{"material":known("iron"),"fracture_resistance":known(100)}}},
                {"op":"create","id":"key","kind":"key"},
                {"op":"create","id":"candle","kind":"candle"},
                {"op":"link","source":"chamber","kind":"contains","target":"door.north"},
                {"op":"link","source":"lock","kind":"part_of","target":"door.north"},
                {"op":"link","source":"key","kind":"operates","target":"lock"},
            ],role="operator")
        elif a.op=="inspect":
            result={"revision":w.revision,"entity":w.entity(a.id),"relations":w.relations(a.id)} if a.id else {"revision":w.revision,"entities":w.entities()}
        else:
            result=w.history(a.id)
        print(json.dumps(result,indent=2))
    finally:
        w.close()

if __name__=="__main__":
    main()
