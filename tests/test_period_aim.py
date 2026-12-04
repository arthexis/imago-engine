import math
import tempfile
import unittest
from pathlib import Path

from imago_engine.genesis_fixture import playable_apartment_operations, place
from imago_engine.gameplay import bounds, center
from imago_engine.postures import eye
from imago_engine.world import World
from probes.genesis.context_bridge import Bridge, hx


class PeriodAimTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.w=World(root/"world")
        self.addCleanup(self.w.close)
        self.w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
        mail=root/"mail";mail.mkdir(mode=0o700)
        self.ctx={"controller":"sleeper.npc","principal":None,"generation":1}
        self.b=Bridge(self.w,mail,"sleeper.actor",self.ctx,native_map=True)
        self.n=0

    def send(self,verb,target):
        self.n+=1
        return self.b.process(f"IMAGOC1 {self.b.runtime} {self.n} 0 {verb} {target}\n".encode())

    def place(self,x,y):
        self.w.commit("move.test."+str(self.w.revision),"operator",self.w.revision,[
            place("sleeper.body","bedroom",[x,y,0],[.6,.6,1.75],layer="inhabitants")
        ],role="operator")

    def aim_at(self,target):
        game=self.b.game
        g=game.g
        x,y,_=eye(self.w.db,g.placement("sleeper.body"))
        cx,cy,_=center(bounds(g.placement(target)))
        angle=round(math.atan2(cy-y,cx-x)*1800/math.pi)%3600
        return self.send("look",f"aim.ray{angle}")

    def test_floor_requires_map13_and_does_not_mutate_world(self):
        self.send("sync","map12")
        self.assertIn(b"error\n",self.send("look","ground.here"))

    def test_material_underfoot_and_swept_partition(self):
        self.send("sync","map13")
        before=self.w.revision
        out=self.send("look","ground.here")
        self.assertIn(hx("The floor is parquet.").encode(),out)
        self.assertIn(hx("You are standing over it.").encode(),out)
        self.assertEqual(self.w.revision,before)
        self.place(2,4)
        self.assertIn(hx("You cannot see the floor that way.").encode(),self.send("look","ground.down"))
        self.place(1,4)
        self.assertIn(hx("The floor is wood boards.").encode(),self.send("look","ground.down"))
        self.assertIn(b"error\n",self.send("look","ground.remote"))

    def test_precise_ray_local_targets_not_behind_wall(self):
        self.send("sync","map13")
        before=self.w.revision
        out=self.aim_at("book")
        self.assertIn(hx("Book").encode(),out)
        self.assertIn(hx("About 1 meter away.").encode(),out)
        self.assertEqual(before,self.w.revision)
        self.place(2,4)
        out=self.aim_at("study.desk")
        self.assertNotIn(hx("Desk").encode(),out)
        self.assertNotIn(hx("Neighbor").encode(),out)
        self.assertIn(b"error\n",self.send("look","aim.ray3600"))
