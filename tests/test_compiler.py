import tempfile
import unittest
from pathlib import Path
from imago_engine.compiler import propose
from imago_engine.ontology import property_value
from imago_engine.world import World
from imago_engine.library import Library

def known(x):
    return property_value("known",x,"fixture")

class Compiler(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.w=World(Path(self.tmp.name)/"world.db")
        self.w.commit("seed","operator",0,[
            {"op":"create","id":"door.north","kind":"door","properties":{"matter":{"integrity":known(1)}}},
            {"op":"create","id":"lock","kind":"lock","properties":{"matter":{"fracture_resistance":known(100)}}},
            {"op":"create","id":"chamber","kind":"area"},
            {"op":"create","id":"library","kind":"area"},
            {"op":"create","id":"iris","kind":"iris"},
            {"op":"link","source":"door.north","kind":"destination","target":"chamber"},
        ],role="operator")
    def tearDown(self):
        self.w.close(); self.tmp.cleanup()
    def p(self,text,library=None):
        before=(self.w.revision,self.w.entities(),self.w.history())
        result=propose(self.w,text,library)
        self.assertFalse(result["committed"])
        self.assertEqual(before,(self.w.revision,self.w.entities(),self.w.history()))
        return result
    def test_classify_and_minimum_property(self):
        r=self.p("Reduce integrity of the door to 0.7")
        self.assertEqual(r["status"],"planned")
        self.assertEqual(r["imago"]["classification"]["principal"],"matter")
        self.assertEqual(r["imago"]["classification"]["practice"],"fraying")
        self.assertEqual(r["imago"]["classification"]["rank"],3)
        self.assertEqual(len(r["operations"]),1)
        self.assertEqual(r["operations"][0]["property"],"integrity")
        self.assertEqual(r["operations"][0]["value"]["value"],.7)
        self.assertEqual(r["expected_world_revision"],1)
    def test_query_and_time(self):
        self.assertEqual(self.p("Inspect lock matter.fracture_resistance")["result"]["value"],100)
        r=self.p("history of door")
        self.assertEqual(r["imago"]["classification"]["principal"],"time")
        self.assertEqual(r["status"],"read_only")
        self.assertEqual(r["result"][0]["revision"],1)
    def test_gaps_dont_invent_mechanics(self):
        for text,arcanum in [("make the lock brittle enough to break by hand","matter"),("crack door","matter"),("throw door off its hinges","forces")]:
            r=self.p(text)
            self.assertEqual(r["status"],"capability_gap",r)
            self.assertEqual(r["imago"]["classification"]["principal"],arcanum)
            self.assertTrue(r["capability_gaps"])
            self.assertEqual(r["operations"],[])
    def test_redirect_and_iris(self):
        r=self.p("Make door lead to library")
        self.assertEqual([x["op"] for x in r["operations"]],["unlink","link"])
        self.assertEqual(r["operations"][1]["target"],"library")
        self.assertEqual(r["imago"]["classification"]["principal"],"space")
        self.assertEqual(self.p("Make door lead to chamber")["status"],"already_satisfied")
        self.assertEqual(self.p("Make iris lead to library")["operations"][0]["kind"],"iris_destination")
    def test_clarification_and_limits(self):
        for text in ("open everything","make door lead to nowhere","create an oak door","reduce integrity of door to 0.7 then delete lock"):
            self.assertEqual(self.p(text)["status"],"clarify")
        self.assertEqual(self.p("reduce integrity of door to 2")["status"],"rejected")
        self.assertEqual(self.p("increase integrity of door to 0.5")["status"],"rejected")
        self.assertEqual(self.p("reduce integrity of door to 1")["status"],"already_satisfied")
        self.assertEqual(self.p("reduce hinge resistance of door to 1")["status"],"capability_gap")
        self.w.commit("other","operator",1,[{"op":"create","id":"door.south","kind":"door"}],role="operator")
        self.assertEqual(self.p("crack door")["candidates"],["door.north","door.south"])
        self.assertEqual(self.p("crack door.north")["status"],"capability_gap")
    def test_supernal_reuse(self):
        l=Library(Path(self.tmp.name)/"library.db")
        try:
            l.register_pattern("oak-door.v1","door",{"matter":{"material":known("oak")}})
            r=self.p("create door.south from oak-door.v1",l)
            self.assertEqual(r["status"],"planned")
            self.assertEqual(r["operations"][0]["pattern"],"oak-door.v1")
            self.assertEqual(r["operations"][0]["id"],"door.south")
            self.assertEqual(self.p("create door.south from missing.v1",l)["status"],"capability_gap")
            self.assertEqual(self.p("create door.north from oak-door.v1",l)["status"],"rejected")
        finally:
            l.close()

if __name__=="__main__":unittest.main()
