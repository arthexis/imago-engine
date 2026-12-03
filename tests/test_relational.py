import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from imago_engine.migrations import V1,CURRENT
from imago_engine.world import World,encode
from imago_engine.ontology import Invalid,new_aspects
from imago_engine.compiler import resolve,Unresolved,Imago,Factors,_plan
from imago_engine.ontology import Classification
from imago_engine.imperial import Impact,Authority

class Relational(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"world.db"
    def tearDown(self):self.tmp.cleanup()
    def old_world(self,invalid=False):
        db=sqlite3.connect(self.path)
        for sql in V1:db.execute(sql)
        doc={"id":"door.north","kind":"door","pattern":None,"aspects":new_aspects()}
        doc["aspects"]["matter"]["properties"].pop("condition")
        db.execute("INSERT INTO entities VALUES(?,?)",(doc["id"],encode(doc)))
        change={"op":"create","subjects":["missing" if invalid else doc["id"]],"before":None,"after":doc}
        db.execute("INSERT INTO events VALUES(1,'old','actor','fingerprint',?)",(encode([change]),))
        db.execute("UPDATE world_meta SET revision=1")
        db.commit();db.close()
        return doc,encode([change])
    def test_upgrade_preserves_documents_and_events(self):
        doc,changes=self.old_world()
        w=World(self.path)
        try:
            self.assertEqual(w.entity("door.north"),doc)
            self.assertEqual(w.db.execute("SELECT changes FROM events").fetchone()[0],changes)
            self.assertEqual(w.db.execute("SELECT schema_version FROM world_meta").fetchone()[0],CURRENT)
            self.assertEqual(w.history("door.north")[0]["request_id"],"old")
            self.assertEqual(resolve(w,"door north"),"door.north")
            self.assertEqual(w.revision,1)
        finally:w.close()
        w=World(self.path)
        try:self.assertEqual(w.db.execute("SELECT count(*) FROM schema_migrations").fetchone()[0],CURRENT)
        finally:w.close()
    def test_failed_migration_is_atomic(self):
        self.old_world(invalid=True)
        with self.assertRaises(sqlite3.IntegrityError):World(self.path)
        db=sqlite3.connect(self.path)
        try:
            self.assertEqual(db.execute("SELECT schema_version FROM world_meta").fetchone()[0],1)
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='event_subjects'").fetchone())
        finally:db.close()
    def test_indexed_subjects_history_and_relationships(self):
        w=World(self.path)
        try:
            w.commit("seed","actor",0,[
                {"op":"create","id":"door.north","kind":"door","aliases":["North Gate","NORTH gate"]},
                {"op":"create","id":"door.south","kind":"door","aliases":["gate"]},
                {"op":"create","id":"room","kind":"area","aliases":["gate"]},
                {"op":"link","source":"door.north","kind":"destination","target":"room"}],role="operator")
            self.assertEqual(resolve(w,"North Gate"),"door.north")
            self.assertEqual(resolve(w,"gate",{"door"}),"door.south")
            with self.assertRaises(Unresolved):resolve(w,"gate")
            self.assertEqual(resolve(w,"door.north"),"door.north")
            self.assertEqual(w.relations("room")[0]["source"],"door.north")
            w.commit("unlink","actor",1,[{"op":"unlink","source":"door.north","kind":"destination","target":"room"}],role="operator")
            self.assertEqual([e["revision"] for e in w.history("room",after=1,limit=1)],[2])
            self.assertEqual(w.db.execute("SELECT count(*) FROM event_subjects").fetchone()[0],5)
            plan=" ".join(str(tuple(r)) for r in w.db.execute("EXPLAIN QUERY PLAN SELECT revision FROM event_subjects WHERE entity=? AND revision>? ORDER BY revision",("room",0)))
            self.assertIn("SEARCH",plan)
            self.assertNotIn("SCAN event_subjects",plan)
        finally:w.close()
    def test_imperial_scope_and_authority(self):
        for scope,rank in (("instance_script",6),("new_archetype",7),("finite_pattern_set",7),("specific_reference_erasure",7),("class_rule",8),("domain_rule",8)):
            i=Impact(scope,"space","room")
            self.assertEqual(i.classification.rank,rank)
            with self.assertRaises(Invalid):Authority("operator",(("space",9),)).check((i,))
            self.assertEqual(Authority("archmaster",(("space",rank),)).check((i,))[0].rank,rank)
            with self.assertRaises(Invalid):Authority("archmaster",(("time",9),)).check((i,))
        i=Impact("arcanum_window","time","time",60)
        self.assertEqual(i.classification.rank,9)
        with self.assertRaises(Invalid):Impact("arcanum_window","time","time")
        with self.assertRaises(Invalid):Impact("new_game","space","game")
        with self.assertRaises(Invalid):Authority("archmaster",(("time",10),))
        w=World(self.path)
        try:
            p=Imago("imperial",Classification("dominions","space"),"missing","redirect",{},Factors(),0)
            self.assertEqual(_plan(w,p)["status"],"rejected")
            self.assertEqual(w.revision,0)
        finally:w.close()

if __name__=="__main__":unittest.main()
