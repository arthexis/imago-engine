"""Rasterize the canonical Genesis footprint from one fixed cutaway viewpoint.

Floor coordinates remain 32 pixels per metre. Each wall has the same screen-space
cut height. Wall footprints come from metric architecture, not passage tiles.
The backdrop has no RPG Maker events, motion, or collision.
"""
from functools import lru_cache

from imago_engine.geometry import Geometry, vector
from imago_engine.period1967 import FURNISHINGS
from probes.genesis.map_contract import OX, OY, PERIOD_ROOMS, WIDTH, PERIOD_EVENTS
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


# Only scene furnishings that are fixed and already portrayed in the cutaway.
# No portable items, characters, hidden contents, or live door state.
CONTEXT_FURNITURE = {"bed":"Bed","table":"Table","terminal":"Typewriter"}
CONTEXT_FURNITURE.update({
    id:next(sprite for target,_,_,sprite,_ in PERIOD_EVENTS[room] if target==id)
    for id,room,*_ in FURNISHINGS
})

# Partition openings authored in period1967.layout_operations. The finish
# identifies the gap, not a walk instruction or a change to passage geometry.
INTERNAL_SILLS = {"bedroom":(1,), "living":(1,3)}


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


def camera_x(geometry, room):
    """Visual-only offset: preserve one centred cutaway across native maps."""
    left = min(vector(geometry.frame(id)["translation"])[0] for id in PERIOD_ROOMS)
    right = max(vector(geometry.frame(id)["translation"])[0]+w*1000
                for id,(_,w,_) in PERIOD_ROOMS.items())
    start = (WIDTH*32-px(right-left))//2
    return start+px(vector(geometry.frame(room)["translation"])[0]-left)-OX*32


def furniture_pivot(geometry, room, placement):
    x, y, z = vector(placement["position"])
    w, h, _ = vector(placement["dimensions"])
    ox, oy = local_offset(geometry, room, placement["frame"])
    # VX Ace subtracts a four-pixel shift for non-object characters.
    return ox+px(x+w//2), oy+px(y+h)-(z*12+500)//1000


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
            left, front = furniture_pivot(g, room, o)
            offsets[mid, i] = (left-(ex+OX)*32-16, front-(ey+OY+1)*32)
    return offsets


def fixture_offsets(world):
    """Visual anchors relative to rounded native cells; no passage changes."""
    from probes.genesis.period_art import SEATED_HIP_Y
    g=Geometry(world)
    chair=g.placement("chair")
    x,y,z=vector(chair["position"])
    w,d,h=vector(chair["dimensions"])
    ex,ey=(x+500)//1000,(y+500)//1000
    dx=px(x+w//2)-ex*32-16
    chair_offset=(dx,px(y+d)-(ey+1)*32)
    # Body hips occupy the same point as the canonical seat centre, not the tile's
    # centre. Chair slide operations shift by whole native cells, retaining this offset.
    seat_offset=(dx,px(y+d//2)-((z+h)*12+500)//1000+32-SEATED_HIP_Y-(ey+1)*32)
    glass=g.placement("water.glass")
    # The glass is installed atop the counter. Ordinary floor drops cannot land
    # on the solid counter cell; other locations never receive the initial offset.
    x,y,z=vector(glass["position"])
    w,d,_=vector(glass["dimensions"])
    ex,ey=(x+500)//1000,(y+500)//1000
    glass_offset=(ex+OX,ey+OY,px(x+w//2)-ex*32-16,
                  px(y+d)-((z*12+500)//1000)-(ey+1)*32)
    return chair_offset,seat_offset,glass_offset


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


def sill(a,x0,y0,x1,y1,room,active):
    # Narrow brass/terrazzo threshold, under the painted wall faces.
    tint = (lambda c: c) if room==active else subdued
    a.rect(x0,y0,x1,y1,tint((110,97,75)))
    a.rect(x0+1,y0+1,x1-1,y1-1,tint((171,151,117)))


def paint_furniture(a, active, geometry, frames, dx):
    queue = []
    for id, name in CONTEXT_FURNITURE.items():
        obj = geometry.placement(id)
        if obj is None or obj["frame"]==active or obj["frame"] not in PERIOD_ROOMS:
            continue
        x,y=furniture_pivot(geometry,active,obj)
        queue.append((y,id,x,frames[name]))
    for y,_,x,pixels in sorted(queue):
        x += dx-len(pixels[0])//2
        y -= len(pixels)+4  # Same stock character screen-y shift.
        for iy,row in enumerate(pixels):
            py = y+iy
            if not 0<=py<a.height:
                continue
            for ix,(r,g,b,alpha) in enumerate(row):
                px_ = x+ix
                if not alpha or not 0<=px_<a.width:
                    continue
                rgb = subdued((r,g,b))
                index = px_*3
                old = a.rows[py][index:index+3]
                a.rows[py][index:index+3] = bytes((fg*alpha+bg*(255-alpha))//255
                                                for fg,bg in zip(rgb,old))


def backdrops(world, active, height, furniture_frames=None):
    g = Geometry(world)
    a = Canvas(WIDTH*32, height*32)
    origins = {}
    dx = camera_x(g,active)
    for room, (_, w, h) in PERIOD_ROOMS.items():
        ox, oy = local_offset(g, active, room)
        ox += dx
        origins[room] = ox,oy
        for x in range(w):
            for y in range(h):
                n = (FLOOR if room == active else QUIET_FLOOR)+material(room,x,y)
                for iy, row in enumerate(tile(n)):
                    a.stripe(ox+x*32,oy+y*32+iy,row)
    for room, openings in INTERNAL_SILLS.items():
        ox,oy=origins[room]
        for x in openings:
            sill(a,ox+x*32+1,oy+153,ox+(x+1)*32-1,oy+162,room,active)
    for id in ("door.bedroom","door.entrance"):
        p=g.placement(id)
        x,y,_=vector(p["position"]);w,h,_=vector(p["dimensions"])
        room=p["frame"];ox,oy=origins[room]
        threshold=ox+px(x+w)
        sill(a,threshold-3,oy+px(y)+2,threshold+3,oy+px(y+h)-2,room,active)
    if furniture_frames is not None:
        paint_furniture(a,active,g,furniture_frames,dx)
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
