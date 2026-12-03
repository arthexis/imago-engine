import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.gameplay import Gameplay
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.ontology import Invalid

class RoutinesTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"world"
        self.w=World(self.path);self.game=Gameplay(self.w)
        self.commit("seed",playable_apartment_operations())
        self.actor="neighbor.actor";self.ctx={"controller":"neighbor.npc","principal":None,"generation":1}
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,req,ops):return self.w.commit(req,"operator",self.w.revision,ops,role="operator")
    def step(self,m):
        return self.game.execute("minute."+str(m),self.actor,self.w.revision,{"action":"routine","minute":m},context=self.ctx,role="adapter")["outcome"]["routine"]
    def move(self,req,pos,actor=None,ctx=None):
        return self.game.execute(req,actor or self.actor,self.w.revision,{"action":"move","position":pos},context=ctx or self.ctx,role="adapter")
    def test_home_sleep_route(self):
        self.assertEqual(self.step(780)["state"],"idle")
        goal=self.step(1320)
        self.assertEqual((goal["state"],goal["target"]),("approach_portal","door.bedroom"))
        self.move("approach.1",[1,2.5,0]);self.move("approach.2",[0,2,0])
        self.assertEqual(self.step(1321)["state"],"open")
        self.assertEqual(self.step(1322)["state"],"traverse")
        self.assertEqual(self.game.view(self.actor,context=self.ctx,role="adapter")["frame"],"bedroom")
        # The default landing position is already within the 1 m reach of bed.
        self.assertEqual(self.step(1323)["state"],"resting")
        self.move("away",[3,3.5,0])
        self.assertEqual(self.step(1324)["state"],"approach_sleep_place")
        self.move("bed.1",[3,2,0])
        self.assertEqual(self.step(1325)["state"],"resting")
        self.w.close();self.w=World(self.path);self.game=Gameplay(self.w)
        self.assertEqual(self.step(1440+420)["state"],"idle")
    def test_changed_home_and_no_home(self):
        self.assertEqual(self.step(1320)["target"],"door.bedroom")
        mind=self.w.entity("neighbor.mind")
        self.commit("change.home",[{"op":"unlink","source":self.actor,"kind":"home","target":"bedroom"},
            {"op":"link","source":self.actor,"kind":"home","target":"landing"}])
        self.assertEqual(self.step(1321)["target"],"door.entrance")
        self.assertEqual(self.w.entity("neighbor.mind"),mind)
        self.commit("remove.home",[{"op":"unlink","source":self.actor,"kind":"home","target":"landing"}])
        self.assertEqual(self.step(1322)["state"],"no_home")
        with self.assertRaises(Invalid):self.step(1321)
    def test_player_routine_denied(self):
        self.commit("sleeper.schedule",[{"op":"ordinary.schedule","actor":"sleeper.actor","sleep_start":1320,"wake_start":420},
          {"op":"embodiment.claim","actor":"sleeper.actor","controller":"player.ctrl","principal":"account","generation":1}])
        self.actor="sleeper.actor";self.ctx={"controller":"player.ctrl","principal":"account","generation":2}
        rev=self.w.revision
        with self.assertRaises(Invalid):self.step(1320)
        self.assertEqual(self.w.revision,rev)
if __name__=="__main__":unittest.main()
