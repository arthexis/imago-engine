import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.gameplay import Gameplay
from imago_engine.interactions import Interactions
from imago_engine.surfaces import Surfaces
from imago_engine.genesis_fixture import playable_apartment_operations, create, place
from imago_engine.ontology import Invalid, property_value

class SurfaceTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"world"
        self.w=World(self.path)
        self.g=Gameplay(self.w)
        self.actor="sleeper.actor"
        self.ctx={"controller":"sleeper.npc","principal":None,"generation":1}
        self.commit("seed",playable_apartment_operations())
    def tearDown(self):
        self.w.close()
        self.tmp.cleanup()
    def commit(self,key,ops):
        return self.w.commit(key,"operator",self.w.revision,ops,role="operator")
    def action(self,key,action,**kw):
        return self.g.execute(key,self.actor,self.w.revision,{"action":action,**kw},
                              context=self.ctx,role="adapter")
    def prepare(self):
        self.action("take","take",target="book")
        self.commit("approach",[place("sleeper.body","living",[2.3,.6,0],
                                      [.6,.6,1.75],layer="inhabitants")])
    def test_place_take_and_reopen(self):
        self.prepare()
        menu=Interactions(self.g).menu(self.actor,"book",context=self.ctx,role="adapter")
        self.assertIn("place_on",[v["intent"]["action"] for v in menu["commands"]])
        base=self.w.revision
        intent={"action":"place_on","target":"book","support":"table"}
        r=self.g.execute("place",self.actor,base,intent,context=self.ctx,role="adapter")
        self.assertEqual(r["outcome"]["support"],"table")
        self.assertEqual(self.g.g.placement("book")["position"][2],.8)
        self.assertEqual(self.g.inventory(self.actor),[])
        self.assertTrue(self.g.execute("place",self.actor,base,intent,
                                      context=self.ctx,role="adapter")["duplicate"])
        self.w.close()
        self.w=World(self.path)
        self.g=Gameplay(self.w)
        self.assertEqual(Surfaces(self.g).support("book"),"table")
        self.action("retrieve","take",target="book")
        self.assertIsNone(Surfaces(self.g).support("book"))
        self.assertEqual(self.g.inventory(self.actor)[0]["id"],"book")
    def test_reject_invalid_support_and_occupied(self):
        self.prepare()
        rev=self.w.revision
        for support in ("bed","terminal","book"):
            with self.assertRaises(Invalid):
                self.action("bad."+support,"place_on",target="book",support=support)
        self.assertEqual(self.w.revision,rev)
        self.commit("obstacle",[create("cup","object"),
            place("cup","living",[1.5,.9,.8],[.2,.2,.1],solid=False,size=10)])
        rev=self.w.revision
        with self.assertRaises(Invalid):
            self.action("occupied","place_on",target="book",support="table")
        self.assertEqual(self.w.revision,rev)
        self.assertEqual(self.g.inventory(self.actor)[0]["id"],"book")
    def test_loaded_furniture_cannot_be_relocated(self):
        self.prepare()
        self.action("place","place_on",target="book",support="table")
        rev=self.w.revision
        with self.assertRaises(Invalid):
            self.commit("move.table",[place("table","living",[1,1,0],[1.2,1,.8])])
        with self.assertRaises(Invalid):
            self.commit("move.book",[place("book","living",[3,3,0],[.2,.15,.05],solid=False,size=50)])
        self.assertEqual(self.w.revision,rev)
        self.assertEqual(Surfaces(self.g).support("book"),"table")
    def test_read_only_furniture_profile(self):
        self.prepare()
        rev=self.w.revision
        result=Interactions(self.g).look(self.actor,"table",context=self.ctx,role="adapter")
        self.assertEqual(result["object"]["surface"],"tabletop")
        self.assertEqual(self.w.revision,rev)

if __name__=="__main__":
    unittest.main()
