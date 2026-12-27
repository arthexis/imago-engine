import io
import tempfile
import unittest
import wave
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.ontology import property_value
from imago_engine.soundscape import resolve, TRACKS, CUES
from probes.genesis.audio_assets import assets, RATE, APARTMENT_SECONDS, APARTMENT_MELODY, APARTMENT_HARMONY

class SoundscapeTest(unittest.TestCase):
    def test_resonance_is_not_track_identity(self):
        with tempfile.TemporaryDirectory() as d:
            w=World(Path(d)/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                self.assertEqual(resolve(w,"bedroom")["track"],"restful")
                self.assertEqual(resolve(w,"living")["track"],"domestic")
                self.assertEqual(resolve(w,"landing")["track"],"transit")
                self.assertEqual(resolve(w,"building")["track"],"silence")
                w.commit("change","operator",1,[{"op":"set","id":"bedroom","arcanum":"spirit","property":"resonance",
                    "value":property_value("known","unreviewed","test")}],role="operator")
                self.assertEqual(resolve(w,"bedroom")["track"],"silence")
                self.assertEqual(w.revision,2)
            finally:w.close()
    def test_period_home_resonance_continuity(self):
        with tempfile.TemporaryDirectory() as d:
            w=World(Path(d)/"world")
            try:
                w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
                w.commit("period","operator",1,[{"op":"period.setup","actor":"sleeper.actor",
                    "context":{"controller":"sleeper.npc","principal":None,"generation":1}}],role="operator")
                for room in ("bedroom","living"):
                    self.assertEqual(resolve(w,room)["track"],"apartment")
                    self.assertEqual(w.entity(room)["aspects"]["spirit"]["properties"]["resonance"]["value"],"home")
                self.assertEqual(resolve(w,"landing")["track"],"transit")
                self.assertEqual(resolve(w,"building")["track"],"silence")
            finally:w.close()
    def test_local_spirit_via_native_mailbox(self):
        from imago_engine.ontology import Invalid
        from probes.genesis.context_bridge import Bridge

        zone = {"id": "desk", "source": "fixture.v1", "plane": "physical",
                "visibility": "public", "strength": 300, "quality": "restful",
                "rect_mm": [1300, 2000, 1400, 3000]}
        hidden = dict(zone, id="secret", visibility="hidden", quality="transit",
                      strength=1000, rect_mm=[0, 0, 5000, 5000])

        def ops(*zones):
            return [{"op": "set", "id": "bedroom", "arcanum": "spirit",
                     "property": "resonance", "value": property_value("known", "home", "fixture")},
                    *(dict(z, op="spirit.zone.set", frame="bedroom") for z in zones)]

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "world"
            mail = Path(d) / "mail"
            mail.mkdir(mode=0o700)
            w = World(path)
            try:
                w.commit("seed", "operator", 0, playable_apartment_operations(), role="operator")
                for bad in (ops(zone, dict(hidden, plane="other")), ops(dict(zone, strength=True)),
                            ops(dict(zone, visibility="private")), ops(dict(zone, rect_mm=[0]*4))):
                    with self.assertRaises(Invalid):
                        w.commit("bad", "operator", 1, bad, role="operator")
                with self.assertRaises(Invalid):
                    w.commit("fake", "player", 1, ops(zone), role="player")
                point = (1300, 2300, 875)
                def track():
                    return resolve(w, "bedroom", listener_mm=point)["track"]
                tie = dict(zone, id="chair", strength=200)
                w.commit("tie", "operator", 1, ops(zone, tie), role="operator")
                self.assertEqual(track(), "apartment")
                w.commit("hide", "operator", 2, ops(hidden, tie, zone), role="operator")
                self.assertEqual(track(), "apartment")
                mix = ops(zone, hidden, dict(tie, strength=201))
                w.commit("mix", "operator", 3, mix, role="operator")
                self.assertEqual(track(), "restful")
                base = w.entity("bedroom")["aspects"]["spirit"]["properties"]["resonance"]["value"]
                self.assertEqual(TRACKS.get(base, "silence"), "apartment")
                self.assertEqual(resolve(w, "bedroom")["track"], "apartment")
                self.assertEqual(w.db.execute("SELECT count(*) FROM spirit_resonance_zone").fetchone()[0], 3)
                self.assertEqual(resolve(w, "bedroom", listener_mm=(1400, 2300, 875))["track"], "apartment")
            finally:
                w.close()
            w = World(path)
            try:
                w.commit("mix", "operator", 3, mix, role="operator")
                self.assertEqual(w.revision, 4)
                ctx = {"controller": "sleeper.npc", "principal": None, "generation": 1}
                bridge = Bridge(w, mail, "sleeper.actor", ctx, native_map=True)
                prefix = "IMAGOC1 " + bridge.runtime
                sync = bridge.process((prefix + " 1 0 sync map3\n").encode())
                self.assertIn(b"AUDIO restful none", sync)
                move = (prefix + " 2 4 move right\n").encode()
                receipt = bridge.process(move)
                self.assertIn(b"AUDIO apartment step", receipt)
                self.assertEqual(bridge.process(move), receipt)
                self.assertEqual(w.revision, 5)
                for token in (b"secret", b"transit", b"fixture.v1", b"strength"):
                    self.assertNotIn(token, sync + receipt)
                w.commit("remove", "operator", 5, [
                    {"op":"spirit.zone.remove", "frame":"bedroom", "id":"desk"}], role="operator")
                self.assertEqual(track(), "apartment")
            finally:
                w.close()

    def test_upgrade_from_25(self):
        from imago_engine.ontology import Invalid
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "db"
            w = World(path)
            try:
                w.commit("seed", "operator", 0, playable_apartment_operations(), role="operator")
                original = w.entity("bedroom")
                history = w.history()
                with w.tx():
                    w.db.execute("DROP VIEW magic_available")
                    for name in ("magic_reservation", "magic_fraying_grant", "magic_fixture_account"):
                        w.db.execute("DROP TABLE " + name)
                    w.db.execute("DROP TABLE matter_fraying")
                    w.db.execute("DELETE FROM property_capability WHERE practice='fraying'")
                    w.db.execute("DROP TABLE spirit_resonance_zone")
                    w.db.execute("DELETE FROM property_definition WHERE owner='spirit'")
                    w.db.execute("DELETE FROM schema_migrations WHERE version>=26")
                    w.db.execute("UPDATE world_meta SET schema_version=25")
            finally:
                w.close()
            w = World(path)
            try:
                self.assertEqual(w.history(), history)
                self.assertEqual(w.entity("bedroom"), original)
                self.assertEqual(resolve(w, "bedroom", listener_mm=(0,0,0))["track"], "restful")
                with self.assertRaises(Invalid):
                    w.commit("bad", "operator", 1, [{"op":"set", "id":"bedroom",
                        "arcanum":"spirit", "property":"resonance",
                        "value":property_value("known", {"zones":[]}, "fixture")}], role="operator")
                self.assertEqual(w.revision, 1)
                self.assertEqual(w.db.execute("PRAGMA foreign_key_check").fetchall(), [])
            finally:
                w.close()

    def test_original_assets_match_reviewed_catalog(self):
        files=dict(assets())
        expected={"Audio/BGM/Imago_"+id+".wav" for id in TRACKS.values()}
        expected|={"Audio/SE/Imago_"+id+".wav" for id in CUES-{"none"}}
        self.assertEqual(set(files),expected)
        for name,data in files.items():
            with wave.open(io.BytesIO(data)) as w:
                self.assertEqual((w.getnchannels(),w.getsampwidth(),w.getframerate()),(1,2,RATE))
                self.assertGreater(w.getnframes(),0)
                if "/BGM/" in name:self.assertEqual(w.getnframes(),round(RATE*(APARTMENT_SECONDS if name.endswith("apartment.wav") else 8)))
                if name.endswith("apartment.wav"):
                    import struct
                    values=struct.unpack("<"+"h"*w.getnframes(),w.readframes(w.getnframes()))
                    self.assertEqual((values[0],values[-1]),(0,0))
                    self.assertGreater(max(abs(v) for v in values),1000)
                    self.assertLess(max(abs(v) for v in values),20000)
        self.assertEqual(len(APARTMENT_MELODY),len(APARTMENT_HARMONY))
        self.assertTrue(all(sum(d for _,d in bar)==3 for bar in APARTMENT_MELODY))
if __name__=="__main__":unittest.main()
