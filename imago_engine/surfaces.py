"""Reviewed horizontal support surfaces for ordinary physical items.

Furniture geometry remains authoritative. No gravity, seating animation,
arbitrary stacking, movable furniture with contents, or physics is implied.
"""
import json
from .ontology import Invalid, identifier
from .geometry import Geometry, vector, metres, transformed_box, contains, overlaps

PROFILES = {"tabletop", "seat", "bed"}
SCHEMA = (
    """CREATE TABLE ordinary_surfaces(
        entity TEXT PRIMARY KEY REFERENCES ordinary_visible(entity),
        profile TEXT NOT NULL CHECK(profile IN ('tabletop','seat','bed')))""",
    """CREATE TABLE ordinary_supported(
        item TEXT PRIMARY KEY REFERENCES ordinary_visible(entity),
        support TEXT NOT NULL REFERENCES ordinary_surfaces(entity),
        CHECK(item<>support))""",
    "CREATE INDEX ordinary_supported_support ON ordinary_supported(support,item)",
)

def install(db):
    for sql in SCHEMA:
        db.execute(sql)

class Surfaces:
    def __init__(self, game):
        self.game = game
        self.w = game.w
        self.db = game.db

    def profile(self, entity):
        row = self.db.execute("SELECT profile FROM ordinary_surfaces WHERE entity=?",
                              (identifier(entity),)).fetchone()
        return row[0] if row else None

    def support(self, item):
        row = self.db.execute("SELECT support FROM ordinary_supported WHERE item=?",
                              (identifier(item),)).fetchone()
        return row[0] if row else None

    def managed(self, entity):
        return self.db.execute("""SELECT 1 FROM ordinary_supported
            WHERE item=? OR support=? LIMIT 1""", (entity,entity)).fetchone() is not None

    def configure(self, op, revision):
        if set(op) != {"op","id","profile"}:
            raise Invalid("invalid surface definition")
        id = identifier(op["id"])
        profile = op["profile"]
        entity = self.w.entity(id)
        p = self.game.g.placement(id)
        if (not isinstance(profile,str) or profile not in PROFILES
            or entity["kind"] != "furniture" or not self.game._label(id)
            or not p or not p["solid"] or p["plane"] != "physical"
            or p["layer"] != "objects"):
            raise Invalid("surface requires visible solid physical furniture")
        old = self.profile(id)
        if old == profile:
            return None
        if old is not None:
            raise Invalid("surface profile is immutable")
        self.db.execute("INSERT INTO ordinary_surfaces VALUES(?,?)", (id,profile))
        self.w._touch(entity,revision)
        return {"op":"ordinary.surface","subjects":[id],"before":None,
                "after":{"profile":profile}}

    def candidate(self, actor, p, item, support):
        from .gameplay import bounds, gap_squared
        from .postures import stance, REACH
        item, support = identifier(item), identifier(support)
        if item == support or self.profile(support) != "tabletop":
            raise Invalid("item placement requires a tabletop")
        q, _ = self.game._near(p,support)
        if not q["solid"] or q["layer"] != "objects":
            raise Invalid("surface is unavailable")
        carried = self.db.execute(
            "SELECT placement FROM ordinary_carried WHERE item=? AND actor=?",
            (item,actor)).fetchone()
        if carried is None:
            raise Invalid("item not carried")
        old = json.loads(carried[0])
        d = vector(old["dimensions"],positive=True)
        local = transformed_box(((0,0,0),d),(0,0,0),old["yaw"])
        lo, hi = bounds(q)
        # Millimetre-aligned center; preserve item rotation and size.
        pos = tuple((lo[i]+hi[i]-local[0][i]-local[1][i])//2
                    for i in range(2)) + (hi[2]-local[0][2],)
        b = transformed_box(((0,0,0),d),pos,old["yaw"])
        if any(b[0][i]<lo[i] or b[1][i]>hi[i] for i in range(2)):
            raise Invalid("item does not fit on surface")
        if gap_squared(bounds(p),b)>REACH[stance(self.db,p["entity"])]**2:
            raise Invalid("surface position out of reach")
        self.game.t._clear(p["frame"],p["plane"],b,item)
        # Portable items may be non-solid for walking but cannot occupy the
        # same volume on a surface. Refuse rather than silently stacking them.
        visible = self.game.g.query(p["frame"],p["plane"],
            metres(b[0]),metres(b[1]),layers=["objects"],limit=128)
        if visible["truncated"] or any(v["entity"]!=item for v in visible["items"]):
            raise Invalid("surface position occupied")
        return old,pos

    def place_on(self,actor,p,item,support,revision):
        old,pos = self.candidate(actor,p,item,support)
        self.db.execute("DELETE FROM ordinary_carried WHERE item=?",(item,))
        effect = self.game.g.apply({"op":"geometry.place","id":item,
            "frame":p["frame"],"plane":p["plane"],"layer":old["layer"],
            "position":metres(pos),"dimensions":old["dimensions"],
            "yaw":old["yaw"],"size_scaled":old["size_scaled"],
            "solid":old["solid"],"provenance":old["provenance"]},revision)
        self.db.execute("INSERT INTO ordinary_supported VALUES(?,?)",(item,support))
        self.w._touch(self.w.entity(support),revision)
        effect["subjects"]=sorted(set(effect["subjects"])|{support,actor})
        effect["support"]=support
        return effect

    def release(self,item,revision):
        support=self.support(item)
        if support is not None:
            self.db.execute("DELETE FROM ordinary_supported WHERE item=?",(item,))
            self.w._touch(self.w.entity(support),revision)
        return support
