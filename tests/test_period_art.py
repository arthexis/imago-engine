import tempfile
import unittest
from pathlib import Path

from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.world import World
from probes.genesis import build_stock, period_art as art
from probes.genesis.map_contract import (
    HEIGHT, OX, OY, PERIOD_EVENTS, PERIOD_ROOMS, WIDTH, floor_cells,
)


class GenesisCutawayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.world = World(Path(tmp.name) / "world")
        self.addCleanup(self.world.close)
        self.world.commit("seed", "operator", 0, playable_apartment_operations(), role="operator")

    def period(self):
        self.world.commit("period", "operator", self.world.revision, [
            {"op": "period.setup", "actor": "sleeper.actor",
             "context": {"controller": "sleeper.npc", "principal": None, "generation": 1}},
        ], role="operator")

    def test_production_passability_matches_exact_canonical_static_floor(self):
        self.period()
        revision = self.world.revision
        for room in PERIOD_ROOMS:
            with self.subTest(room=room):
                h, data = build_stock.map_tiles(self.world, room)
                self.assertEqual(h, PERIOD_ROOMS[room][2]+2*OY)
                self.assertEqual(len(data), 4*WIDTH*h)
                expected = floor_cells(self.world, room, period=True)
                drawn = {(x,y) for y in range(h) for x in range(WIDTH)
                         if data[x+y*WIDTH]-1536 in art.WALKABLE}
                self.assertEqual(drawn, expected)
                self.assertLessEqual(set(data[WIDTH*h:2*WIDTH*h]), {0, *(1536+n for n in art.OVERLAYS)})
                self.assertEqual(data[2*WIDTH*h:], [0]*(2*WIDTH*h))
        self.assertEqual(self.world.revision, revision)

    def test_cutaways_show_the_same_neighboring_rooms_without_new_events(self):
        self.period()
        _, b = build_stock.map_tiles(self.world, "bedroom")
        _, l = build_stock.map_tiles(self.world, "living")
        _, c = build_stock.map_tiles(self.world, "landing")
        self.assertEqual(b[OX+3+(OY+2)*WIDTH]-1536, art.THRESHOLD)
        h = len(l)//(WIDTH*4)
        self.assertEqual([l[OX+x+(OY+4+h)*WIDTH] != 0 for x in range(5)], [True,False,True,False,True])
        self.assertEqual(b[OX+4+(OY+2)*WIDTH]-1536, art.QUIET_THRESHOLD)
        self.assertEqual(l[OX-1+(OY+2)*WIDTH]-1536, art.QUIET_THRESHOLD)
        self.assertEqual(l[OX+5+(OY+2)*WIDTH]-1536, art.QUIET_THRESHOLD)
        self.assertEqual(c[OX+(OY+12)*WIDTH]-1536, art.THRESHOLD)
        self.assertEqual([e[0] for e in PERIOD_EVENTS["landing"] if e[3]=="Door"],
                         ["door.entrance", "apartment.door.1", "apartment.door.2", "apartment.door.3"])

    def test_period_facades_are_display_only(self):
        self.period()
        h, data = build_stock.map_tiles(self.world, "living")
        self.assertEqual(data[OX+1+(OY-1)*WIDTH]-1536, art.WINDOW)
        self.assertEqual(data[OX+1+(OY+8)*WIDTH]-1536, art.SCREEN)
        self.assertIn(art.WINDOW, art.BLOCKING)
        self.assertIn(art.SCREEN, art.BLOCKING)
        self.assertEqual(data[OX+1+(OY+1+h)*WIDTH]-1536, art.LIGHT)
        self.assertEqual(art.tile_pixel(art.LIGHT,0,31)[3], 0)
        self.assertNotEqual(art.tile_pixel(art.WINDOW,6,10), art.tile_pixel(art.SCREEN,6,10))

    def test_legacy_fixture_tiles_and_assets_are_separate(self):
        h, old = build_stock.map_tiles(self.world, "bedroom", acceptance=True)
        self.assertEqual(h, HEIGHT)
        self.assertEqual(set(old), {0, 1536, 1537})
        legacy = dict(build_stock.assets())
        current = dict(build_stock.assets(period=True))
        self.assertEqual(set(current)-set(legacy), {"Graphics/Tilesets/ImagoCollision.png", "Graphics/Characters/$ImagoSideDoor.png", "Graphics/Characters/$ImagoSideDoorOpen.png"})
        for name in ("Graphics/Tilesets/ImagoFloor.png", "Graphics/Characters/$ImagoResident.png",
                     "Graphics/Characters/$ImagoBed.png"):
            self.assertNotEqual(legacy[name], current[name])
        self.assertEqual(current, dict(build_stock.assets(period=True)))
        self.assertNotEqual(art.resident_pixel(12,10,0,1), art.resident_pixel(12,10,3,1))
