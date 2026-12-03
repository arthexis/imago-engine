import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.gameplay import Gameplay
from imago_engine.genesis_fixture import playable_apartment_operations,create,place
from imago_engine.posture import state
from imago_engine.ontology import Invalid
from probes.genesis.context_bridge import Bridge

class PostureTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.w=World(self.root/"world");self.game=Gameplay(self.w)
        self.w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
        self.ctx={"controller":"sleeper.npc","principal":None,"generation":1}
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def act(self,req,**intent):
        return self.game.execute(req,"sleeper.actor",self.w.revision,intent,context=self.ctx,role="adapter")
    def pose(self,req,pose):return self.act(req,action="posture",pose=pose)
    def test_occupancy_and_recovery(self):
        initial=self.game.g.placement("sleeper.body")
        self.pose("crouch","crouching")
        self.assertEqual(self.game.g.placement("sleeper.body")["dimensions"],[.6,.6,1.05])
        self.act("walk",action="move",position=[2,2,0])
        self.pose("sit","sitting")
        with self.assertRaises(Invalid):self.act("move.sitting",action="move",position=[1,2,0])
        self.pose("stand","standing")
        self.act("back",action="move",position=[1,2,0])
        base=self.w.revision
        self.pose("lie","lying")
        self.assertEqual(self.game.g.placement("sleeper.body")["dimensions"],[1.75,.6,.35])
        self.assertEqual(self.game.g.placement("sleeper.body")["size_scaled"],initial["size_scaled"])
        self.assertTrue(self.game.execute("lie","sleeper.actor",base,{"action":"posture","pose":"lying"},context=self.ctx,role="adapter")["duplicate"])
        with self.assertRaises(Invalid):self.act("move.lying",action="move",position=[2,2,0])
        self.w.close();self.w=World(self.root/"world");self.game=Gameplay(self.w)
        self.assertEqual(state(self.w,"sleeper.body"),"lying")
        self.pose("rise","standing")
        self.assertEqual(self.game.g.placement("sleeper.body")["dimensions"],initial["dimensions"])
    def test_ceiling_and_blocked_horizontal_pose(self):
        self.pose("crouch","crouching")
        self.w.commit("beam","operator",self.w.revision,[create("beam","object"),place("beam","bedroom",[2,2,1.2],[.7,.7,.3],layer="overhead")],role="operator")
        self.act("under",action="move",position=[2,2,0])
        rev=self.w.revision
        with self.assertRaises(Invalid):self.pose("blocked","standing")
        self.assertEqual(self.w.revision,rev)
        self.assertEqual(state(self.w,"sleeper.body"),"crouching")
        self.act("out",action="move",position=[1,2,0])
        self.pose("rise","standing")
        with self.assertRaises(Invalid):self.act("walk.upright",action="move",position=[3,2,0])
        self.pose("lower","crouching")
        self.act("near",action="move",position=[3,2,0])
        self.pose("rise.near","standing")
        with self.assertRaises(Invalid):self.pose("wall","lying")
        self.assertEqual(state(self.w,"sleeper.body"),"standing")
    def test_menu_and_projection(self):
        mail=self.root/"mail";mail.mkdir(mode=0o700)
        b=Bridge(self.w,mail,"sleeper.actor",self.ctx,native_map=True)
        def send(n,verb,target,base=0):
            return b.process(f"IMAGOC1 {b.runtime} {n} {base} {verb} {target}\n".encode())
        m=send(1,"groundmenu","right.here")
        self.assertIn(b"crouching ",m);self.assertIn(b"sitting ",m);self.assertIn(b"lying ",m)
        self.assertNotIn(b"standing ",m)
        self.assertIn(b"error",send(2,"lying","ground.bedroom.2.2",1))
        self.assertIn(b"MAP 1 6 5 0 0 1 2",send(3,"sitting","ground.bedroom.1.2",1))
        self.assertIn(b"error",send(4,"move","right",2))
        self.assertIn(b"standing ",send(5,"groundmenu","right.here"))
        self.assertIn(b"MAP 1 6 5 0 0 1\n",send(6,"standing","ground.bedroom.1.2",2))
        self.assertEqual(self.w.revision,3)
if __name__=="__main__":unittest.main()
