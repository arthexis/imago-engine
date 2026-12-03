import tempfile
import unittest
from pathlib import Path
from imago_engine.ontology import ARCANA,PRACTICES,Classification,Invalid,property_value
from imago_engine.world import World,Conflict
from imago_engine.library import Library

def known(x):
    return property_value("known",x,"test")

class Semantic(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"world.db"
        self.w=World(self.path)
    def tearDown(self):
        self.w.close(); self.tmp.cleanup()
    def commit(self,r,rev,ops,role="operator"):
        return self.w.commit(r,"author",rev,ops,role=role)
    def seed(self):
        return self.commit("seed",0,[{"op":"create","id":"door","kind":"door","properties":{"forces":{"velocity":known([0,0,0])}}},{"op":"create","id":"room","kind":"area"},{"op":"create","id":"room2","kind":"area"}])
    def test_vocabulary_and_defaults(self):
        self.assertEqual(len(ARCANA),10);self.assertEqual(len(PRACTICES),18)
        self.assertEqual(Classification("weaving","matter").rank,3)
        self.seed()
        a=self.w.entity("door")["aspects"]
        self.assertEqual(set(a),set(ARCANA))
        self.assertEqual(a["forces"]["properties"]["velocity"]["value"],[0,0,0])
        self.assertEqual(a["matter"]["properties"]["mass"]["state"],"unknown")
        self.assertEqual(a["time"]["properties"]["created_revision"]["value"],1)
    def test_time_and_minimal_change(self):
        self.seed(); before=self.w.entity("door")
        self.commit("crack",1,[{"op":"set","id":"door","arcanum":"matter","property":"integrity","value":known(.7)}])
        after=self.w.entity("door")
        for a in set(ARCANA)-{"matter","time"}:
            self.assertEqual(before["aspects"][a],after["aspects"][a])
        self.assertEqual(self.w.history("door")[-1]["changes"][0]["before"]["state"],"unknown")
        self.assertEqual(after["aspects"]["time"]["properties"]["modified_revision"]["value"],2)
    def test_rollback_authority_and_idempotency(self):
        self.seed()
        with self.assertRaises(Invalid):
            self.commit("bad",1,[{"op":"create","id":"temp","kind":"object"},{"op":"set","id":"door","arcanum":"time","property":"created_revision","value":known(0)}])
        self.assertEqual(self.w.revision,1)
        with self.assertRaises(Invalid): self.w.entity("temp")
        with self.assertRaises(Invalid): self.commit("sleeper",1,[{"op":"create","id":"x","kind":"object"}],role="sleeper")
        self.assertTrue(self.seed()["duplicate"])
        with self.assertRaises(Conflict): self.commit("seed",1,[{"op":"create","id":"x","kind":"object"}])
        with self.assertRaises(Conflict): self.commit("stale",0,[{"op":"create","id":"x","kind":"object"}])
        self.w.close();self.w=World(self.path)
        self.assertEqual(self.w.revision,1);self.assertTrue(self.seed()["duplicate"])
    def test_space_destinations(self):
        self.seed()
        self.commit("link",1,[{"op":"link","source":"door","kind":"destination","target":"room"}])
        with self.assertRaises(Conflict):
            self.commit("bad",2,[{"op":"link","source":"door","kind":"destination","target":"room2"}])
        self.commit("redirect",2,[{"op":"unlink","source":"door","kind":"destination","target":"room"},{"op":"link","source":"door","kind":"destination","target":"room2"}])
        self.assertEqual(self.w.relations("door")[0]["target"],"room2")
        self.assertEqual(len(self.w.history("room")),3)
    def test_library_reuse(self):
        l=Library(Path(self.tmp.name)/"library.db")
        try:
            l.register_pattern("oak-door.v1","door",{"matter":{"material":known("oak")}})
            a=l.instantiate("oak-door.v1","a");b=l.instantiate("oak-door.v1","b")
            self.commit("create",0,[a,b])
            self.commit("damage",1,[{"op":"set","id":"a","arcanum":"matter","property":"integrity","value":known(.7)}])
            self.assertEqual(self.w.entity("b")["aspects"]["matter"]["properties"]["integrity"]["state"],"unknown")
            sig={"material":"oak","condition":"cracked","facing":"north"}
            kw={"provenance":"original test fixture","license":"test only"}
            digest=l.register_variant("oak-door.v1",sig,"sprite","pixel32",b"fixture-bytes",**kw)
            self.assertEqual(l.register_variant("oak-door.v1",sig,"sprite","pixel32",b"fixture-bytes",**kw),digest)
            self.assertEqual(l.asset(l.lookup("oak-door.v1",sig,"sprite","pixel32")["hash"]),b"fixture-bytes")
            self.assertIsNone(l.lookup("oak-door.v1",{"condition":"intact"},"sprite","pixel32"))
            with self.assertRaises(Conflict):
                l.register_variant("oak-door.v1",sig,"sprite","pixel32",b"different",**kw)
            self.assertEqual(l.db.execute("SELECT count(*) FROM assets").fetchone()[0],1)
        finally: l.close()

if __name__=="__main__":unittest.main()
