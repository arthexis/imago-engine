import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.workbench_inspect import inspect_world


class WorkbenchInspectTests(unittest.TestCase):
    def test_existing_world_only_and_no_revision_change(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "world.db"
            with self.assertRaises(FileNotFoundError):
                inspect_world(path)
            self.assertFalse(path.exists())
            w = World(path)
            try:
                w.commit("seed", "operator", 0, playable_apartment_operations(), role="operator")
                result = inspect_world(path, limit=1)
                self.assertEqual(result["revision"], 1)
                self.assertGreater(result["entities"], 0)
                self.assertGreater(result["placements"], 0)
                self.assertEqual(result["events"][0]["revision"], 1)
                self.assertEqual(w.revision, 1)
                self.assertEqual(inspect_world(path, after=1)["events"], [])
                with self.assertRaises(ValueError):
                    inspect_world(path, limit=101)
            finally:
                w.close()
