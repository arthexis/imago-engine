import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.gameplay import Gameplay
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.premonitions import Premonitions
from imago_engine.ontology import Invalid

class PremonitionTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"world"
        self.w=World(self.path);self.n=0
        self.commit(playable_apartment_operations())
        self.commit([{"op":"time.advance","minute":1319}])
        self.ctx={"controller":"neighbor.npc","principal":None,"generation":1}
        self.game=Gameplay(self.w)
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,ops):
        self.n+=1
        return self.w.commit("test."+str(self.n),"operator",self.w.revision,ops,role="operator")
    def forecast(self,id="vision",minute=1350):
        return self.commit([{"op":"fate.premonition","id":id,"owner":"sleeper.actor","target":"neighbor.actor","minute":minute}])
    def visions(self):return Premonitions(self.w).list("sleeper.actor",role="operator")
    def tick(self,minute):
        self.commit([{"op":"time.advance","minute":minute}])
        self.game.execute("routine."+str(minute),"neighbor.actor",self.w.revision,
                {"action":"routine","minute":minute},context=self.ctx,role="adapter")
    def test_projection_isolation_and_matching(self):
        old=self.w.revision
        # Compare whole current simulation tables; only Fate and owner Time
        # bookkeeping may change. No speculative movements/history persist.
        before=self.game.g.placement("neighbor.body")
        stack=[tuple(r) for r in self.w.db.execute("SELECT * FROM mind_stack ORDER BY mind,position")]
        door=self.w.entity("door.bedroom")
        self.forecast()
        v=self.visions()[0]
        self.assertEqual(v["origin_revision"],old)
        self.assertEqual(v["prediction"]["posture"],"lying")
        self.assertEqual(v["prediction"]["frame"],"bedroom")
        self.assertEqual(self.w.revision,old+1)
        self.assertEqual(self.game.g.placement("neighbor.body"),before)
        self.assertEqual(self.w.entity("door.bedroom"),door)
        self.assertEqual(self.w.db.execute("SELECT minute FROM simulation_clock").fetchone()[0],1319)
        self.assertEqual([tuple(r) for r in self.w.db.execute("SELECT * FROM mind_stack ORDER BY mind,position")],stack)
        self.assertIsNone(self.w.db.execute("SELECT last_minute FROM npc_routines WHERE actor='neighbor.actor'").fetchone()[0])
        for minute in range(1320,1351):self.tick(minute)
        self.commit([{"op":"fate.compare","id":"vision"}])
        self.assertEqual(self.visions()[0]["status"],"matched")
        self.assertEqual(self.visions()[0]["prediction"],v["prediction"])
    def test_intervention_and_durable_divergence(self):
        self.forecast()
        original=self.visions()[0]["prediction"]
        self.commit([{"op":"unlink","source":"neighbor.actor","kind":"home","target":"bedroom"}])
        for minute in range(1320,1351):self.tick(minute)
        self.commit([{"op":"fate.compare","id":"vision"}])
        self.w.close();self.w=World(self.path)
        v=self.visions()[0]
        self.assertEqual(v["status"],"diverged")
        self.assertEqual(v["prediction"],original)
        self.assertNotEqual(v["observed"],original)
    def test_future_budget_and_no_premature_comparison(self):
        old=self.w.revision
        with self.assertRaises(Invalid):self.forecast(minute=old+100000)
        self.assertEqual(self.w.revision,old)
        self.forecast()
        with self.assertRaises(Invalid):self.commit([{"op":"fate.compare","id":"vision"}])
        self.assertEqual(self.visions()[0]["status"],"pending")
        self.commit([{"op":"time.advance","minute":1351}])
        self.commit([{"op":"fate.compare","id":"vision"}])
        self.assertEqual(self.visions()[0]["status"],"unverified")
    def test_next_day_afternoon(self):
        self.forecast(minute=1440+14*60)
        self.assertEqual(self.visions()[0]["target_minute"],2280)
        self.assertEqual(self.visions()[0]["status"],"pending")
        self.assertEqual(self.w.db.execute("SELECT minute FROM simulation_clock").fetchone()[0],1319)
if __name__=="__main__":unittest.main()
