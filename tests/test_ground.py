import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from probes.genesis.context_bridge import Bridge

class GroundTest(unittest.TestCase):
    def test_surface_selection_and_touch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                b=Bridge(w,mail,"sleeper.actor",{"controller":"sleeper.npc","principal":None,"generation":1},native_map=True)
                def send(n,verb,target,rev=0):
                    return b.process(f"IMAGOC1 {b.runtime} {n} {rev} {verb} {target}\n".encode())
                def description(r):return bytes.fromhex(r.splitlines()[2].decode()).decode()
                r=send(1,"groundlook","right.here")
                self.assertIn(b"GROUND bedroom.floor 1 2",r)
                self.assertIn("It looks like wood.",description(r))
                self.assertTrue(description(r).endswith("You are standing over it."))
                r=send(2,"groundlook","right.aim")
                self.assertIn(b"GROUND bedroom.floor 2 2",r)
                # Book footprint lies partly on the previous tile; do not
                # confuse native event art with physical placement.
                self.assertNotIn("You are standing over it.",description(r))
                r=send(3,"groundlook","up.aim")
                self.assertIn("Bed",description(r))
                self.assertNotIn("neatly made",description(r))
                self.assertIn(b"TARGET ground.bedroom.1.2",send(4,"groundmenu","right.here"))
                r=send(5,"groundtouch","ground.bedroom.1.2",1)
                self.assertIn("feels like wood",description(r))
                self.assertEqual(w.revision,1)
                self.assertIn(b"error",send(6,"groundtouch","ground.living.1.2",1))
                self.assertIn(b"error",send(7,"groundtouch","ground.bedroom.3.4",1))
                self.assertIn(b"error",send(8,"groundtouch","ground.bedroom.1.2",0))
                self.assertIn(b"SEENM door.bedroom",send(9,"survey","ray0.aim"))
                self.assertEqual(w.revision,1)
            finally:w.close()
if __name__=="__main__":unittest.main()
