import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World,Conflict
from imago_engine.geometry import Geometry
from imago_engine.traversal import Traversal,swept_overlap
from imago_engine.genesis_fixture import apartment_operations,create,frame,place,gate,portal
from imago_engine.ontology import Invalid,property_value

class TraversalTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"world"
        self.w=World(self.path);self.g=Geometry(self.w);self.t=Traversal(self.w)
        self.commit("seed",apartment_operations())
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,req,ops):return self.w.commit(req,"operator",self.w.revision,ops,role="operator")
    def move(self,req,pos,id="sleeper.body"):
        return self.commit(req,[{"op":"geometry.move","id":id,"position":pos}])
    def travel(self,req,id="sleeper.body",gate="door.bedroom"):
        return self.commit(req,[{"op":"geometry.traverse","id":id,"portal":gate}])
    def open(self,id="door.bedroom",value=True):
        self.commit("state."+str(self.w.revision),[{"op":"set","id":id,"arcanum":"space","property":"traversable",
            "value":property_value("known",value,"fixture")}])
    def test_apartment_closed_open_reverse_and_landing(self):
        self.move("approach",[3,2,0]);rev=self.w.revision
        with self.assertRaises(Invalid):self.travel("closed")
        self.assertEqual(self.w.revision,rev)
        self.open();base=self.w.revision
        receipt=self.travel("cross")
        self.assertEqual(self.g.placement("sleeper.body")["frame"],"living")
        self.assertEqual(self.g.placement("sleeper.body")["position"],[0,2,0])
        self.assertTrue(self.w.commit("cross","operator",base,[{"op":"geometry.traverse","id":"sleeper.body","portal":"door.bedroom"}],role="operator")["duplicate"])
        self.assertEqual(self.w.revision,receipt["revision"])
        self.travel("return")
        self.assertEqual(self.g.placement("sleeper.body")["position"],[3,2,0])
        self.travel("cross.again")
        self.move("living.mid",[2,2,0]);self.move("entrance",[4,2,0])
        self.open("door.entrance")
        self.travel("exit",gate="door.entrance")
        self.assertEqual(self.g.placement("sleeper.body")["frame"],"landing")
        self.assertEqual(self.g.placement("neighbor.body")["frame"],"living")
        self.assertIn("door.entrance",self.w.history("sleeper.body")[-1]["changes"][0]["subjects"])
    def test_sweep_and_rollback(self):
        # Bed lies between endpoints (and inside moving box's route).
        rev=self.w.revision
        with self.assertRaises(Invalid):self.move("bed",[1,.5,0])
        self.assertEqual(self.w.revision,rev)
        self.commit("obstacle",[create("thin","wall"),place("thin","bedroom",[2,2,0],[.01,.6,2],layer="architecture")])
        with self.assertRaisesRegex(Invalid,"thin"):self.move("no.tunnel",[3,2,0])
        with self.assertRaises(Invalid):self.move("too.far",[3.1,2,0])
        with self.assertRaises(Invalid):self.move("no.fly",[1,2,.1])
        with self.assertRaises(Invalid):self.move("furniture",[1,2,0],id="bed")
        with self.assertRaises(Invalid):self.commit("atomic",[create("temp","object"),{"op":"geometry.move","id":"sleeper.body","position":[3,2,0]}])
        with self.assertRaises(Invalid):self.w.entity("temp")
        self.assertEqual(self.g.placement("sleeper.body")["position"],[1,2,0])
    def test_cross_frame_plane_and_overhead(self):
        self.commit("root.obstacle",[create("parent.wall","wall"),place("parent.wall","building",[2,2,0],[.01,.6,2],layer="architecture")])
        with self.assertRaisesRegex(Invalid,"parent.wall"):self.move("root.block",[3,2,0])
        # Same coordinates, different plane and nonsolid volume don't block.
        self.commit("plane",[place("parent.wall","building",[2,2,0],[.01,.6,2],layer="architecture",plane="twilight"),
            create("gas","gas"),place("gas","bedroom",[0,0,0],[4,5,2.8],layer="overhead",solid=False)])
        self.move("clear",[3,2,0])
        self.open()
        self.commit("exit.block",[place("neighbor.body","living",[0,2,0],[.6,.6,1.75],layer="inhabitants")])
        with self.assertRaisesRegex(Invalid,"neighbor.body"):self.travel("occupied")
        self.assertEqual(self.g.placement("sleeper.body")["frame"],"bedroom")
    def test_independent_interior_rotation_and_stale_relation(self):
        self.commit("iris",[create("pocket","area"),frame("pocket",None,[0,0,0],[50,50,5]),
            create("iris","iris",properties={"space":{"traversable":property_value("known",True,"fixture")}}),
            place("iris","bedroom",[1,2,0],[.1,1,2],layer="architecture"),
            {"op":"link","source":"iris","kind":"iris_destination","target":"pocket"},
            portal("iris","bedroom","pocket",[1,2,0],[2,3,2],[10,10,0],[11,11,2],
                   angle=90,source_anchor=[1,2,0],target_anchor=[11,10,0])])
        self.travel("pocket",gate="iris")
        p=self.g.placement("sleeper.body")
        self.assertEqual((p["frame"],p["position"],p["yaw"]),("pocket",[11,10,0],90))
        self.travel("return",gate="iris")
        self.assertEqual(self.g.placement("sleeper.body")["position"],[1,2,0])
        self.commit("redirect",[{"op":"unlink","source":"iris","kind":"iris_destination","target":"pocket"},
            {"op":"link","source":"iris","kind":"iris_destination","target":"living"}])
        with self.assertRaisesRegex(Invalid,"relation changed"):self.travel("stale",gate="iris")
    def test_fit_and_access(self):
        self.open()
        with self.assertRaisesRegex(Invalid,"source aperture"):self.travel("remote")
        self.move("approach",[3,2,0])
        self.commit("wide",[place("sleeper.body","bedroom",[3,1.9,0],[.6,1.1,1.75],layer="inhabitants")])
        with self.assertRaisesRegex(Invalid,"source aperture"):self.travel("wide.denied")
        with self.assertRaises(Invalid):self.w.commit("player","player",self.w.revision,[{"op":"geometry.move","id":"sleeper.body","position":[2,2,0]}],role="player")
    def test_exact_sweep(self):
        a=((0,0,0),(10,10,10))
        self.assertTrue(swept_overlap(a,(100,0,0),((50,0,0),(51,10,10))))
        self.assertFalse(swept_overlap(a,(100,0,0),((50,10,0),(51,20,10))))
        self.assertFalse(swept_overlap(a,(100,100,0),((0,90,0),(10,100,10))))
        self.assertFalse(swept_overlap(a,(0,0,0),((10,0,0),(20,10,10))))
    def test_persistence(self):
        self.move("approach",[3,2,0]);self.open();self.travel("cross")
        self.w.close();self.w=World(self.path);self.g=Geometry(self.w);self.t=Traversal(self.w)
        self.assertEqual(self.t.portal("door.bedroom")["target"],"living")
        self.assertEqual(self.g.placement("sleeper.body")["frame"],"living")
        self.travel("return")
        self.assertEqual(self.g.placement("sleeper.body")["frame"],"bedroom")
if __name__=="__main__":unittest.main()
