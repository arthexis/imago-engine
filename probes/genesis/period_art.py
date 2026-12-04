"""Original Genesis cutaway art. The metric rooms still own all gameplay."""
from imago_engine.geometry import Geometry, vector
from probes.genesis.map_contract import OX, OY, PERIOD_ROOMS, WIDTH, floor_cells

ROOMS = tuple(PERIOD_ROOMS)
FLOOR, QUIET_FLOOR = 13, 19
WALL, QUIET_WALL = 32, 48
THRESHOLD, QUIET_THRESHOLD = 64, 65
SOLID_FLOOR = 66
PARTITION, QUIET_PARTITION = 72, 73
OVERLAYS = frozenset((PARTITION, QUIET_PARTITION))
WALKABLE = frozenset(list(range(FLOOR, FLOOR + 6)) + [THRESHOLD])
BLOCKING = frozenset(
    list(range(QUIET_FLOOR, QUIET_FLOOR + 6)) + list(range(WALL, QUIET_WALL + 16))
    + [QUIET_THRESHOLD] + list(range(SOLID_FLOOR, SOLID_FLOOR + 6))
)

# Building-local cells on the two *existing* portals, not new passages.
PARTITION_IDS = {
    "bedroom": ("study.partition.left", "study.partition.right"),
    "living": ("kitchen.partition.left", "kitchen.partition.middle", "bath.partition.right"),
}
THRESHOLD_CELLS = {
    "bedroom": {(3, 2)}, "living": {(0, 2), (4, 2)}, "landing": {(0, 12)},
}


def material(room, x, y):
    if room == "bedroom":
        return 0 if y < 5 else 1  # parquet, then study boards
    if room == "landing":
        return 5                 # mottled exposed aggregate
    if y < 5:
        return 2                 # terrazzo in the common room
    return 3 if x < 3 else 4     # linoleum at kitchen, glazed tile at bath


