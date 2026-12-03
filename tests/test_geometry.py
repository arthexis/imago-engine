import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World,Conflict
from imago_engine.geometry import Geometry,fits,mm
from imago_engine.ontology import Invalid,property_value
from imago_engine.migrations import CURRENT

def entity(id,kind="object",**kwargs):return {"op":"create","id":id,"kind":kind,**kwargs}
def frame(id,parent=None,translation=None,yaw=0,upper=None,lower=None,tile=None):
    return {"op":"geometry.frame","id":id,"realm":"realm","parent":parent,
        "lower":lower or [0,0,0],"upper":upper or [6,5,3],"translation":translation or [0,0,0],
        "yaw":yaw,"grid_origin":[0,0,0],"tile":tile or [1,1,1],"provenance":"fixture"}
def place(id,frame="room",position=None,dimensions=None,**kw):
    return {"op":"geometry.place","id":id,"frame":frame,"plane":"physical","layer":"objects",
        "position":position or [1,1,0],"dimensions":dimensions or [1,1,1],
        "yaw":0,"size_scaled":500,"solid":True,"provenance":"fixture",**kw}

class GeometryTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"world"
        self.w=World(self.path);self.g=Geometry(self.w)
        self.commit("seed",[entity("realm","realm"),entity("building","building"),entity("room","area"),
            entity("rotated","area"),entity("interior","area"),entity("wall","wall"),
            entity("roof","roof"),entity("gas","gas"),entity("ghost","ghost"),entity("chair"),entity("other"),
            frame("building",upper=[20,20,10],lower=[-5,-5,0]),
            frame("room","building",[2,3,0]),frame("rotated","building",[12,3,0],90),
            frame("interior",upper=[100,100,10],tile=[.5,.5,1])])
    def tearDown(self):self.w.close();self.tmp.cleanup()
    def commit(self,request,ops):return self.w.commit(request,"operator",self.w.revision,ops,role="operator")
    def test_frames_and_grid(self):
        self.assertEqual(self.g.transform([1,2,0],"room","building"),[3,5,0])
        self.assertEqual(self.g.transform([1,2,0],"rotated","building"),[10,4,0])
        self.assertEqual(self.g.transform([10,4,0],"building","rotated"),[1,2,0])
        self.assertEqual(self.g.transform([1,2,0],"rotated","room"),[8,1,0])
        with self.assertRaises(Invalid):self.g.transform([0,0,0],"room","interior")
        self.assertEqual(self.g.tile("building",[-.001,-1,0]),[-1,-1,0])
        self.assertEqual(self.g.tile("interior",[1.2,1.2,0]),[2,2,0])
        self.assertEqual(self.g.tile_origin("interior",[2,2,0]),[1,1,0])
        self.assertEqual(self.g.frame("room")["upper"],[6,5,3])
        for bad in (True,float("nan"),.0001,1000001):
            with self.assertRaises(Invalid):mm(bad)
    def test_layers_planes_bounds_and_fit(self):
        self.commit("place",[place("wall",position=[0,0,0],dimensions=[.2,5,3],layer="architecture"),
            place("roof",position=[0,0,2.8],dimensions=[6,5,.2],layer="overhead"),
            place("gas",position=[0,0,1.5],dimensions=[6,5,1],layer="overhead",solid=False),
            place("chair"),place("ghost",plane="twilight",layer="inhabitants"),
            place("other",position=[3,3,0],dimensions=[2,.5,1],yaw=90)])
        q=lambda plane,lo,hi,**kw:self.g.query("room",plane,lo,hi,**kw)
        self.assertEqual([x["entity"] for x in q("physical",[1,1,0],[2,2,1])["items"]],["chair"])
        self.assertEqual([x["entity"] for x in q("twilight",[1,1,0],[2,2,1])["items"]],["ghost"])
        self.assertEqual([x["entity"] for x in q("physical",[1,1,2],[2,2,3],layers=["overhead"],solid_only=True)["items"]],["roof"])
        self.assertEqual(self.g.placement("other")["bounds"],[[2.5,3,0],[3,5,1]])
        self.assertEqual(fits([2,.5,1],[.7,2,1]),[90,270])
        self.assertEqual(fits([2,.5,1],[.7,1,1]),[])
        self.assertEqual(fits([1,1,1],[1,1,1]),[0,90,180,270])
        self.assertTrue(q("physical",[0,0,0],[6,5,3],limit=1)["truncated"])
        self.assertNotIn("chair",[x["entity"] for x in q("physical",[2,1,0],[3,2,1])["items"]])
        self.assertEqual(self.g.placement("chair")["size_scaled"],500)
        plan=" ".join(str(tuple(r)) for r in self.w.db.execute("EXPLAIN QUERY PLAN SELECT entity FROM spatial_placements WHERE frame=? AND plane=? AND min_x<?",("room","physical",2000)))
        self.assertIn("spatial_placement_bounds",plan)
    def test_transaction_and_legacy_guard(self):
        rev=self.w.revision
        with self.assertRaises(Invalid):self.commit("invalid",[place("chair"),place("wall",position=[5.5,4,0])])
        self.assertEqual(self.w.revision,rev);self.assertIsNone(self.g.placement("chair"))
        ops=[place("chair")]
        r=self.commit("valid",ops)
        self.assertEqual(self.w.commit("valid","operator",rev,ops,role="operator")["revision"],r["revision"])
        with self.assertRaises(Conflict):self.w.commit("stale","operator",rev,ops,role="operator")
        with self.assertRaises(Invalid):self.w.commit("unauthorized","player",self.w.revision,ops,role="player")
        with self.assertRaises(Invalid):self.commit("bypass",[{"op":"set","id":"chair","arcanum":"space","property":"position","value":property_value("known",[2,2,0])}])
        self.assertEqual(self.w.entity("chair")["aspects"]["space"]["properties"]["position"]["value"],[1,1,0])
        self.commit("legacy",[entity("legacy",properties={"space":{"position":property_value("known",[4,4,0])}})])
        with self.assertRaises(Invalid):self.commit("conflicting",[place("legacy")])
        self.assertIsNone(self.g.placement("legacy"))
        self.commit("adopt",[place("legacy",position=[4,4,0])])
        self.assertEqual(self.w.history("chair")[-1]["changes"][0]["op"],"geometry.place")
        self.w.close();self.w=World(self.path);self.g=Geometry(self.w)
        self.assertEqual(self.g.placement("legacy")["position"],[4,4,0])
        self.assertEqual(self.w.db.execute("SELECT schema_version FROM world_meta").fetchone()[0],CURRENT)
    def test_frame_rejection(self):
        with self.assertRaises(Invalid):self.commit("bad",[entity("outside","area"),frame("outside","building",[19,19,0])])
        with self.assertRaises(Invalid):self.commit("duplicate",[frame("room")])
        with self.assertRaises(Invalid):self.commit("badroot",[entity("root","area"),frame("root",translation=[1,0,0])])
        with self.assertRaises(Invalid):self.commit("badangle",[place("chair",yaw=45)])
        with self.assertRaises(Invalid):self.commit("badplane",[place("chair",plane="unknown")])
        self.assertIsNone(self.g.placement("chair"))
if __name__=="__main__":unittest.main()
