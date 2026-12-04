"""Original Genesis cutaway art. The metric rooms still own all gameplay."""
from imago_engine.geometry import Geometry, vector
from probes.genesis.map_contract import OX, OY, PERIOD_ROOMS, WIDTH, floor_cells

ROOMS = tuple(PERIOD_ROOMS)
FLOOR, QUIET_FLOOR = 13, 19
WALL, QUIET_WALL = 32, 48
THRESHOLD, QUIET_THRESHOLD = 64, 65
SOLID_FLOOR = 66
PARTITION, QUIET_PARTITION = 72, 73
LIGHT = 74
OVERLAYS = frozenset((PARTITION, QUIET_PARTITION, LIGHT))
WINDOW, SCREEN, KNIFE_EDGE, LANDING_MOSAIC = 76, 77, 78, 79
QUIET_WINDOW, QUIET_SCREEN, QUIET_EDGE, QUIET_MOSAIC = 80, 81, 82, 83
FACADES = frozenset(range(WINDOW, QUIET_MOSAIC+1))
WALKABLE = frozenset(list(range(FLOOR, FLOOR + 6)) + [THRESHOLD])
BLOCKING = frozenset(
    list(range(QUIET_FLOOR, QUIET_FLOOR + 6)) + list(range(WALL, QUIET_WALL + 16))
    + [QUIET_THRESHOLD] + list(range(SOLID_FLOOR, SOLID_FLOOR + 6)) + list(FACADES)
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
    cells, overlay, facade = {}, {}, {}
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
        # Exterior finish only: rhythmic glazing toward the habitable rooms,
        # a screened service bay by the kitchen, and exposed circulation ends.
        # These cells have no frame, access, or interactive target.
        if room in ("bedroom", "living"):
            quiet = 4 if room != active else 0
            for x in range(w):
                facade[OX+dx+x, OY+dy-1] = (WINDOW if 0 < x < w-1 else KNIFE_EDGE) + quiet
            for x in range(1, w-1):
                if room == active:
                    overlay[OX+x, OY+1] = LIGHT
            if room == "living":
                for x in range(3):
                    facade[OX+dx+x, OY+dy+h] = SCREEN + quiet
        if room == "landing":
            for y in range(h):
                if y not in (4, 12):
                    facade[OX+dx+w, OY+dy+y] = LANDING_MOSAIC + (4 if room != active else 0)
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
                n = facade.get((x,y))
                if n is None:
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
    if n == LIGHT:
        # A small pane-shaped wash. It does not encode simulated illumination.
        if v >= 20 or not 3 + v//4 <= u <= 28 or u in (11,20):
            return (0,0,0,0)
        return (250,230,167,100-v*3)
    if n in FACADES:
        variant = (n-WINDOW)%4
        if variant == 0:
            # Painted metal sash, pale concrete sill, cool sky beyond.
            if v <= 5 or v >= 25:
                c = (112,110,96) if v in (0,30,31) else (224,216,188)
            elif u in (0,1,15,16,30,31) or v in (7,16,24):
                c = (68,83,78)
            else:
                c = (145,178,172) if v < 14 else (112,145,148)
                if (u+v*2)%19==0:c=(179,203,187)
        elif variant == 1:
            # Perforated block celosía, not either a window portal or a patio map.
            if v in (0,1,29,30,31):
                c = (151,140,118)
            else:
                a,b=(u+(v//8)*4)%8,v%8
                c = (52,61,56) if 1 < a < 6 and 1 < b < 6 else (177,100,72) if b==1 or a==1 else (135,72,51)
        elif variant == 2:
            c = (213,202,172) if v < 7 or v > 23 else (139+((u//4+v//4)%2)*8,76,56)
            if v in (9,16,23) or (u+(v//7%2)*4)%8 == 0 and 8 <= v <= 23:
                c = (110,82,65)
        else:
            c = (146,145,128) if v < 5 else (55,61,58) if u%4 == 0 or v%4 == 0 else (68+(u*v)%15,73+(u*v)%12,66+(u*v)%14)
        return rgba(subdued(c) if n >= QUIET_WINDOW else c)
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


BED_HEIGHT_PX_PER_METRE = 12
LYING_PIVOT_Y = 16


def resident_lying_pixel(u, v):
    # Reuse the resident's actual hair, face, clothing and shoes. Render the
    # standing silhouette head-left, stretched to the 1.75 m resting length.
    source_y = 4 + (u - 4) * 26 // 56
    source_x = 7 + (v - 10) * 18 // 13
    if not (4 <= u < 60 and 10 <= v < 23):
        return (0, 0, 0, 0)
    # The translucent floor shadow would incorrectly float over the sheets.
    pixel = resident_pixel(source_x, source_y, 0, 1)
    return pixel if pixel[3] == 255 else (0, 0, 0, 0)


def bed_pixel(u, v):
    c = (0, 0, 0, 0)
    if 2 <= u < 62 and 2 <= v < 31:
        c = rgba((80, 58, 45))
    if 4 <= u < 60 and 3 <= v < 27:
        c = rgba((223, 210, 180) if u < 20 else (98, 124, 120))
        if 5 <= u < 19 and 4 <= v < 19:
            c = rgba((239, 226, 195))
        if u >= 20 and v % 4 == 0:
            c = rgba((122, 148, 138))
    if 4 <= u < 60 and v == 28:
        c = rgba((134, 99, 73))
    return c


def sofa_pixel(u, v):
    """Slim, squared modernist oak frame with green woven upholstery."""
    if not 4 <= u < 27 or not 2 <= v < 31:
        return (0,0,0,0)
    if u in (4,5,25,26) or v in (2,3,29,30):
        return rgba((108,73,46) if (u+v)%3 else (153,108,68))
    if u < 10:
        return rgba((65,89,74) if u < 9 else (102,123,93))
    if v in (7,16,25):
        return rgba((70,91,74))
    g=(u*3+v)%7
    return rgba((107+g,126+g,91+g))
