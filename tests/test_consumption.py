import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.gameplay import Gameplay,known
from imago_engine.genesis_fixture import playable_apartment_operations,place
from imago_engine.consumption import live_items
from imago_engine.interactions import Interactions
from imago_engine.thoughts import Thoughts
from imago_engine.ontology import Invalid

class ConsumptionTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=World(Path(self.tmp.name)/"world")
        self.game=Gameplay(self.w);self.actor="sleeper.actor"
        self.ctx={"controller":"sleeper.npc","principal":None,"generation":1};self.n=0
        self.commit(playable_apartment_operations())
        self.commit(live_items(self.game,self.actor,self.ctx))
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,ops):
        self.n+=1;return self.w.commit("test."+str(self.n),"operator",self.w.revision,ops,role="operator")
    def act(self,action,target):
        self.n+=1;return self.game.execute("a."+str(self.n),self.actor,self.w.revision,{"action":action,"target":target},context=self.ctx,role="adapter")
    def test_watch_is_owned_and_tracks_simulation(self):
        self.assertEqual(self.game.inventory(self.actor),[{"id":"wristwatch","label":"Wristwatch"}])
        self.commit([{"op":"time.advance","minute":846}])
        before=self.w.revision
        self.assertIn("14:06",Interactions(self.game).look(self.actor,"wristwatch",context=self.ctx,role="adapter")["object"]["description"])
        self.assertEqual(self.w.revision,before)
        self.assertEqual(self.act("read","wristwatch")["outcome"]["message"],"14:06")
        with self.assertRaises(Invalid):
            Interactions(self.game).look("neighbor.actor","wristwatch",context={**self.ctx,"controller":"neighbor.npc"},role="adapter")
    def test_water_consumption_releases_temporary_thought(self):
        self.commit([place("sleeper.body","living",[3,2,0],[.6,.6,1.75],layer="inhabitants"),
            {"op":"time.advance","minute":1},{"op":"life.tick","body":"sleeper.body","minute":1,"needs":{"thirst":90}}])
        self.act("drink","water.bottle");self.assertEqual(known(self.w.entity("sleeper.body"),"life","thirst"),55)
        self.act("drink","water.bottle");self.assertEqual(known(self.w.entity("sleeper.body"),"life","thirst"),20)
        self.assertFalse(Thoughts(self.w).knows(self.actor,"concept.water",context=self.ctx,role="adapter"))
        self.act("drink","water.bottle")
        before=self.w.revision
        with self.assertRaises(Invalid):self.act("drink","water.bottle")
        self.assertEqual(self.w.revision,before)
    def test_food_and_npc_same_resolver(self):
        self.commit([{"op":"time.advance","minute":780},{"op":"life.tick","body":"neighbor.body","minute":780,"needs":{"hunger":80}}])
        self.commit([{"op":"simulation.step","minute":781}])
        self.assertEqual(known(self.w.entity("neighbor.body"),"life","hunger"),40)
        self.assertEqual(self.w.db.execute("SELECT portions FROM ordinary_consumables WHERE item='food.packet'").fetchone()[0],1)
if __name__=="__main__":unittest.main()
