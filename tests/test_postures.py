import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.gameplay import Gameplay
from imago_engine.interactions import Interactions
from imago_engine.postures import Postures
from imago_engine.genesis_fixture import playable_apartment_operations,create,place
from imago_engine.ontology import Invalid

class PostureTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"world"
        self.w=World(self.path);self.g=Gameplay(self.w)
        self.actor="sleeper.actor";self.ctx={"controller":"sleeper.npc","principal":None,"generation":1}
        self.commit("seed",playable_apartment_operations())
    def tearDown(self):
        self.w.close();self.tmp.cleanup()
    def commit(self,req,ops):
        return self.w.commit(req,"operator",self.w.revision,ops,role="operator")
    def act(self,req,action,**kw):
        return self.g.execute(req,self.actor,self.w.revision,{"action":action,**kw},
                              context=self.ctx,role="adapter")
    def p(self):
        return self.g.g.placement("sleeper.body")
    def state(self):
        return Postures(self.g).state(self.p())
    def test_lying_replay_and_stand(self):
        before=self.p()
        menu=Interactions(self.g).menu(self.actor,"bed",context=self.ctx,role="adapter")
        self.assertIn("lie",[c["intent"]["action"] for c in menu["commands"]])
        base=self.w.revision
        r=self.act("lie","lie",target="bed")
        self.assertEqual(r["outcome"]["posture"]["stance"],"lying")
        self.assertEqual(self.p()["position"][2],.6)
        self.assertTrue(self.g.execute("lie",self.actor,base,{"action":"lie","target":"bed"},
            context=self.ctx,role="adapter")["duplicate"])
        with self.assertRaises(Invalid):self.act("move","move",position=[1,2,.6])
        with self.assertRaises(Invalid):self.commit("bedmove",[place("bed","bedroom",[.5,.6,0],[2,1,.6])])
        self.w.close();self.w=World(self.path);self.g=Gameplay(self.w)
        self.assertEqual(self.state()["support"],"bed")
        self.act("stand","stand")
        self.assertEqual(self.p(),before)
        self.assertEqual(self.state()["stance"],"standing")
    def test_crouch_pass_under_and_block_stand(self):
        self.commit("approach",[place("sleeper.body","living",[2.4,.7,0],[.6,.6,1.75],layer="inhabitants")])
        original=self.state()["eye_height"]
        with self.assertRaises(Invalid):self.act("walk","move",position=[1.3,.7,0])
        self.act("crouch","crouch")
        self.assertLess(self.state()["eye_height"],original)
        self.assertEqual(self.state()["reach"],.75)
        self.assertEqual(self.state()["eye_z"],self.state()["eye_height"])
        self.act("crawl","move",position=[1.3,.7,0])
        rev=self.w.revision
        with self.assertRaises(Invalid):self.act("blocked","stand")
        self.assertEqual(self.w.revision,rev)
        self.assertEqual(self.state()["stance"],"crouched")
        self.act("exit","move",position=[2.4,.7,0])
        self.act("stand","stand")
        self.assertEqual(self.p()["dimensions"],[.6,.6,1.75])
        self.assertEqual(self.p()["position"],[2.4,.7,0])
    def test_sitting_and_blocked_exit(self):
        self.commit("test.chair",[create("test.chair","furniture"),
            place("test.chair","bedroom",[2.4,2.8,0],[.7,.7,.45]),
            {"op":"ordinary.present","id":"test.chair","label":"Chair","portable":False},
            {"op":"ordinary.surface","id":"test.chair","profile":"seat"},
            place("sleeper.body","bedroom",[2.4,2,0],[.6,.6,1.75],layer="inhabitants")])
        self.act("sit","sit",target="test.chair")
        self.assertEqual(self.state()["stance"],"seated")
        self.assertEqual(self.p()["position"][2],.45)
        self.commit("obstruction",[create("block","object"),
            place("block","bedroom",[2.4,2,0],[.6,.6,.6])])
        rev=self.w.revision
        with self.assertRaises(Invalid):self.act("stand","stand")
        self.assertEqual(self.w.revision,rev)
        self.assertEqual(self.state()["support"],"test.chair")
    def test_look_under_respects_visibility_and_authority(self):
        self.commit("approach",[place("sleeper.body","living",[2.4,.7,0],[.6,.6,1.75],layer="inhabitants"),
            create("coin","object"),place("coin","living",[1.6,.9,0],[.08,.08,.02],solid=False,size=5),
            {"op":"ordinary.present","id":"coin","label":"Coin","portable":False},
            create("hidden","object"),place("hidden","living",[1.7,1,0],[.08,.08,.02],solid=False,size=5)])
        po=Postures(self.g)
        with self.assertRaises(Invalid):po.look_under(self.actor,"table",context=self.ctx,role="adapter")
        self.act("crouch","crouch")
        rev=self.w.revision
        result=po.look_under(self.actor,"table",context=self.ctx,role="adapter")
        self.assertEqual(result["visible"],[{"id":"coin","label":"Coin"}])
        self.assertEqual(result["clearance_height"],.72)
        self.assertEqual(self.w.revision,rev)
        with self.assertRaises(Invalid):po.look_under(self.actor,"table",context=self.ctx,role="player")

if __name__=="__main__":unittest.main()
