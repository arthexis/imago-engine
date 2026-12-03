import io
import tempfile
import unittest
import wave
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.ontology import property_value
from imago_engine.soundscape import resolve, TRACKS, CUES
from probes.genesis.audio_assets import assets, RATE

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
    def test_original_assets_match_reviewed_catalog(self):
        files=dict(assets())
        expected={"Audio/BGM/Imago_"+id+".wav" for id in TRACKS.values()}
        expected|={"Audio/SE/Imago_"+id+".wav" for id in CUES-{"none"}}
        self.assertEqual(set(files),expected)
        for name,data in files.items():
            with wave.open(io.BytesIO(data)) as w:
                self.assertEqual((w.getnchannels(),w.getsampwidth(),w.getframerate()),(1,2,RATE))
                self.assertGreater(w.getnframes(),0)
                if "/BGM/" in name:self.assertEqual(w.getnframes(),RATE*8)
if __name__=="__main__":unittest.main()
