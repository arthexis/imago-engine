import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from probes.genesis.context_bridge import Bridge

class DirectionalTest(unittest.TestCase):
    def test_tiles_and_forward_observation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                b=Bridge(w,mail,"sleeper.actor",{"controller":"sleeper.npc","principal":None,"generation":1},native_map=True)
                def send(n,verb,target,rev=0):
                    return b.process(f"IMAGOC1 {b.runtime} {n} {rev} {verb} {target}\n".encode())
                self.assertIn(b" 1 1 menu\n",send(1,"tilemenu","right.here"))
                self.assertIn(b"SEEN book 1",send(2,"survey","right.here"))
                self.assertIn(b"TARGET book",send(3,"tilemenu","right.aim"))
                self.assertEqual(w.revision,1)
                self.assertIn(b"MAP 1 7 5",send(4,"move","right",1))
                self.assertIn(b"SEEN book 0",send(5,"survey","right.here"))
                self.assertIn(b"SEEN door.bedroom 2",send(6,"survey","right.aim"))
                self.assertNotIn(b"TARGET door.bedroom",send(7,"tilemenu","right.aim"))
                self.assertIn(b"TARGET book",send(8,"tilemenu","right.here"))
                self.assertIn(b" 9 3 message\n",send(9,"take","book",2))
                self.assertIn(b"SEEN door.bedroom 2",send(10,"survey","right.here"))
                self.assertEqual(w.revision,3)
                self.assertNotIn(b"SEEN ",send(11,"survey","up.here"))
                self.assertEqual(w.revision,3)
                self.assertIn(b" 12 3 error\n",send(12,"survey","diagonal.here"))
            finally:w.close()
    def test_diagonal_and_precise_sight(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                b=Bridge(w,mail,"sleeper.actor",{"controller":"sleeper.npc","principal":None,"generation":1},native_map=True)
                def send(n,verb,target,rev=0):
                    return b.process(f"IMAGOC1 {b.runtime} {n} {rev} {verb} {target}\n".encode())
                # From (1.3,2.3), the precise -30 degree ray intersects the
                # small book while the horizontal ray goes past it to the door.
                door=send(1,"survey","ray0.aim")
                self.assertIn(b"SEENM door.bedroom 2500",door)
                msg=bytes.fromhex(door.splitlines()[2].decode()).decode()
                self.assertIn("About 3 meters away.",msg)
                book=send(2,"survey","ray3300.aim")
                self.assertIn(b"SEENM book ",book)
                self.assertNotIn(b"door.bedroom",book)
                self.assertIn(b"TARGET bed",send(3,"tilemenu","up.aim"))
                self.assertNotIn(b"TARGET door",send(4,"tilemenu","upright.aim"))
                self.assertIn(b"SEENM bed 800",send(5,"survey","ray2700.aim"))
                self.assertIn(b"error",send(6,"survey","ray3600.aim"))
                self.assertEqual(w.revision,1)
                self.assertIn(b"MAP 1 7 5",send(7,"move","right",1))
                self.assertIn(b"TARGET bed",send(8,"tilemenu","upleft.aim"))
                self.assertNotIn(b"TARGET bed",send(9,"tilemenu","upright.aim"))
                self.assertEqual(w.revision,2)
            finally:w.close()
if __name__=="__main__":unittest.main()