def cutaway(world, active):
    """Compose aligned views without adding a live cross-frame tile or event."""
    g = Geometry(world)
    frames = {room: g.frame(room) for room in ROOMS}
    origins = {room: vector(v["translation"]) for room, v in frames.items()}
    for room, (_, w, h) in PERIOD_ROOMS.items():
        f = frames[room]
        if (f["parent"] != frames[active]["parent"] or f["yaw"] != 0
                or any(v % 1000 for v in origins[room]) or origins[room][2] != origins[active][2]
                or vector(f["lower"]) != (0, 0, 0) or vector(f["upper"])[:2] != (1000*w, 1000*h)
                or vector(f["grid_origin"]) != (0, 0, 0) or vector(f["tile"]) != (1000, 1000, 1000)):
            raise ValueError("Genesis cutaway requires the reviewed aligned room frames")

    base_x, base_y, _ = origins[active]
    cells, overlay = {}, {}
    for room, (_, w, h) in PERIOD_ROOMS.items():
        dx = (origins[room][0] - base_x) // 1000
        dy = (origins[room][1] - base_y) // 1000
        architecture = floor_cells(world, room, period=True, architecture_only=True)
        walkable = floor_cells(world, room, period=True) if room == active else set()
        for y in range(h):
            for x in range(w):
                pos = (x + OX + dx, y + OY + dy)
                local = (x + OX, y + OY)
                if pos in cells:
                    raise ValueError("Genesis cutaway frames overlap")
                cells[pos] = (room, x, y, local not in architecture, local in walkable)
        for id in PARTITION_IDS.get(room, ()):
            wall = g.placement(id)
            wx, wy, _ = vector(wall["position"])
            ww, wh, _ = vector(wall["dimensions"])
            # Small walls occupy the bottom fifth of a *display* cell;
            # the transparent overlay has no RPG Maker passage authority.
            if wall["frame"] != room or wy % 1000 != 800 or wh != 200:
                raise ValueError("Genesis partition art requires the reviewed wall profiles")
            for tx in range(wx//1000, (wx+ww-1)//1000+1):
                overlay[OX+dx+tx, OY+dy+wy//1000] = PARTITION if room == active else QUIET_PARTITION

    height = PERIOD_ROOMS[active][2] + 2*OY
    values = [0] * (WIDTH*height*4)
    for y in range(height):
        for x in range(WIDTH):
            item = cells.get((x, y))
            adjacent = ((x, y-1), (x+1, y), (x, y+1), (x-1, y))
            if item is None:
                # Draw the edge of the same measured footprint, not a second room.
                edge = [cells[pos] for pos in adjacent if pos in cells]
                n = (WALL if any(v[0] == active for v in edge) else QUIET_WALL) if edge else 7
            else:
                room, lx, ly, solid, free = item
                if solid:
                    mask = sum(1 << i for i, pos in enumerate(adjacent)
                               if pos in cells and cells[pos][3])
                    n = (WALL if room == active else QUIET_WALL) + mask
                elif (lx, ly) in THRESHOLD_CELLS[room] and (free or room != active):
                    n = THRESHOLD if free else QUIET_THRESHOLD
                else:
                    n = (FLOOR if free else SOLID_FLOOR if room == active else QUIET_FLOOR) + material(room, lx, ly)
            values[x+y*WIDTH] = 1536+n
            if (x,y) in overlay:values[x+y*WIDTH+WIDTH*height] = 1536+overlay[x,y]
    return height, values


def rgba(rgb):
    return (*rgb, 255)


def subdued(rgb):
    return tuple((c*6+b*4)//10 for c, b in zip(rgb, (44, 51, 49)))


def tile_pixel(n, u, v):
    """Pixel colors for newly allocated B-sheet indices; none leaves legacy art."""
    if WALL <= n < QUIET_WALL + 16:
        quiet = n >= QUIET_WALL
        mask = n - (QUIET_WALL if quiet else WALL)
        cap, light, face, edge = (200, 188, 157), (228, 217, 188), (131, 120, 99), (73, 73, 65)
        # Horizontal wall reveals show the face, vertical ones show the cap.
        if mask & 5 and not mask & 10:
            c = edge if u in (0, 31) else light if u in (2, 3) else cap if u < 22 else face
        else:
            c = edge if v in (0, 31) else light if v in (3, 4) else cap if v < 21 else face
        return rgba(subdued(c) if quiet else c)
    if n in OVERLAYS:
        if v < 25:return (0, 0, 0, 0)
        c = (228,217,188) if v == 25 else (183,170,140) if v < 29 else (90,86,73)
        return rgba(subdued(c) if n == QUIET_PARTITION else c)
    if n in (THRESHOLD, QUIET_THRESHOLD):
        c = (88, 67, 51) if u in (13, 18) else (170, 132, 88) if 13 < u < 18 else (153, 135, 105)
        return rgba(subdued(c) if n == QUIET_THRESHOLD else c)
    if FLOOR <= n < QUIET_FLOOR+6 or SOLID_FLOOR <= n < SOLID_FLOOR+6:
        quiet = QUIET_FLOOR <= n < QUIET_FLOOR+6
        i = n - (QUIET_FLOOR if quiet else SOLID_FLOOR if n >= SOLID_FLOOR else FLOOR)
        grain = ((u*17+v*29+u*v*3) % 9)-4
        shades = ((158, 115, 76), (137, 104, 72), (184, 162, 130),
                  (147, 163, 127), (169, 185, 163), (128, 136, 130))
        c = tuple(x+grain for x in shades[i])
        if i in (0, 1):
            plank = 8 if i == 0 else 6
            if v%plank == 0 or (u+(v//plank)*11)%32 == 0:
                c = (100, 74, 53)
            elif (v//plank)%3 == 1:
                c = tuple(x+12 for x in c)
        elif i in (2, 5):
            if (u*7+v*13+u*v)%29 in (0, 1):
                c = (108, 101, 86) if i == 2 else (87, 98, 96)
            elif u == 0 or v == 0:
                c = (145, 127, 107) if i == 2 else (101, 111, 108)
        else:
            if u%16 == 0 or v%16 == 0:
                c = (111, 128, 108)
            elif (u//16+v//16)%2:
                c = tuple(x+20 for x in c)
        return rgba(subdued(c) if quiet else c)
    return None


def resident_pixel(u, v, row, step, guest=False):
    """A four-direction, three-frame silhouette readable at TV scale."""
    shadow, shoe = (47, 47, 42), (47, 40, 34)
    hair, skin = (54, 40, 30), (209, 154, 109)
    cloth, light = ((126, 76, 67), (166, 103, 84)) if guest else ((64, 94, 103), (100, 139, 142))
    trousers = (66, 57, 51)
    side = row in (1, 2)
    lean = -1 if row == 1 else 1 if row == 2 else 0
    if ((u-16)*2)**2 + ((v-29)*5)**2 < 230:
        c = (*shadow, 100)
    else:
        c = (0, 0, 0, 0)
    x = u-lean
    phase = step-1
    for leg, end in ((11, 29+phase), (17, 29-phase)):
        if leg <= x < leg+4 and 22 <= v <= end:
            c = rgba(shoe if v >= end-1 else trousers)
    if 9 <= x < 23 and 13 <= v < 23 and (not side or 11 <= x < 22):
        c = rgba(light if (v == 13 or x in (11, 12)) else cloth)
    if 7 <= x < 10 or 22 <= x < 25:
        if 15 <= v <= 21 + (phase if x < 16 else -phase):
            c = rgba(cloth if v < 19 else skin)
    if 10 <= x < 22 and 4 <= v < 14 and (6 <= v < 12 or 12 <= x < 20):
        c = rgba(hair if v <= 7 or row == 3 else skin)
        if row == 0 and x in (12, 19) and v == 10 or row == 1 and x == 11 and v == 10 or row == 2 and x == 20 and v == 10:
            c = rgba(shadow)
    return c


def bed_pixel(u, v):
    c = (0, 0, 0, 0)
    if 2 <= u < 62 and 2 <= v < 31:
        c = rgba((80, 58, 45))
    if 4 <= u < 60 and 5 <= v < 27:
        c = rgba((223, 210, 180) if v < 13 else (98, 124, 120))
        if 9 <= u < 29 and 7 <= v <= 10 or 35 <= u < 55 and 7 <= v <= 10:
            c = rgba((239, 226, 195))
        if 15 <= v < 27 and v % 4 == 0:
            c = rgba((122, 148, 138))
    if 47 <= u < 56 and 14 <= v < 26:
        c = rgba((153, 109, 77) if v%3 else (196, 149, 99))
    if 4 <= u < 60 and (v == 3 or v == 28):
        c = rgba((134, 99, 73))
    return c
