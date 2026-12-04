"""Rasterize the canonical Genesis footprint from one fixed cutaway viewpoint.

Floor coordinates remain 32 pixels per metre. Each wall has the same screen-space
cut height. Wall footprints come from metric architecture, not passage tiles.
The backdrop has no RPG Maker events, motion, or collision.
"""
from functools import lru_cache

from imago_engine.geometry import Geometry, vector
from imago_engine.period1967 import FURNISHINGS
from probes.genesis.map_contract import OX, OY, PERIOD_ROOMS, WIDTH
from probes.genesis.period_art import (
    FLOOR, QUIET_FLOOR, WINDOW, QUIET_WINDOW, SCREEN, QUIET_SCREEN,
    LANDING_MOSAIC, QUIET_MOSAIC, material, subdued, tile_pixel,
)

CUT_HEIGHT = 11
FIXED = frozenset(
    ["bed", "table", "terminal", "water.dispenser", "door.bedroom", "door.entrance",
     "apartment.door.1", "apartment.door.2", "apartment.door.3"]
    + [entry[0] for entry in FURNISHINGS]
)


def px(millimetres):
    return (millimetres * 32 + 500) // 1000


def local_offset(geometry, active, room):
    source = geometry.frame(room)
    target = geometry.frame(active)
    if source["parent"] != target["parent"] or source["yaw"] != 0 or target["yaw"] != 0:
        raise ValueError("cutaway requires aligned floor frames")
    a, b = vector(source["translation"]), vector(target["translation"])
    if a[2] != b[2]:
        raise ValueError("cutaway requires one floor")
    return OX*32 + px(a[0]-b[0]), OY*32 + px(a[1]-b[1])


def fixed_offsets(world, events, rooms):
    """Move only the drawing, never an event's targeting/collision tile."""
    g = Geometry(world)
    offsets = {}
    for room, (mid, _, _) in rooms.items():
        for i, (entity, ex, ey, sprite, _) in enumerate(events[room], 1):
            if entity not in FIXED or not sprite:
                continue
            o = g.placement(entity)
            if o is None or o["frame"] not in rooms:
                continue
            if room != o["frame"] and not entity.startswith("door."):
                continue
            x, y, z = vector(o["position"])
            w, h, _ = vector(o["dimensions"])
            ox, oy = local_offset(g, room, o["frame"])
            # Sprite pivot is the centre of the front edge; raised props
            # (e.g. typewriter) stand on their support, not on the floor.
            left = ox + px(x+w//2)
            front = oy + px(y+h) - (z*12+500)//1000
            offsets[mid, i] = (left-(ex+OX)*32-16, front-(ey+OY+1)*32)
    return offsets


def lying_offset(world, events):
    """Bed centre projected at mattress height; sprite focal row is 16 of 32."""
    from probes.genesis.period_art import BED_HEIGHT_PX_PER_METRE, LYING_PIVOT_Y
    bed = Geometry(world).placement("bed")
    room = bed["frame"]
    x, y, z = vector(bed["position"])
    w, d, h = vector(bed["dimensions"])
    if bed["yaw"] != 0 or w < d:
        raise ValueError("period bed sprite requires a horizontal mattress")
    ex, ey = next((ex, ey) for id, ex, ey, sprite, _ in events[room] if id == "bed" and sprite)
    rise = ((z+h)*BED_HEIGHT_PX_PER_METRE+500)//1000
    return (px(x+w//2)-ex*32-16, px(y+d//2)-rise+LYING_PIVOT_Y-(ey+1)*32)


@lru_cache(maxsize=32)
def tile(n):
    return tuple(bytes(c for x in range(32) for c in tile_pixel(n,x,y)[:3])
                 for y in range(32))


class Canvas:
    def __init__(self, width, height):
        self.width, self.height = width, height
        self.rows = [bytearray(bytes((36,41,39))*width) for _ in range(height)]

    def stripe(self, x, y, data):
        if y < 0 or y >= self.height:
            return
        l = max(x, 0)
        r = min(x+len(data)//3, self.width)
        if l < r:
            self.rows[y][l*3:r*3] = data[(l-x)*3:(r-x)*3]

    def rect(self, x0, y0, x1, y1, color):
        l, r = max(0,x0), min(self.width,x1)
        if l >= r:
            return
        data = bytes(color)*(r-l)
        for y in range(max(0,y0), min(self.height,y1)):
            self.stripe(l,y,data)

    def color(self, x, y):
        return (*self.rows[y][x*3:x*3+3], 255)


def backdrops(world, active, height):
    g = Geometry(world)
    a = Canvas(WIDTH*32, height*32)
    origins = {}
    for room, (_, w, h) in PERIOD_ROOMS.items():
        ox, oy = origins[room] = local_offset(g, active, room)
        for x in range(w):
            for y in range(h):
                n = (FLOOR if room == active else QUIET_FLOOR)+material(room,x,y)
                for iy, row in enumerate(tile(n)):
                    a.stripe(ox+x*32,oy+y*32+iy,row)
    walls = []
    rows = world.db.execute(
        "SELECT entity FROM spatial_placements WHERE layer='architecture' AND plane='physical' ORDER BY entity"
    )
    for (entity,) in rows:
        if world.entity(entity)["kind"] != "wall":
            continue
        p = g.placement(entity)
        room = p["frame"]
        if room not in origins:
            continue
        ox, oy = origins[room]
        x, y, z = vector(p["position"])
        w, h, _ = vector(p["dimensions"])
        if z != 0:
            raise ValueError("unsupported raised wall")
        walls.append((oy+px(y+h),room,entity,ox+px(x),oy+px(y),ox+px(x+w)))
    for y1, room, entity, x0, y0, x1 in sorted(walls):
        quiet = room != active
        def tint(rgb):
            return subdued(rgb) if quiet else rgb
        # Consistent screen-down wall face, including internal partitions.
        a.rect(x0,y0+1,x1,y1+2,tint((78,74,65)))
        if x1-x0 <= 9:
            a.rect(x1,y0-CUT_HEIGHT+2,x1+3,y1,tint((111,101,86)))
            a.rect(x1,y0-CUT_HEIGHT+1,x1+2,y1-CUT_HEIGHT,tint((190,177,150)))
        a.rect(x0,y0-CUT_HEIGHT,x1,y1,tint((151,138,113)))
        a.rect(x0,y0-CUT_HEIGHT,x1,y1-CUT_HEIGHT,tint((215,204,177)))
        a.rect(x0,y0-CUT_HEIGHT,x1,y0-CUT_HEIGHT+1,tint((236,220,187)))
        ox, oy = origins[room]
        # Fit the original period materials to actual wall faces, instead of
        # drawing floating oversize blocks outside the apartment.
        if entity == room+".wall.south" and room != "landing":
            color = QUIET_WINDOW if quiet else WINDOW
            bays = range(1, PERIOD_ROOMS[room][1]-1)
        elif entity == "living.wall.north":
            color = QUIET_SCREEN if quiet else SCREEN
            bays = range(0,3)
        else:
            color, bays = None, ()
        if color is not None:
            for bay in bays:
                for iy in range(7):
                    a.stripe(ox+bay*32,y1-8+iy,tile(color)[9+iy*2])
        if room == "landing" and entity.startswith("landing.east."):
            m = QUIET_MOSAIC if quiet else LANDING_MOSAIC
            for iy in range(y0,y1):
                a.stripe(x0,iy-CUT_HEIGHT,tile(m)[iy%32][:max(0,x1-x0)*3])
    return a
