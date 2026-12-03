import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.gameplay import Gameplay,known
from imago_engine.simulation import Simulation
from imago_engine.premonitions import Premonitions
from imago_engine.ontology import Invalid

class SimulationTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=World(Path(self.tmp.name)/"world");self.n=0
        self.commit(playable_apartment_operations())
        self.commit([{"op":"time.advance","minute":1319},{"op":"simulation.enable"}])
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,ops):
        self.n+=1;return self.w.commit("sim."+str(self.n),"operator",self.w.revision,ops,role="operator")
    def tick(self,minute):return self.commit([{"op":"simulation.step","minute":minute}])
    def test_shared_forecast_and_live(self):
        self.commit([{"op":"fate.premonition","id":"vision","owner":"sleeper.actor","target":"neighbor.actor","minute":1350}])
        before=Simulation(self.w).minute()
        self.assertEqual(before,1319)
        self.assertIsNone(known(self.w.entity("neighbor.body"),"life","fatigue"))
        for minute in range(1320,1351):self.tick(minute)
        self.assertGreater(known(self.w.entity("sleeper.body"),"life","fatigue"),0)
        self.commit([{"op":"fate.compare","id":"vision"}])
        self.assertEqual(Premonitions(self.w).list("sleeper.actor",role="operator")[0]["status"],"matched")
        self.assertEqual(Gameplay(self.w).g.placement("sleeper.body")["frame"],"bedroom")
    def test_step_atomic_and_history(self):
        old=self.w.revision
        with self.assertRaises(Invalid):self.tick(1321)
        self.assertEqual(self.w.revision,old)
        self.tick(1320)
        self.assertEqual(Simulation(self.w).minute(),1320)
        with self.assertRaises(Invalid):self.tick(1320)
        self.assertTrue(any(c["op"]=="simulation.step" for e in self.w.history("neighbor.actor") for c in e["changes"]))
if __name__=="__main__":unittest.main()
