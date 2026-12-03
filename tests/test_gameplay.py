import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.gameplay import Gameplay
from imago_engine.geometry import Geometry
from imago_engine.genesis_fixture import playable_apartment_operations,create,place
from imago_engine.ontology import Invalid,property_value

class GameplayTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"world"
        self.w=World(self.path);self.game=Gameplay(self.w);self.g=Geometry(self.w)
        self.commit("seed",playable_apartment_operations())
        self.actor="sleeper.actor";self.context={"controller":"sleeper.npc","principal":None,"generation":1}
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,req,ops):return self.w.commit(req,"operator",self.w.revision,ops,role="operator")
    def act(self,req,action,**args):
        return self.game.execute(req,self.actor,self.w.revision,{"action":action,**args},context=self.context,role="adapter")
    def view(self):return self.game.view(self.actor,context=self.context,role="adapter")
    def test_move_doors_reverse(self):
        rev=self.w.revision
        with self.assertRaises(Invalid):self.act("remote","open",target="door.bedroom")
        self.assertEqual(self.w.revision,rev)
        self.act("approach","move",position=[3,2,0])
        with self.assertRaises(Invalid):self.act("closed","traverse",target="door.bedroom")
        self.act("open","open",target="door.bedroom")
        self.act("cross","traverse",target="door.bedroom")
        self.assertEqual(self.view()["frame"],"living")
        self.assertIn("door.bedroom",{v["id"] for v in self.view()["visible"]})
        self.act("close","close",target="door.bedroom")
        with self.assertRaises(Invalid):self.act("closed.reverse","traverse",target="door.bedroom")
        self.act("reopen","open",target="door.bedroom")
        self.act("return","traverse",target="door.bedroom")
        self.assertEqual(self.view()["frame"],"bedroom")
    def test_controller_generation_and_replay(self):
        base=self.w.revision;intent={"action":"move","position":[2,2,0]}
        r=self.game.execute("step",self.actor,base,intent,context=self.context,role="adapter")
        duplicate=self.game.execute("step",self.actor,base,intent,context=self.context,role="adapter")
        self.assertTrue(duplicate["duplicate"]);self.assertEqual(duplicate["revision"],r["revision"])
        with self.assertRaises(Invalid):self.game.execute("step",self.actor,base,{"action":"move","position":[3,2,0]},context=self.context,role="adapter")
        self.commit("claim",[{"op":"embodiment.claim","actor":self.actor,"controller":"player.ctrl","principal":"account","generation":1}])
        with self.assertRaises(Invalid):self.act("stale","move",position=[3,2,0])
        with self.assertRaises(Invalid):self.view()
        self.context={"controller":"player.ctrl","principal":"account","generation":2}
        self.act("player.step","move",position=[3,2,0])
        self.assertEqual(self.g.placement("sleeper.body")["position"],[3,2,0])
    def test_inventory_round_trip_and_guard(self):
        self.act("take","take",target="book")
        self.assertIsNone(self.g.placement("book"))
        self.assertEqual(self.view()["inventory"],[{"id":"book","label":"Book"}])
        self.assertNotIn("book",{v["id"] for v in self.view()["visible"]})
        with self.assertRaises(Invalid):self.act("twice","take",target="book")
        with self.assertRaises(Invalid):self.commit("author.bypass",[place("book","bedroom",[2,2,0],[.2,.15,.05],solid=False,size=50)])
        with self.assertRaises(Invalid):self.act("remote.drop","drop",target="book",position=[3,4,0])
        self.act("drop","drop",target="book",position=[1.8,2,0])
        self.assertEqual(self.view()["inventory"],[])
        self.assertEqual(self.g.placement("book")["position"],[1.8,2,0])
        self.act("take.again","take",target="book")
        self.w.close();self.w=World(self.path);self.game=Gameplay(self.w);self.g=Geometry(self.w)
        self.assertEqual(self.view()["inventory"],[{"id":"book","label":"Book"}])
        self.act("drop.again","drop",target="book",position=[1.8,2,0])
    def test_filtered_view_and_blocker(self):
        self.commit("hidden",[create("hidden.wall","wall"),place("hidden.wall","bedroom",[2.1,2,0],[.1,.6,2],layer="architecture"),
            create("twilight","object"),place("twilight","bedroom",[1,2,0],[.2,.2,.2],plane="twilight"),
            create("hidden","object"),place("hidden","bedroom",[1,3,0],[.2,.2,.2],solid=False)])
        view=self.view();raw=str(view)
        for hidden in ("hidden.wall","twilight","hidden","sleeper.soul","sleeper.mind","aspects"):
            self.assertNotIn(hidden,raw)
        self.assertNotIn("door.bedroom",{v["id"] for v in view["visible"]})
        with self.assertRaisesRegex(Invalid,"ordinary action unavailable"):self.act("blocked","move",position=[3,2,0])
        with self.assertRaisesRegex(Invalid,"ordinary action unavailable"):self.act("inspect.hidden","inspect",target="hidden")
        result=self.act("inspect.book","inspect",target="book")["outcome"]
        self.assertEqual(result["object"],{"id":"book","label":"Book","kind":"book"})
    def test_capacity_and_occupied_door(self):
        self.commit("heavy",[create("heavy","object",properties={"matter":{"mass":property_value("known",100,"fixture")}}),
            place("heavy","bedroom",[1.7,2.4,0],[.1,.1,.1],solid=False,size=50),
            {"op":"ordinary.present","id":"heavy","label":"Heavy object","portable":True}])
        rev=self.w.revision
        with self.assertRaises(Invalid):self.act("heavy","take",target="heavy")
        self.assertEqual(self.w.revision,rev)
        self.act("approach","move",position=[3,2,0]);self.act("open","open",target="door.bedroom")
        self.act("overlap","move",position=[3.4,2,0])
        with self.assertRaises(Invalid):self.act("close","close",target="door.bedroom")
        self.assertEqual(self.w.entity("door.bedroom")["aspects"]["space"]["properties"]["traversable"]["value"],True)
    def test_no_authority_or_arbitrary_ops(self):
        rev=self.w.revision
        with self.assertRaises(Invalid):self.game.execute("raw",self.actor,rev,{"action":"set"},context=self.context,role="player")
        with self.assertRaises(Invalid):self.act("raw","set",target="door.bedroom")
        with self.assertRaises(Invalid):self.act("other","move",position=[2,2,0],id="neighbor.body")
        self.assertEqual(self.w.revision,rev)
if __name__=="__main__":unittest.main()
