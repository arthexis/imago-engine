import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.gameplay import Gameplay
from imago_engine.interactions import Interactions,CATALOG
from imago_engine.genesis_fixture import playable_apartment_operations,create,place,human_body
from imago_engine.genesis import generate
from imago_engine.ontology import Invalid,property_value

class InteractionTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=World(Path(self.tmp.name)/"world")
        self.game=Gameplay(self.w);self.i=Interactions(self.game)
        self.commit("seed",playable_apartment_operations())
        self.actor="sleeper.actor";self.ctx={"controller":"sleeper.npc","principal":None,"generation":1}
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,req,ops):return self.w.commit(req,"operator",self.w.revision,ops,role="operator")
    def look(self,id):return self.i.look(self.actor,id,context=self.ctx,role="adapter")
    def menu(self,id):return self.i.menu(self.actor,id,context=self.ctx,role="adapter")
    def actions(self,id):return [x["intent"]["action"] for x in self.menu(id)["commands"]]
    def act(self,req,action,**args):
        return self.game.execute(req,self.actor,self.w.revision,{"action":action,**args},context=self.ctx,role="adapter")
    def test_look_and_menu_read_only(self):
        rev=self.w.revision
        d=self.look("book")["object"]
        self.assertEqual(d["description"],"A small paperback with a worn cover.")
        self.assertNotIn("Every journey",str(d))
        menu=self.menu("book")
        self.assertEqual(menu["catalog"],CATALOG)
        self.assertEqual(self.actions("book"),["read","take"])
        self.assertEqual(self.w.revision,rev)
        self.assertNotIn("Every journey",str(menu))
        self.assertEqual(self.look("door.bedroom")["object"]["door_state"],"closed")
        self.assertEqual(self.actions("door.bedroom"),[])
        self.assertEqual(self.w.revision,rev)
    def test_door_state_and_stale_menu(self):
        self.act("approach","move",position=[3,2,0])
        menu=self.menu("door.bedroom")
        self.assertEqual([c["label"] for c in menu["commands"]],["Open"])
        self.act("open","open",target="door.bedroom")
        with self.assertRaises(Invalid):
            self.game.execute("stale",self.actor,menu["revision"],menu["commands"][0]["intent"],context=self.ctx,role="adapter")
        self.assertEqual(self.actions("door.bedroom"),["close","traverse"])
        self.assertEqual(self.look("door.bedroom")["object"]["door_state"],"open")
        self.act("enter","traverse",target="door.bedroom")
        self.assertEqual(self.actions("door.bedroom"),["close","traverse"])
        self.act("close","close",target="door.bedroom")
        self.assertEqual(self.actions("door.bedroom"),["open"])
    def test_read_and_inventory(self):
        r=self.act("read","read",target="book")
        self.assertEqual(r["outcome"]["message"],"Every journey begins somewhere.")
        self.act("take","take",target="book")
        self.assertTrue(self.look("book")["object"]["carried"])
        self.assertEqual(self.actions("book"),["read","drop"])
        self.assertEqual(self.menu("book")["commands"][1]["parameters"],["position"])
        self.act("read.carried","read",target="book")
        self.act("drop","drop",target="book",position=[1.8,2,0])
        self.assertEqual(self.actions("book"),["read","take"])
    def test_hidden_and_authority(self):
        self.commit("hidden",[create("hidden","book"),place("hidden","bedroom",[1,3,0],[.2,.2,.2],solid=False)])
        for query in (self.look,self.menu):
            with self.assertRaisesRegex(Invalid,"target unavailable"):query("hidden")
            with self.assertRaisesRegex(Invalid,"target unavailable"):query("sleeper.soul")
        with self.assertRaises(Invalid):self.act("hidden.read","read",target="hidden")
        with self.assertRaises(Invalid):self.act("fake","talk",target="book")
        with self.assertRaises(Invalid):self.i.menu(self.actor,"book",context=self.ctx,role="player")
        self.commit("claim",[{"op":"embodiment.claim","actor":self.actor,"controller":"player.ctrl","principal":"account","generation":1}])
        with self.assertRaises(Invalid):self.look("book")
    def test_talk_and_skill_resolution(self):
        # Controlled authoring placement for fixture setup only.
        self.commit("near.neighbor",[place("sleeper.body","living",[3,3.5,0],[.6,.6,1.75],layer="inhabitants")])
        self.assertEqual(self.actions("neighbor.body"),["talk"])
        self.assertEqual(self.act("greet","talk",target="neighbor.body")["outcome"]["message"],"Hello there.")
        self.assertEqual(self.actions("terminal"),["operate"])
        s=self.act("use","operate",target="terminal")
        self.assertEqual(s["outcome"]["result"],"failure")
        # A differently trained character gets a genuine competence result,
        # not extra starting points or access to arbitrary actions.
        self.commit("technician",[
            create("tech.actor","actor"),human_body("tech.body"),
            create("tech.mind","mind",properties={"mind":{"sentient":property_value("known",True,"fixture")}}),
            place("tech.body","living",[3.7,2.7,0],[.6,.6,1.75],layer="inhabitants"),
            {"op":"embodiment.bind","actor":"tech.actor","body":"tech.body","mind":"tech.mind","controller":"tech.npc","selectable":False},
            {"op":"genesis.sheet","actor":"tech.actor","sheet":generate({"matter":["technician"]})},
        ])
        self.actor="tech.actor";self.ctx={"controller":"tech.npc","principal":None,"generation":1}
        base=self.w.revision;intent={"action":"operate","target":"terminal"}
        r=self.game.execute("use",self.actor,base,intent,context=self.ctx,role="adapter")
        self.assertEqual(r["outcome"]["result"],"success")
        self.assertEqual(r["outcome"]["message"],"The local directory is displayed.")
        self.assertTrue(self.game.execute("use",self.actor,base,intent,context=self.ctx,role="adapter")["duplicate"])
    def test_description_authoring_constraints(self):
        rev=self.w.revision
        with self.assertRaises(Invalid):self.commit("bad",[{"op":"ordinary.describe","id":"book","description":"Book","profile":"python","response":"code"}])
        with self.assertRaises(Invalid):self.commit("wrong",[{"op":"ordinary.describe","id":"book","description":"Book","profile":"person.greeting.v1","response":"Hi"}])
        self.assertEqual(self.w.revision,rev)
if __name__=="__main__":unittest.main()
