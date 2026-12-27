"""Author-only, offline Genesis trace. No live save or private input path."""
import json
from contextlib import closing

from imago_engine.gameplay import Gameplay, known
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.geometry import vector, metres
from imago_engine.interactions import Interactions
from imago_engine.ontology import Invalid
from imago_engine.period1967 import RESIDENT, state, minute
from imago_engine.postures import Postures, clearance, collision_boxes
from imago_engine.surfaces import Surfaces
from imago_engine.world import World

CTX = dict(controller="sleeper.npc", principal=None, generation=1)
ROOT = "building"


def capture(world):
    """Read a consistent snapshot from the single-writer fixture."""
    db = world.db
    game = Gameplay(world)
    revision = world.revision
    actor_view = game.view(RESIDENT, context=CTX, role="adapter")
    commands = {}
    for item in actor_view["visible"]:
        menu = Interactions(game).menu(RESIDENT, item["id"], context=CTX, role="adapter")
        commands[item["id"]] = ", ".join(c["label"] for c in menu["commands"]) or "inspect only"

    commands[game.e.actor(RESIDENT)["body"]] = "self"

    def point(frame, xyz):
        return vector(game.g.transform(xyz, frame, ROOT))

    def box(frame, lower, upper):
        a, b = point(frame, lower), point(frame, upper)
        return dict(x=min(a[0], b[0]), y=min(a[1], b[1]), z=min(a[2], b[2]),
                    w=abs(a[0]-b[0]), d=abs(a[1]-b[1]), h=abs(a[2]-b[2]))

    items = []
    omitted = []
    with world.tx():
        if revision != world.revision:
            raise Invalid("snapshot changed")
        for (name,) in db.execute("SELECT id FROM spatial_frames ORDER BY id"):
            f = game.g.frame(name)
            if name != ROOT and f["parent"] != ROOT:
                omitted.append(name)
                continue
            items.append(dict(id=name, label=name, kind="frame", layer="boundary",
                              plane="physical", room=name, detail="frame bounds", link="",
                              actions="", support="", boxes=[], bounds=box(name, f["lower"], f["upper"])))
        for row in db.execute("SELECT * FROM spatial_placements ORDER BY entity"):
            key, frame = row["entity"], row["frame"]
            if frame in omitted:
                continue
            p = game.g.placement(key)
            kind = world.entity(key)["kind"]
            title = game._label(key)
            detail = ""
            link = ""
            support = Surfaces(game).support(key) or ""
            solid = p["solid"]
            if kind == "body":
                body = Postures(game).state(p)
                support = body["support"] or ""
                actor = db.execute("SELECT actor FROM embodiment_actors WHERE body=?", (key,)).fetchone()
                detail = (actor[0] if actor else "unbound") + " / " + body["stance"]
            if kind in ("door", "iris"):
                opened = known(world.entity(key), "space", "traversable")
                detail = {True: "open", False: "closed", None: "unknown"}[opened]
                solid = solid and opened is not True
                if db.execute("SELECT 1 FROM spatial_portals WHERE entity=?", (key,)).fetchone():
                    portal = game.t.portal(key)
                    link = portal["source"] + (" <-> " if portal["bidirectional"] else " -> ") + portal["target"]
                    for side in ("source", "target"):
                        room = portal[side]
                        if room in omitted:
                            continue
                        x, y, z = point(room, portal[side+"_anchor"])
                        items.append(dict(id=key+"."+side, label=side+" anchor", kind="anchor",
                                          layer="portal", plane=portal["plane"], room=room,
                                          detail=key, link=link, support="", actions="", boxes=[],
                                          bounds=dict(x=x, y=y, z=z, w=0, d=0, h=0)))
                else:
                    link = "no mapped portal"
            table = clearance(db, key)
            if table:
                detail = f"underside at {vector(p['dimensions'])[2]-table['top_mm']} mm above base"
            boxes = [box(frame, metres(lo), metres(hi)) for lo, hi in collision_boxes(db, row)] if solid else []
            items.append(dict(id=key, label=title["label"] if title else key, kind=kind,
                              layer=p["layer"], plane=p["plane"], room=frame, detail=detail,
                              link=link, support=support, actions=commands.get(key, "outside resident view"),
                              boxes=boxes, bounds=box(frame, *p["bounds"])))
        items.sort(key=lambda v: {"boundary": 0, "architecture": 1, "objects": 2,
                                  "inhabitants": 3, "portal": 4}.get(v["layer"], 5))
        schema = db.execute("SELECT schema_version FROM world_meta").fetchone()[0]
        effects = db.execute("SELECT count(*) FROM mind_influences WHERE expires_minute>?",
                             (minute(db),)).fetchone()[0]
        return dict(effects=effects, schema=schema, revision=revision, minute=minute(db), phase=state(db)["phase"],
                    omitted=", ".join(omitted), items=items)


def replay():
    with closing(World(":memory:")) as world:
        def commit(ops):
            world.commit("fixture."+str(world.revision), "operator", world.revision, ops, role="operator")

        commit(playable_apartment_operations())
        commit([dict(op="period.setup", actor=RESIDENT, context=CTX)])
        commit([dict(op="simulation.enable")])
        frames = [capture(world)]
        game = Gameplay(world)
        for x in (2, 3):
            game.execute("walk."+str(x), RESIDENT, world.revision, dict(action="move", position=[x, 2, 0]),
                         context=CTX, role="adapter")
        for _ in range(5):
            commit([dict(op="period.walk")])
        frames.append(capture(world))
        game.execute("open.bedroom", RESIDENT, world.revision, dict(action="open", target="door.bedroom"),
                     context=CTX, role="adapter")
        commit([dict(op="period.minute")])
        frames.append(capture(world))
        return dict(format="imago.author.mm.v1", world="synthetic.genesis.1967", frames=frames)


if __name__ == "__main__":
    print(json.dumps(replay(), separators=(",", ":"), sort_keys=True))
