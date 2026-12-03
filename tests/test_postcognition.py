import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.gameplay import Gameplay
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.ontology import Invalid

class PostcognitionTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"world"
        self.w=World(self.path);self.n=0
        self.commit(playable_apartment_operations())
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,ops):
        self.n+=1
        return self.w.commit("p."+str(self.n),"operator",self.w.revision,ops,role="operator")
    def advance(self,minute):self.commit([{"op":"time.advance","minute":minute}])
    def see(self,minute):
        return self.commit([{"op":"time.postcognition","owner":"sleeper.actor","target":"neighbor.actor",
                            "minute":minute}])["changes"][0]["after"]
    def test_established_event_uses_ledger(self):
        self.advance(780)
        game=Gameplay(self.w)
        game.execute("routine.780","neighbor.actor",self.w.revision,{"action":"routine","minute":780},
                     context={"controller":"neighbor.npc","principal":None,"generation":1},role="adapter")
        self.advance(781)
        result=self.see(780)
        self.assertEqual(result["source"],"ledger")
        self.assertTrue(any(e["change"]["op"]=="ordinary.action" for e in result["events"]))
        self.assertEqual(self.w.db.execute("SELECT COUNT(*) FROM time_past_slices").fetchone()[0],0)
        self.assertEqual(self.see(780),result)
    def test_gap_materialized_once_and_present_unchanged(self):
        self.advance(780);self.advance(790)
        before=Gameplay(self.w).g.placement("neighbor.body")
        result=self.see(785)
        self.assertEqual(result["source"],"reconstructed")
        self.assertEqual(result["state"]["frame"],"living")
        self.assertEqual(result["state"]["routine"],"idle")
        self.assertEqual(self.w.db.execute("SELECT COUNT(*) FROM time_past_slices").fetchone()[0],9)
        self.assertEqual(Gameplay(self.w).g.placement("neighbor.body"),before)
        self.assertEqual(self.w.db.execute("SELECT minute FROM simulation_clock").fetchone()[0],790)
        self.assertIsNone(self.w.db.execute("SELECT last_minute FROM npc_routines").fetchone()[0])
        self.w.close();self.w=World(self.path)
        self.assertEqual(self.see(785),result)
        self.assertEqual(self.see(786)["established_revision"],result["established_revision"])
    def test_incompatible_gap_remains_indeterminate(self):
        self.advance(1319);self.advance(1350)
        self.assertEqual(self.see(1330)["status"],"indeterminate")
        self.assertEqual(self.w.db.execute("SELECT COUNT(*) FROM time_past_slices").fetchone()[0],0)
    def test_no_future_or_rewrite(self):
        self.advance(780);self.advance(790);self.see(785)
        with self.assertRaises(Invalid):self.see(791)
        with self.assertRaises(Invalid):
            Gameplay(self.w).execute("late","neighbor.actor",self.w.revision,{"action":"routine","minute":785},
                context={"controller":"neighbor.npc","principal":None,"generation":1},role="adapter")
        self.assertEqual(self.see(785)["source"],"reconstructed")
    def test_preorigin_with_compatible_seed(self):
        # Independent world whose reviewed schedule is idle around midnight.
        self.w.close();self.path=Path(self.tmp.name)/"pre";self.w=World(self.path)
        ops=playable_apartment_operations()
        for op in ops:
            if op["op"]=="ordinary.schedule":
                op["sleep_start"]=100;op["wake_start"]=200
        self.commit(ops)
        result=self.see(-30)
        self.assertEqual(result["source"],"reconstructed")
        self.assertEqual(result["state"]["routine"],"idle")
        self.assertEqual(self.w.db.execute("SELECT minute FROM simulation_clock").fetchone()[0],0)
if __name__=="__main__":unittest.main()
