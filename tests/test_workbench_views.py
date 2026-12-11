import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.library import Library
from imago_engine.workbench_inspect import inspect_world


class WorkbenchViewsTests(unittest.TestCase):
    def test_views_fenced_and_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            world, library = Path(d)/"world.db", Path(d)/"library.db"
            w=World(world)
            lib=Library(library)
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                lib.register_pattern("fixture.pattern","book",{})
                digest=lib.register_variant("fixture.pattern",{"shape":"test"},"sprite","fixture",b"synthetic",
                                            provenance="synthetic test",license="PolyForm-Noncommercial-1.0.0")
                for view in ("entities","frames","placements","portals"):
                    page=inspect_world(world,view=view,limit=1,revision=1)
                    self.assertEqual(page["revision"],1)
                    self.assertEqual(len(page["items"]),1)
                    self.assertTrue(page["has_more"])
                    second=inspect_world(world,view=view,limit=1,offset=page["next_offset"],revision=1)
                    self.assertNotEqual(page["items"],second["items"])
                self.assertEqual(inspect_world(world,view="clock")["minute"],0)
                ledger=inspect_world(world,view="ledger")
                self.assertEqual(ledger["items"][0]["revision"],1)
                self.assertNotIn("request_id",ledger["items"][0])
                self.assertFalse(inspect_world(world,view="assets")["library_configured"])
                assets=inspect_world(world,view="assets",library=library)
                self.assertEqual(assets["items"][0]["hash"],digest)
                self.assertEqual(assets["items"][0]["bytes"],9)
                self.assertNotIn("data",assets["items"][0])
                self.assertEqual(assets["library_snapshot"],"independent")
                for args in ({"view":"unknown"},{"offset":-1},{"view":"clock","offset":1},
                             {"view":"entities","after":1},{"view":"entities","revision":0},
                             {"view":"ledger","after":True},{"view":"frames","offset":100001}):
                    with self.assertRaises(ValueError):inspect_world(world,**args)
                with self.assertRaises(FileNotFoundError):inspect_world(world,view="assets",library=Path(d)/"missing")
                self.assertFalse((Path(d)/"missing").exists())
                self.assertEqual(w.revision,1)
                self.assertEqual(lib.asset(digest),b"synthetic")
            finally:
                lib.close()
                w.close()
