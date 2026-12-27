import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.knowing import rehearse
from imago_engine.ontology import Invalid, property_value
from imago_engine.world import World


class KnowingTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "world"
        self.w = World(self.path)
        self.addCleanup(self.w.close)
        self.ctx = dict(controller="sleeper.npc", principal=None, generation=1)
        self.w.commit("seed", "operator", 0, playable_apartment_operations(), role="operator")
        self.edge = dict(op="space.sympathy.add", id="edge1", source="book",
                         target="door.bedroom", kind="contact", strength=310,
                         provenance="fixture.v1", visibility="reviewed")

    def ask(self, text, role="operator"):
        return rehearse(self.w, "sleeper.actor", self.ctx, "know " + text,
                        self.w.revision, role=role)

    def test_scope_and_types(self):
        self.assertIs(self.ask("door.bedroom space.traversable")["value"], False)
        self.assertEqual(self.ask("book matter.mass")["value"], .5)
        self.w.commit("motion", "operator", 1, [
            {"op":"set", "id":"door.bedroom", "arcanum":"forces", "property":"velocity",
             "value":property_value("known", [1, 2, 3], "secret.source")}], role="operator")
        result = self.ask("door.bedroom forces.velocity")
        self.assertEqual(result["value"], [1, 2, 3])
        self.assertNotIn("secret", str(result))
        for query in ("door.entrance space.traversable", "missing space.traversable",
                      "book forces.mass", "book mind.memories", "book space.name",
                      "book matter.mass; DROP TABLE entities", "book' OR 1=1 -- matter.mass"):
            self.assertEqual(self.ask(query), {"status":"unavailable", "operations":[]})
        with self.assertRaises(Invalid):
            self.ask("book matter.mass", "sleeper")
        with self.assertRaises(Invalid):
            rehearse(self.w, "sleeper.actor", self.ctx, "know book matter.mass", 1, role="operator")
        self.assertFalse(self.w.db.in_transaction)
        self.assertEqual(self.w.revision, 2)

    def test_links(self):
        def commit(key, base, *ops):
            return self.w.commit(key, "operator", base, list(ops), role="operator")
        query = "book space.sympathy to door.bedroom"
        with self.assertRaises(Invalid):
            commit("abort", 1, self.edge, dict(self.edge, id="collision"))
        self.assertEqual(self.w.revision, 1)
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM space_sympathy").fetchone()[0], 0)
        ops = (self.edge, dict(self.edge, id="private", kind="association", visibility="hidden"),
               dict(self.edge, id="far", target="door.entrance"))
        commit("add", 1, *ops)
        self.assertTrue(commit("add", 1, *ops)["duplicate"])
        self.assertEqual(self.ask(query)["value"], [{"kind":"contact", "strength":310}])
        for q in ("book space.sympathy to door.entrance", "door.bedroom space.sympathy to book"):
            self.assertEqual(self.ask(q)["status"], "unavailable")
        commit("end", 2, {"op":"space.sympathy.end", "id":"edge1"})
        self.assertEqual(self.ask(query)["status"], "unavailable")
        self.assertEqual(len(self.w.history("book")), 3)
        self.assertEqual(self.w.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_cli_and_catalog_gate(self):
        cmd = [sys.executable, "-m", "imago_engine", "--world", str(self.path),
               "rehearse-knowing", "sleeper.actor", "--controller", "sleeper.npc",
               "--generation", "1", "--revision", "1", "know book matter.mass"]
        self.assertEqual(json.loads(subprocess.check_output(cmd))["unit"], "kg")
        self.w.db.execute("DELETE FROM property_capability WHERE property='mass'")
        self.assertEqual(self.ask("book matter.mass")["status"], "unavailable")

    def test_subject_join_and_absence(self):
        from imago_engine.ontology import ARCANA
        db = self.w.db
        self.assertEqual([r[1] for r in db.execute("PRAGMA table_info(subjects)")],
                         ["subject_id", *ARCANA])
        self.assertEqual(len(list(db.execute("PRAGMA foreign_key_list(subjects)"))), 11)
        self.assertEqual(len(list(db.execute("PRAGMA index_list(subjects)"))), 11)
        sql = """SELECT u.space,u.matter,u.death FROM subjects u
                 JOIN space_pattern s ON u.space=s.pattern_id
                 JOIN matter_pattern m ON u.matter=m.pattern_id WHERE u.subject_id='book'"""
        ids = tuple(db.execute(sql).fetchone())
        self.assertIsNone(ids[2])
        self.w.commit("link", "operator", 1, [self.edge], role="operator")
        with_db = World(self.path)
        try:
            self.assertEqual(tuple(with_db.db.execute(sql).fetchone()), ids)
            self.assertEqual(with_db.db.execute("SELECT pattern_id FROM space_sympathy").fetchone()[0], ids[0])
            self.assertEqual(with_db.revision, 2)
        finally:
            with_db.close()
