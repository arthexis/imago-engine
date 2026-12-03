import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.gameplay import Gameplay
from probes.genesis.context_bridge import Bridge
from probes.genesis.map_contract import floor_cells,OX,OY

class StockMapTest(unittest.TestCase):
    def test_native_map_bridge(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700);w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                b=Bridge(w,mail,"sleeper.actor",ctx,native_map=True)
                def send(n,rev,verb,target):
                    return b.process(f"IMAGOC1 {b.runtime} {n} {rev} {verb} {target}\n".encode())
                self.assertIn(b"MAP 1 6 5 0 0 1",send(1,0,"sync","map"))
                self.assertIn((OX+1,OY+2),floor_cells(w,"bedroom"))
                self.assertNotIn((OX+1,OY+1),floor_cells(w,"bedroom"))
                self.assertIn(b"MAP 1 7 5 0 0 1",send(2,1,"move","right"))
                self.assertIn(b"MAP 1 8 5 0 0 1",send(3,2,"move","right"))
                self.assertIn(b"open ",send(4,0,"menu","door.bedroom"))
                self.assertIn(b"MAP 1 8 5 1 0 1",send(5,3,"open","door.bedroom"))
                self.assertIn(b"MAP 2 5 5 1 0 1",send(6,4,"traverse","door.bedroom"))
                self.assertEqual(w.revision,5)
                self.assertIn(b"MAP 2 5 5 1 0 1",send(7,4,"move","right"))
                self.assertEqual(w.revision,5)
                self.assertEqual(Gameplay(w).g.placement("sleeper.body")["frame"],"living")
            finally:w.close()
if __name__=="__main__":unittest.main()
