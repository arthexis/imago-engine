import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from imago_engine.casting import Casting
from imago_engine.world import World,Conflict,encode
from imago_engine.ontology import Invalid,property_value
from imago_engine.library import Library

def known(x):
    return property_value("known",x,"test")

class Cast(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"world.db"
        self.w=World(self.path)
        self.w.commit("seed","operator",0,[
            {"op":"create","id":"door","kind":"door","properties":{"matter":{"integrity":known(1)}}},
            {"op":"create","id":"room","kind":"area"},
            {"op":"create","id":"library","kind":"area"},
            {"op":"link","source":"door","kind":"destination","target":"room"},
        ],role="operator")
        self.c=Casting(self.w)
    def tearDown(self):
        self.w.close();self.tmp.cleanup()
    def preview(self,intent="reduce integrity of door to 0.7"):
        return self.c.preview(intent,actor="operator",role="operator")
    def cast(self,p):
        return self.c.cast(p["preview_id"],actor="operator",role="operator")
    def test_durable_atomic_cast(self):
        p=self.preview()
        self.assertEqual(self.w.revision,1)
        self.assertEqual(self.preview()["preview_id"],p["preview_id"])
        self.w.close();self.w=World(self.path);self.c=Casting(self.w)
        before=self.w.entity("door")
        r=self.cast(p)
        self.assertEqual(r["revision"],2)
        self.assertEqual(r["manifestation"],"not_integrated")
        after=self.w.entity("door")
        self.assertEqual(after["aspects"]["matter"]["properties"]["integrity"]["value"],.7)
        for a in set(before["aspects"])-{"matter","time"}:
            self.assertEqual(before["aspects"][a],after["aspects"][a])
        self.assertEqual(self.w.history("door")[-1]["request_id"],"imago."+p["preview_id"])
        self.assertTrue(self.cast(p)["duplicate"])
        self.assertEqual(self.w.revision,2)
        self.assertNotIn("preview_id",self.preview())
    def test_stale_and_authority(self):
        p=self.preview()
        with self.assertRaises(Invalid):
            self.c.cast(p["preview_id"],actor="other",role="operator")
        with self.assertRaises(Invalid):
            self.c.cast(p["preview_id"],actor="operator",role="sleeper")
        with self.assertRaises(Invalid):
            self.c.preview("crack door",actor="operator",role="sleeper")
        self.w.commit("other","operator",1,[{"op":"create","id":"key","kind":"key"}],role="operator")
        with self.assertRaises(Conflict):self.cast(p)
        self.assertEqual(self.w.revision,2)
    def test_tampering_and_no_capability(self):
        p=self.preview()
        self.w.db.execute("UPDATE imago_previews SET body=replace(body,'0.7','0.6') WHERE id=?",(p["preview_id"],))
        with self.assertRaises(Conflict): self.cast(p)
        self.assertEqual(self.w.revision,1)
        for intent in ("crack door","history of door","reduce integrity of door to 1"):
            self.assertNotIn("preview_id",self.preview(intent))
    def test_rollback_unrelated_mutation(self):
        p=self.preview()
        original=self.w._apply
        def corrupt(op,rev):
            result=original(op,rev)
            original({"op":"set","id":"room","arcanum":"matter","property":"mass","value":known(5)},rev)
            return result
        with patch.object(self.w,"_apply",side_effect=corrupt):
            with self.assertRaises(Conflict):self.cast(p)
        self.assertEqual(self.w.revision,1)
        self.assertEqual(self.w.entity("room")["aspects"]["matter"]["properties"]["mass"]["state"],"unknown")
        self.assertEqual(self.w.entity("door")["aspects"]["matter"]["properties"]["integrity"]["value"],1)
        self.assertIsNone(self.w.db.execute("SELECT committed_revision FROM imago_previews").fetchone()[0])
        self.assertEqual(self.cast(p)["revision"],2)
    def test_redirect_and_pattern(self):
        p=self.preview("make door lead to library")
        self.assertEqual(self.cast(p)["revision"],2)
        self.assertEqual(self.w.relations("door")[0]["target"],"library")
        l=Library(Path(self.tmp.name)/"library.db")
        try:
            l.register_pattern("oak.v1","door",{"matter":{"material":known("oak")}})
            self.c=Casting(self.w,l)
            p=self.preview("create door.south from oak.v1")
            self.assertEqual(self.cast(p)["revision"],3)
            self.assertEqual(self.w.entity("door.south")["pattern"],"oak.v1")
        finally:l.close()

if __name__=="__main__":unittest.main()
