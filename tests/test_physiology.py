import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.thoughts import Thoughts
from imago_engine.ontology import Invalid

class PhysiologyTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=World(Path(self.tmp.name)/"world")
        self.n=0;self.commit(playable_apartment_operations())
        self.ctx={"controller":"neighbor.npc","principal":None,"generation":1}
        self.t=Thoughts(self.w)
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,ops):
        self.n+=1;return self.w.commit("req."+str(self.n),"operator",self.w.revision,ops,role="operator")
    def stack(self):return self.t.recent("neighbor.actor",context=self.ctx,role="adapter")
    def tick(self,minute,**needs):
        return self.commit([{"op":"time.advance","minute":minute},{"op":"life.tick","body":"neighbor.body","minute":minute,"needs":needs}])
    def influence(self,source,until):
        return {"op":"mind.influence","mind":"neighbor.mind","subject":"concept.water","source":source,
                "label":"Water","facts":[],"expires_minute":until}
    def test_threshold_and_recovery(self):
        self.tick(1,fatigue=80,thirst=90)
        rows=self.stack()
        self.assertEqual(rows[0]["subject"],"concept.water")
        self.assertTrue(rows[0]["temporary"])
        self.assertEqual(rows[1]["subject"],"concept.sleep")
        self.assertFalse(rows[1]["temporary"])
        self.tick(2,thirst=65)
        self.assertEqual(self.stack()[0]["subject"],"concept.water")
        self.tick(3,thirst=40,fatigue=30)
        self.assertNotIn("concept.water",[r["subject"] for r in self.stack()])
        self.assertIn("concept.sleep",[r["subject"] for r in self.stack()])
        history=self.w.history("neighbor.mind")
        self.assertTrue(any(c["op"]=="mind.expire" for e in history for op in e["changes"] for c in op.get("effects",[])))
    def test_multiple_sources_and_expiration(self):
        self.commit([self.influence("spell.a",3),self.influence("spell.b",5)])
        self.commit([{"op":"time.advance","minute":3}])
        self.assertEqual(self.stack()[0]["subject"],"concept.water")
        self.commit([{"op":"time.advance","minute":5}])
        self.assertNotIn("concept.water",[r["subject"] for r in self.stack()])
        self.assertTrue(any(c["op"]=="mind.expire" for e in self.w.history("neighbor.mind") for op in e["changes"] for c in op.get("effects",[])))
    def test_permanent_learning_and_stale_clock(self):
        self.commit([self.influence("spell.a",2)])
        self.commit([{"op":"mind.knowledge","mind":"neighbor.mind","subject":"concept.water","label":"Water","facts":[{"property":"function","value":"Drink."}]}])
        self.commit([{"op":"time.advance","minute":2}])
        self.assertFalse(self.stack()[0]["temporary"])
        with self.assertRaises(Invalid):self.commit([{"op":"time.advance","minute":1}])
        self.assertEqual(self.stack()[0]["subject"],"concept.water")
if __name__=="__main__":unittest.main()
