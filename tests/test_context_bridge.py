import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.gameplay import Gameplay
from probes.genesis.context_bridge import Bridge

class ContextBridgeTest(unittest.TestCase):
    def test_exact_scoped_requests_and_replay(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);mail=root/"mail";mail.mkdir(mode=0o700)
            w=World(root/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                ctx={"controller":"sleeper.npc","principal":None,"generation":1}
                Gameplay(w).execute("approach","sleeper.actor",1,{"action":"move","position":[3,2,0]},context=ctx,role="adapter")
                b=Bridge(w,mail,"sleeper.actor",ctx)
                def req(n,rev,verb,target="door.bedroom",token=None):
                    return f"IMAGOC1 {token or b.runtime} {n} {rev} {verb} {target}\n".encode()
                self.assertIsNone(b.process(req(1,0,"look",token="0"*32)))
                self.assertIsNone(b.process(req(2,0,"look")))
                self.assertIsNone(b.process(req(1,0,"set")))
                look=b.process(req(1,0,"look"));self.assertIn(b" 1 2 look\n",look)
                self.assertEqual(w.revision,2)
                menu=b.process(req(2,0,"menu"));self.assertIn(b"open 4f70656e\n",menu)
                request=req(3,2,"open")
                out=b.process(request);self.assertIn(b" 3 3 message\n",out)
                self.assertEqual(b.process(request),out);self.assertEqual(w.revision,3)
                self.assertIsNone(b.process(req(3,2,"close")))
                self.assertIn(b" 4 3 error\n",b.process(req(4,2,"close")))
                self.assertIn(b" 5 3 error\n",b.process(req(5,0,"look","sleeper.soul")))
                self.assertEqual(w.revision,3)
            finally:w.close()
if __name__=="__main__":unittest.main()
