import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations,place
from probes.genesis.context_bridge import Bridge

class DialogueTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name)
        self.w=World(root/"world");mail=root/"mail";mail.mkdir(mode=0o700)
        self.w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
        self.w.commit("approach","operator",1,[place("sleeper.body","living",[2,2,0],[.6,.6,1.75],layer="inhabitants")],role="operator")
        self.b=Bridge(self.w,mail,"sleeper.actor",{"controller":"sleeper.npc","principal":None,"generation":1},native_map=True)
        self.n=0
    def tearDown(self):
        self.w.close();self.tmp.cleanup()
    def send(self,verb,target="active",base=None):
        self.n+=1
        data=f"IMAGOC1 {self.b.runtime} {self.n} {self.w.revision if base is None else base} {verb} {target}\n".encode()
        result=self.b.process(data);self.assertIsNotNone(result)
        self.assertEqual(self.b.process(data),result)
        return result
    def start(self):
        self.send("sync","map4",0)
        first=self.send("talk","neighbor.body")
        self.assertIn(b"dialogue\n",first)
        self.assertIn(b"WORD -",first)
        self.assertNotIn(b"546865206e65696768626f72",first)
        return self.w.revision
    def test_nested_observe_and_thread_resume_same_beat(self):
        rev=self.start()
        first=self.send("dialogue_observe")
        self.assertIn(b"detail\n",first)
        self.assertIn("brief nod".encode().hex().encode(),first)
        self.assertIn(b"WORD -",self.send("dialogue_next"))
        beat=self.send("dialogue_next")
        self.assertIn(b"WORD 737461697273",beat)
        self.assertNotIn("You recall".encode().hex().encode(),beat)
        detail=self.send("dialogue_thread")
        self.assertIn(b"detail\n",detail)
        self.assertIn("You recall".encode().hex().encode(),detail)
        self.assertIn(b"WORD 737461697273",self.send("dialogue_next"))
        self.assertIn(b"detail\n",self.send("dialogue_observe"))
        self.assertIn(b"WORD 737461697273",self.send("dialogue_next"))
        self.assertIn(b"WORD -",self.send("dialogue_next"))
        self.assertIn(b"ended\n",self.send("dialogue_next"))
        self.assertEqual(self.w.revision,rev)
        self.assertIn(b"error\n",self.send("dialogue_thread"))
    def test_interrupt_and_stale_revision(self):
        rev=self.start()
        self.assertIn(b"ended\n",self.send("dialogue_interrupt"))
        self.assertEqual(self.w.revision,rev)
        self.assertIn(b"error\n",self.send("dialogue_observe"))
        self.send("talk","neighbor.body")
        old=self.w.revision
        self.w.commit("away","operator",old,[place("sleeper.body","bedroom",[1,2,0],[.6,.6,1.75],layer="inhabitants")],role="operator")
        self.assertIn(b"error\n",self.send("dialogue_observe",base=old))
    def test_multiple_associations_and_nested_return(self):
        self.send("sync","map5",0)
        self.assertIn(b"WORDS -",self.send("talk","neighbor.body"))
        rev=self.w.revision
        beat=self.send("dialogue_next")
        self.assertIn(b"WORDS 737461697273 6e69676874",beat)
        self.assertIn("The neighbor places".encode().hex().encode(),self.send("dialogue_thread","active.1"))
        self.assertIn(b"WORDS 737461697273 6e69676874",self.send("dialogue_next"))
        self.assertIn(b"WORDS 6c616e64696e67",self.send("dialogue_thread","active.0"))
        self.assertIn("common passage".encode().hex().encode(),self.send("dialogue_thread","active.0"))
        self.assertIn(b"WORDS 6c616e64696e67",self.send("dialogue_next"))
        self.assertIn(b"WORDS 737461697273 6e69676874",self.send("dialogue_next"))
        self.assertIn(b"ended\n",self.send("dialogue_interrupt"))
        self.assertEqual(self.w.revision,rev)
    def test_overlay_notes_are_terminal_and_return_same_beat(self):
        self.send("sync","map6",0)
        self.send("talk","neighbor.body")
        rev=self.w.revision
        beat=self.send("dialogue_next")
        self.assertIn(b"WORDS 737461697273 6e69676874",beat)
        note=self.send("dialogue_thread","active.0")
        self.assertIn(b"detail\n",note)
        self.assertIn(b"WORDS -",note)
        self.assertIn("A series of steps. Connects surfaces at different heights.".encode().hex().encode(),note)
        self.assertNotIn("sound".encode().hex().encode(),note)
        self.assertIn(b"WORDS 737461697273 6e69676874",self.send("dialogue_next"))
        self.assertIn(b"WORDS -",self.send("dialogue_thread","active.1"))
        self.assertIn(b"WORDS 737461697273 6e69676874",self.send("dialogue_next"))
        self.assertIn(b"WORDS -",self.send("dialogue_next"))
        self.assertIn(b"ended\n",self.send("dialogue_next"))
        self.assertEqual(self.w.revision,rev+2)
        from imago_engine.thoughts import Thoughts
        recent=Thoughts(self.w).recent("sleeper.actor",context=self.b.context,role="adapter")
        self.assertEqual([x["subject"] for x in recent],["concept.night","concept.stairs","sleeper.mind"])
    def test_overlay_rejects_nested_notes(self):
        self.send("sync","map6",0)
        self.send("talk","neighbor.body")
        self.send("dialogue_next")
        self.send("dialogue_thread","active.0")
        self.assertIn(b"error\n",self.send("dialogue_thread","active.0"))
    def test_invalid_focus_is_not_a_query(self):
        self.send("sync","map5",0)
        self.send("talk","neighbor.body")
        self.send("dialogue_next")
        self.assertIn(b"error\n",self.send("dialogue_thread","active.3"))
    def test_old_protocol_still_returns_literal_greeting(self):
        self.send("sync","map3",0)
        self.assertIn(b"message\n",self.send("talk","neighbor.body"))

if __name__=="__main__":unittest.main()
