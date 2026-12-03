import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World,Conflict
from imago_engine.library import Library
from imago_engine.casting import Casting
from imago_engine.representation import seed_door_library,PATTERN
from imago_engine.session_projection import Sessions,hash_proof

class SessionProjection(unittest.TestCase):
    def test_durable_snapshot_delta_and_retirement(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);w=World(p/"world");l=Library(p/"library")
            try:
                seed_door_library(l)
                w.commit("seed","operator",0,[l.instantiate(PATTERN,"door.north")],role="operator")
                s=Sessions(w,l);a,b="a"*32,"b"*32;proof=hash_proof("c"*32)
                snapshot=s.enroll(a,proof)
                self.assertEqual((snapshot["sequence"],snapshot["revision"],snapshot["condition"]),(1,1,"intact"))
                g=s.reconnect(a,proof,"-")["generation"]
                self.assertEqual(s.next(a,g),snapshot)
                s.acknowledge(a,g,s._receipt(snapshot))
                c=Casting(w,l);p=c.preview("crack door",actor="operator",role="operator");c.cast(p["preview_id"],actor="operator",role="operator")
                delta=s.next(a,g);self.assertEqual((delta["sequence"],delta["revision"],delta["condition"]),(2,2,"cracked"))
                world_id=s.world_id
                w.close();w=World(Path(tmp)/"world");s=Sessions(w,l)
                self.assertEqual(s.world_id,world_id)
                self.assertFalse(s.authenticate(a,hash_proof("d"*32)))
                g2=s.reconnect(a,proof,s._receipt(delta))["generation"]
                self.assertGreater(g2,g)
                self.assertIsNone(s.next(a,g2))
                with self.assertRaises(Conflict):s.acknowledge(a,g,s._receipt(delta))
                with self.assertRaises(Conflict):s.enroll(b,proof)
                fresh=s.enroll(b,proof,retire=a)
                self.assertEqual((fresh["sequence"],fresh["revision"],fresh["condition"]),(1,2,"cracked"))
                self.assertFalse(s.authenticate(a,proof))
                self.assertEqual(w.revision,2)
                self.assertEqual([x["state"] for x in s.frames(a)],["applied","applied"])
                with self.assertRaises(Conflict):s.reconnect(a,proof,s._receipt(delta))
                g3=s.reconnect(b,proof,"-")["generation"]
                self.assertIsNone(s.acknowledge(b,g3,"1:2:cracked:"+"0"*64))
                self.assertEqual(s.active()["state"],"blocked")
                c2="e"*32
                s.enroll(c2,proof,retire=b)
                self.assertEqual(s.frames(b)[0]["state"],"superseded")
                self.assertEqual(w.revision,2)
            finally:w.close();l.close()
if __name__=="__main__":unittest.main()
