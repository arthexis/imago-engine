import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.thoughts import Thoughts,freshness_depth
from imago_engine.ontology import Invalid

class ThoughtTest(unittest.TestCase):
    def test_recency_persistence_replay_and_authority(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"world";w=World(path)
            ctx={"controller":"sleeper.npc","principal":None,"generation":1}
            actor="sleeper.actor"
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                t=Thoughts(w)
                def think(key,subject,base=None):
                    with w.tx():return t.record_locked(key,actor,ctx,w.revision if base is None else base,subject)
                initial=t.stack(actor,context=ctx,role="adapter")
                self.assertEqual([r["subject"] for r in initial["entries"]],["sleeper.mind","concept.stairs","concept.night"])
                self.assertTrue(initial["entries"][0]["active"])
                self.assertIsNone(initial["entries"][0]["last_revision"])
                self.assertTrue(t.knows(actor,"concept.night",context=ctx,role="adapter"))
                self.assertFalse(t.knows(actor,"door.entrance",context=ctx,role="adapter"))
                a=think("first","concept.stairs")
                self.assertEqual(a,think("first","concept.stairs",1))
                self.assertEqual(w.revision,2)
                think("second","concept.night")
                think("third","concept.stairs")
                rows=t.recent(actor,context=ctx,role="adapter")
                self.assertEqual([r["subject"] for r in rows],["concept.stairs","concept.night","sleeper.mind"])
                self.assertEqual([r["last_revision"] for r in rows],[4,3,None])
                self.assertEqual(len(w.history("sleeper.mind")),4)
                self.assertEqual([r["rank"] for r in rows],[1,2,3])
                self.assertEqual([r["active"] for r in rows],[True,False,False])
                self.assertEqual(t.stack(actor,context=ctx,role="adapter",limit=1,offset=1)["entries"],rows[1:2])
                self.assertEqual([r["fresh"] for r in t._ranked("sleeper.mind",freshness_depth(1),2,0)],[True,False])
                self.assertEqual([r["fresh"] for r in t._ranked("sleeper.mind",freshness_depth(2),2,0)],[True,True])
                self.assertEqual(freshness_depth(0),1)
                with self.assertRaises(Invalid):think("unknown","door.entrance")
                self.assertEqual(w.revision,4)
                with self.assertRaises(Invalid):
                    t.recent("neighbor.actor",context=ctx,role="adapter")
                self.assertEqual([r["subject"] for r in t.recent("neighbor.actor",context={**ctx,"controller":"neighbor.npc"},role="adapter")],["neighbor.mind","concept.sleep"])
            finally:w.close()
            w=World(path)
            try:
                self.assertEqual(Thoughts(w).recent(actor,context=ctx,role="adapter"),rows)
            finally:w.close()

    def test_intrinsic_self_and_subjective_facts(self):
        with tempfile.TemporaryDirectory() as d:
            w=World(Path(d)/"world")
            try:
                w.commit("mind","operator",0,[{"op":"create","id":"stranger.mind","kind":"mind"}],role="operator")
                t=Thoughts(w)
                self.assertEqual(t._subject("stranger.mind","stranger.mind")["label"],"Yo")
                self.assertEqual(t._subject("stranger.mind","stranger.mind")["facts"],[])
                w.commit("belief","operator",1,[{"op":"mind.knowledge","mind":"stranger.mind","subject":"stranger.mind","label":"Yo","facts":[{"property":"self_image","value":"I am brave."}]}],role="operator")
                self.assertEqual(t._subject("stranger.mind","stranger.mind")["text"],"I am brave.")
                self.assertEqual(w.db.execute("SELECT COUNT(*) FROM mind_stack WHERE mind='stranger.mind'").fetchone()[0],1)
            finally:w.close()

    def test_v13_migration_keeps_dormant_entries_and_recency(self):
        import sqlite3
        from imago_engine.thoughts import install
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"world";w=World(path)
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                with w.tx():
                    install(w.db)
                    w.db.execute("INSERT INTO mind_known_subjects SELECT mind,subject,label,facts FROM mind_stack WHERE subject<>mind")
                    w.db.execute("INSERT INTO mind_thoughts VALUES('sleeper.mind','concept.night',1)")
                    from imago_engine.ontology import ARCANA
                    for view in ("space_property", "matter_property", "forces_property",
                                 "space_name", "relationship"):
                        w.db.execute("DROP VIEW " + view)
                    w.db.execute("DROP VIEW magic_available")
                    for name in ("magic_reservation", "magic_fraying_grant", "magic_fixture_account"):
                        w.db.execute("DROP TABLE " + name)
                    for table in ("matter_fraying", "spirit_resonance_zone", "property_capability", "property_definition", "space_sympathy",
                                  "subjects", *(a + "_pattern" for a in ARCANA)):
                        w.db.execute("DROP TABLE " + table)
                    w.db.execute("DROP TABLE period_visit")
                    w.db.execute("DROP TABLE ordinary_refillable")
                    w.db.execute("DROP TABLE ordinary_water_sources")
                    w.db.execute("DROP TABLE ordinary_consumables")
                    w.db.execute("DROP TABLE simulation_profile")
                    w.db.execute("DROP TABLE ordinary_item_slots")
                    w.db.execute("DROP TABLE ordinary_mobility")
                    w.db.execute("DROP TABLE ordinary_hand_load")
                    w.db.execute("DROP TABLE time_past_slices")
                    w.db.execute("DROP TABLE time_gap_anchors")
                    w.db.execute("DROP TABLE time_history_points")
                    w.db.execute("DROP TABLE fate_premonitions")
                    w.db.execute("DROP TABLE mind_influences")
                    w.db.execute("DROP TABLE life_pressure")
                    w.db.execute("DROP TABLE simulation_clock")
                    w.db.execute("DROP TABLE mind_stack")
                    w.db.execute("DELETE FROM schema_migrations WHERE version>=14")
                    w.db.execute("UPDATE world_meta SET schema_version=13")
            finally:w.close()
            w=World(path)
            try:
                rows=Thoughts(w).recent("sleeper.actor",context={"controller":"sleeper.npc","principal":None,"generation":1},role="adapter")
                self.assertEqual([r["subject"] for r in rows],["concept.night","concept.stairs","sleeper.mind"])
                self.assertEqual([r["last_revision"] for r in rows],[1,None,None])
                names={r[0] for r in w.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertIn("mind_stack",names)
                self.assertNotIn("mind_thoughts",names)
                self.assertNotIn("mind_known_subjects",names)
            finally:w.close()

if __name__=="__main__":unittest.main()
