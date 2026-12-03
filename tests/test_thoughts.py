import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.thoughts import Thoughts
from imago_engine.ontology import Invalid

class ThoughtTest(unittest.TestCase):
    def test_recency_persistence_replay_and_authority(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"world";w=World(path)
            ctx={"controller":"sleeper.npc","principal":None,"generation":1}
            actor="sleeper.actor"
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                t=Thoughts(w)
                def think(key,subject,base=None):
                    with w.tx():return t.record_locked(key,actor,ctx,w.revision if base is None else base,subject)
                self.assertEqual(t.recent(actor,context=ctx,role="adapter"),[])
                a=think("first","concept.stairs")
                self.assertEqual(a,think("first","concept.stairs",1))
                self.assertEqual(w.revision,2)
                think("second","concept.night")
                think("third","concept.stairs")
                rows=t.recent(actor,context=ctx,role="adapter")
                self.assertEqual([r["subject"] for r in rows],["concept.stairs","concept.night"])
                self.assertEqual([r["last_revision"] for r in rows],[4,3])
                self.assertEqual(len(w.history("sleeper.mind")),4)
                with self.assertRaises(Invalid):think("unknown","door.entrance")
                self.assertEqual(w.revision,4)
                with self.assertRaises(Invalid):
                    t.recent("neighbor.actor",context=ctx,role="adapter")
                self.assertEqual(t.recent("neighbor.actor",context={**ctx,"controller":"neighbor.npc"},role="adapter"),[])
            finally:w.close()
            w=World(path)
            try:
                self.assertEqual(Thoughts(w).recent(actor,context=ctx,role="adapter"),rows)
            finally:w.close()

if __name__=="__main__":unittest.main()
