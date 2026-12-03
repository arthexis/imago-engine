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
