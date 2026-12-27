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
from .geometry import Geometry
from .traversal import Traversal
from .genesis_fixture import apartment_operations,inhabited_apartment_operations,playable_apartment_operations
from .embodiment import Embodiment
from .genesis import Genesis,analyze
from .gameplay import Gameplay
from .interactions import Interactions
from .ontology import ARCANA,PRACTICES,property_value

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--world",required=True)
    sub=p.add_subparsers(dest="op",required=True)
    sub.add_parser("vocabulary")
    seed=sub.add_parser("seed");seed.add_argument("--library")
    sub.add_parser("projections")
    sub.add_parser("seed-apartment")
    sub.add_parser("seed-inhabited-apartment")
    sub.add_parser("seed-playable-apartment")
    for name in ("game-view","game-action","game-look","game-interact","rehearse-knowing","game-fraying"):
        g=sub.add_parser(name);g.add_argument("actor");g.add_argument("--controller",required=True);g.add_argument("--principal");g.add_argument("--generation",type=int,required=True)
        if name=="game-fraying":
            g.add_argument("action", choices=("reserve", "confirm", "cancel"))
            g.add_argument("target")
            g.add_argument("--grant", required=True)
            g.add_argument("--request", required=True)
            g.add_argument("--revision", type=int, required=True)
        if name=="rehearse-knowing":
            g.add_argument("intent")
            g.add_argument("--revision", type=int, required=True)
        if name in ("game-look","game-interact"):g.add_argument("target")
        if name=="game-action":
            g.add_argument("intent");g.add_argument("--request",required=True);g.add_argument("--revision",type=int,required=True)
    embodied=sub.add_parser("embodiment");embodied.add_argument("id")
    sub.add_parser("selectable-actors")
    sheet=sub.add_parser("character-sheet");sheet.add_argument("actor")
    interview=sub.add_parser("genesis-interview");interview.add_argument("description");interview.add_argument("--answers",default="{}")
    gp=sub.add_parser("genesis-preview");gp.add_argument("description");gp.add_argument("--answers",default="{}");gp.add_argument("--principal",required=True);gp.add_argument("--actor",required=True);gp.add_argument("--controller",required=True);gp.add_argument("--name",required=True);gp.add_argument("--frame",required=True);gp.add_argument("--position",type=float,nargs=3,required=True);gp.add_argument("--normal-human",action="store_true")
    for name in ("genesis-confirm","genesis-cancel"):
        g=sub.add_parser(name);g.add_argument("preview_id");g.add_argument("--principal",required=True)
    component=sub.add_parser("component");component.add_argument("owner");component.add_argument("slot")
    portal=sub.add_parser("portal");portal.add_argument("id")
    move=sub.add_parser("move");move.add_argument("id");move.add_argument("position",type=float,nargs=3);move.add_argument("--request",required=True);move.add_argument("--revision",type=int,required=True)
    traverse=sub.add_parser("traverse");traverse.add_argument("id");traverse.add_argument("portal");traverse.add_argument("--request",required=True);traverse.add_argument("--revision",type=int,required=True)
    frame=sub.add_parser("frame");frame.add_argument("id")
    placement=sub.add_parser("placement");placement.add_argument("id")
    tile=sub.add_parser("tile");tile.add_argument("frame");tile.add_argument("point",type=float,nargs=3)
    transform=sub.add_parser("transform");transform.add_argument("source");transform.add_argument("target");transform.add_argument("point",type=float,nargs=3)
    region=sub.add_parser("region");region.add_argument("frame");region.add_argument("plane");region.add_argument("bounds",type=float,nargs=6)
    inspect=sub.add_parser("inspect"); inspect.add_argument("id",nargs="?")
    history=sub.add_parser("history");history.add_argument("id",nargs="?")
    preview=sub.add_parser("propose");preview.add_argument("intent");preview.add_argument("--library")
    save=sub.add_parser("preview");save.add_argument("intent");save.add_argument("--library")
    cast=sub.add_parser("cast");cast.add_argument("preview_id");cast.add_argument("--library")
    for command in (save, cast):
        command.add_argument("--fraying-limit", type=int, default=1_000_000,
                             help="operator per-cast limit in millionths of integrity")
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
                    casting=Casting(w,library,fraying_limit=a.fraying_limit)
                    if a.op=="preview":
                        result=casting.preview(a.intent,actor="local.operator",role="operator")
                    else:
                        result=casting.cast(a.preview_id,actor="local.operator",role="operator")
            finally:
                if library: library.close()
        elif a.op=="seed-playable-apartment":
            result=w.commit("genesis.playable","local.operator",0,playable_apartment_operations(),role="operator")
        elif a.op in ("game-view","game-action","game-look","game-interact","rehearse-knowing","game-fraying"):
            context={"controller":a.controller,"principal":a.principal,"generation":a.generation}
            game=Gameplay(w)
            if a.op=="game-fraying":
                from .player_magic import execute
                result=execute(w, a.actor, context, role="adapter", action=a.action, target=a.target,
                               grant=a.grant, request=a.request, revision=a.revision)
            elif a.op=="rehearse-knowing":
                from .knowing import rehearse
                result=rehearse(w,a.actor,context,a.intent,a.revision,role="operator")
            elif a.op=="game-view":result=game.view(a.actor,context=context,role="adapter")
            elif a.op=="game-look":result=Interactions(game).look(a.actor,a.target,context=context,role="adapter")
            elif a.op=="game-interact":result=Interactions(game).menu(a.actor,a.target,context=context,role="adapter")
            else:result=game.execute(a.request,a.actor,a.revision,json.loads(a.intent),context=context,role="adapter")
        elif a.op=="seed-inhabited-apartment":
            result=w.commit("genesis.inhabited","local.operator",0,inhabited_apartment_operations(),role="operator")
        elif a.op=="character-sheet":result=Genesis(w).sheet(a.actor)
        elif a.op=="genesis-interview":result=analyze(a.description,json.loads(a.answers))
        elif a.op=="genesis-preview":result=Genesis(w).preview(a.description,answers=json.loads(a.answers),principal=a.principal,actor=a.actor,frame=a.frame,position=a.position,controller=a.controller,name=a.name,normal_human=a.normal_human,role="operator")
        elif a.op=="genesis-confirm":result=Genesis(w).confirm(a.preview_id,principal=a.principal,role="operator")
        elif a.op=="genesis-cancel":result=Genesis(w).cancel(a.preview_id,principal=a.principal,role="operator")
        elif a.op=="embodiment":result=Embodiment(w).actor(a.id)
        elif a.op=="selectable-actors":result=Embodiment(w).selectable()
        elif a.op=="component":result=Embodiment(w).component(a.owner,a.slot)
        elif a.op=="seed-apartment":
            result=w.commit("genesis.apartment","local.operator",0,apartment_operations(),role="operator")
        elif a.op=="portal":result=Traversal(w).portal(a.id)
        elif a.op in ("move","traverse"):
            op={"op":"geometry."+a.op,"id":a.id}
            if a.op=="move":op["position"]=a.position
            else:op["portal"]=a.portal
            result=w.commit(a.request,"local.operator",a.revision,[op],role="operator")
        elif a.op=="frame":result=Geometry(w).frame(a.id)
        elif a.op=="placement":result=Geometry(w).placement(a.id)
        elif a.op=="tile":result=Geometry(w).tile(a.frame,a.point)
        elif a.op=="transform":result=Geometry(w).transform(a.point,a.source,a.target)
        elif a.op=="region":result=Geometry(w).query(a.frame,a.plane,a.bounds[:3],a.bounds[3:])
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
