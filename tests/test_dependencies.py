import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.ontology import Invalid,property_value
from imago_engine.compiler import propose
from imago_engine.casting import Casting
from imago_engine.dependencies import footprint,related,verify
from imago_engine.library import Library
from imago_engine.representation import seed_door_library,PATTERN

class Dependencies(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name)
        self.w=World(root/"world.db")
        self.l=Library(root/"library.db")
        seed_door_library(self.l)
        self.w.commit("seed","actor",0,[self.l.instantiate(PATTERN,"door"),
            {"op":"create","id":"room","kind":"area"},{"op":"create","id":"lock","kind":"lock"},
            {"op":"link","source":"room","kind":"contains","target":"door"},
            {"op":"link","source":"lock","kind":"part_of","target":"door"},
            {"op":"link","source":"door","kind":"destination","target":"room"}],role="operator")
    def tearDown(self):
        self.l.close();self.w.close();self.tmp.cleanup()
    def test_direct_and_transitive_are_distinct(self):
        f=footprint(self.w.db,["time.rate"])
        self.assertEqual(f["direct_dependencies"],[{"signal":"time.rate","subsystem":"local_clocks","kind":"consequence"}])
        self.assertIn(["local_clocks","movement"],f["transitive_edges"])
        self.assertIn({"id":"collision","status":"planned"},f["potential_subsystems"])
        self.assertNotIn({"id":"music","status":"planned"},f["potential_subsystems"])
        self.assertEqual(footprint(self.w.db,["future.unknown"])["unmapped_signals"],["future.unknown"])
        self.assertEqual(self.w.revision,1)
    def test_preview_binding_and_actual_scope(self):
        c=Casting(self.w,self.l)
        p=c.preview("crack door",actor="actor",role="operator")
        f=p["dependency_impact"]
        self.assertEqual(f["signals"],["matter.condition"])
        self.assertEqual(f["direct_subjects"],["door"])
        self.assertEqual(len(p["operations"]),1)
        self.assertIn({"id":"sprite_projection","status":"partial"},f["potential_subsystems"])
        self.assertEqual(f["registry_hash"],verify(self.w.db))
        r=c.cast(p["preview_id"],actor="actor",role="operator")
        self.assertEqual(r["revision"],2)
        self.assertEqual(len(r["changes"]),1)
        self.assertEqual(self.w.entity("lock")["aspects"]["time"]["properties"]["modified_revision"]["value"],1)
    def test_no_op_or_gap_not_a_write(self):
        for text in ("history of door","make lock brittle enough to break by hand","make door lead to room"):
            p=propose(self.w,text,self.l)
            self.assertEqual(p["dependency_impact"]["signals"],[])
            self.assertFalse(p["dependency_impact"]["ledger_required"])
    def test_graph_limits_and_cycles(self):
        g=related(self.w.db,"door",kinds=["contains","part_of","destination"],depth=4)
        self.assertEqual(g["nodes"],[{"id":"lock","distance":1},{"id":"room","distance":1}])
        self.assertEqual(len(g["edges"]),3)
        self.assertFalse(g["truncated"])
        small=related(self.w.db,"door",kinds=["contains","part_of","destination"],max_nodes=1)
        self.assertTrue(small["truncated"])
        self.assertEqual(len(small["nodes"]),1)
        self.assertEqual(related(self.w.db,"door",kinds=["part_of"],direction="out")["nodes"],[])
        with self.assertRaises(Invalid):related(self.w.db,"door",kinds=["unknown"])
    def test_registry_tamper_fails_closed(self):
        c=Casting(self.w,self.l)
        p=c.preview("crack door",actor="actor",role="operator")
        self.w.db.execute("UPDATE subsystems SET status='implemented' WHERE id='music'")
        with self.assertRaises(Invalid):c.cast(p["preview_id"],actor="actor",role="operator")
        self.assertEqual(self.w.revision,1)

if __name__=="__main__":unittest.main()
