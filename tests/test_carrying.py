import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.gameplay import Gameplay
from imago_engine.genesis_fixture import playable_apartment_operations,place,create
from imago_engine.ontology import Invalid,property_value
from imago_engine.carrying import held

class CarryingTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=World(Path(self.tmp.name)/"world")
        self.w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
        self.game=Gameplay(self.w);self.actor="sleeper.actor"
        self.ctx={"controller":"sleeper.npc","principal":None,"generation":1};self.n=0
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def author(self,ops):
        self.n+=1;self.w.commit("a."+str(self.n),"operator",self.w.revision,ops,role="operator")
    def action(self,action,**kw):
        self.n+=1;return self.game.execute("a."+str(self.n),self.actor,self.w.revision,{"action":action,**kw},context=self.ctx,role="adapter")["outcome"]
    def test_inventory_and_drop(self):
        self.author([create("parcel","object",properties={"matter":{"mass":property_value("known",1)}}),
                     place("parcel","bedroom",[1,3,0],[.4,.4,.4],size=200),
                     {"op":"ordinary.present","id":"parcel","label":"Parcel","portable":True}])
        self.assertEqual(self.action("take",target="parcel")["mode"],"inventory")
        self.assertIsNone(held(self.w.db,self.actor))
        self.action("drop_auto",target="parcel")
        self.assertIsNotNone(self.game.g.placement("parcel"))
    def test_slide_size_four_and_five(self):
        self.author([place("sleeper.body","landing",[1,1,0],[.6,.6,1.75],layer="inhabitants"),
                     create("load","object",properties={"matter":{"mass":property_value("known",5)}}),
                     place("load","landing",[1,2,0],[.6,.6,.6],size=500),
                     {"op":"ordinary.present","id":"load","label":"Load","portable":False},
                     {"op":"ordinary.mobility","id":"load","friction":500}])
        with self.assertRaises(Invalid):self.action("take",target="load")
        self.action("slide",target="load",position=[2,1,0])
        self.assertEqual(self.game.g.placement("load")["position"],[2,2,0])
        before=self.w.revision
        with self.assertRaises(Invalid):self.action("slide",target="load",position=[3,1,0])
        self.assertEqual(self.w.revision,before)
    def test_small_items_share_slot_size_two_does_not(self):
        # Author sequential nearby items; each retains its semantic identity.
        for id,size,label in (("key.a",100,"Key"),("key.b",100,"Key"),("parcel.a",200,"Parcel"),("parcel.b",200,"Parcel")):
            self.author([create(id,"object",properties={"matter":{"mass":property_value("known",.1)}}),
                place(id,"bedroom",[1.7,2.5,0],[.1,.1,.1],solid=False,size=size),
                {"op":"ordinary.present","id":id,"label":label,"portable":True}])
            self.action("take",target=id)
        slots={r[0]:r[1] for r in self.w.db.execute("SELECT item,slot FROM ordinary_item_slots")}
        self.assertEqual(slots["key.a"],slots["key.b"])
        self.assertNotEqual(slots["parcel.a"],slots["parcel.b"])
        self.assertNotEqual(slots["key.a"],slots["parcel.a"])
        self.action("drop_auto",target="key.a")
        self.assertEqual(self.w.db.execute("SELECT slot FROM ordinary_item_slots WHERE item='key.b'").fetchone()[0],slots["key.b"])
    def test_one_hand_load_movement_and_drop(self):
        self.author([place("sleeper.body","landing",[1,2,0],[.6,.6,1.75],layer="inhabitants")])
        self.assertEqual(self.action("take",target="crate")["mode"],"hands")
        self.assertEqual(held(self.w.db,self.actor)[0],"crate")
        self.assertIsNone(self.game.g.placement("crate"))
        with self.assertRaises(Invalid):self.action("crouch")
        self.action("move",position=[1,3,0])
        self.action("drop_held")
        self.assertIsNone(held(self.w.db,self.actor))
        self.assertIsNotNone(self.game.g.placement("crate"))
        with self.assertRaises(Invalid):self.action("drop_held")
if __name__=="__main__":unittest.main()
