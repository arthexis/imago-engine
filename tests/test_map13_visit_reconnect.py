"""Deterministic host/bridge visit and reconnect; not native guest acceptance."""
import tempfile
import unittest
from pathlib import Path

from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations, place
from imago_engine.period1967 import state, minute, JUG
from imago_engine.projection import atomic_write
from probes.genesis.context_bridge import Bridge
from probes.genesis.bridge_evidence import BridgeEvidence


class Map13VisitReconnectTests(unittest.TestCase):
    def scenario(self, root):
        clock=[0.0]
        ctx={"controller":"sleeper.npc","principal":None,"generation":1}
        path=root/"fixture.db"
        w=World(path)
        trace=[]
        def launch(name):
            box=root/name
            box.mkdir(mode=0o700)
            bridge=Bridge(w,box,"sleeper.actor",ctx,native_map=True,
                          clock=lambda:clock[0],period_realtime=True)
            return bridge, BridgeEvidence(bridge)
        def send(verb,target):
            seq=b.sequence+1
            raw=f"IMAGOC1 {b.runtime} {seq} {w.revision} {verb} {target}\n".encode()
            atomic_write(b.root/"request",raw)
            evidence.poll()
            row=evidence.records[-1]
            self.assertNotEqual(row["response_kind"],"error",row)
            self.assertEqual(row["response_revision"],w.revision)
            trace.append((verb,target,row["response_kind"],w.revision,
                          state(w.db)["phase"],minute(w.db),
                          tuple((r["identity_family"],r["revision"]) for r in row["ledger"])))
            return raw,row
        def pulse_until(phase,limit=80):
            for _ in range(limit):
                if state(w.db)["phase"]==phase:
                    return
                clock[0]+=1.0
                send("pulse","map13")
            self.assertEqual(state(w.db)["phase"],phase)
        def position(x,y,tag):
            # Explicit disposable authoring checkpoint, not a claim of native traversal.
            w.commit("fixture."+tag,"operator",w.revision,
                     [place("sleeper.body","living",[x,y,0],[.6,.6,1.75],layer="inhabitants")],
                     role="operator")
        def water():
            return w.db.execute("SELECT units FROM ordinary_water_sources").fetchone()[0]
        try:
            w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
            b,evidence=launch("before")
            send("sync","map13")
            pulse_until("knocking")
            self.assertEqual(minute(w.db),540)
            self.assertEqual(water(),72)
            position(4,2,"door")
            raw,row=send("visit_fetch","door.entrance")
            self.assertEqual(state(w.db)["phase"],"waiting_fetch")
            self.assertIn(JUG,[i["id"] for i in b.game.inventory("sleeper.actor")])
            # Known terminal exact retry may restore the response, never a new event.
            old_response=(b.root/"response").read_bytes()
            rev=w.revision
            evidence.poll()
            self.assertEqual(w.revision,rev)
            self.assertEqual((b.root/"response").read_bytes(),old_response)
            # New mailbox/runtime after host restart; old request cannot be admitted.
            old_raw=raw
            w.close()
            w=World(path)
            clock[0]+=3600
            b,evidence=launch("after")
            self.assertIsNone(b.process(old_raw))
            send("sync","map13")
            self.assertEqual(w.revision,rev)
            self.assertEqual(minute(w.db),540)
            self.assertEqual(state(w.db)["phase"],"waiting_fetch")
            send("pulse","map13")
            self.assertEqual(w.revision,rev)
            position(1,5,"refill")
            send("refill",JUG)
            self.assertEqual(water(),57)
            position(4,2,"return")
            send("visit_return","door.entrance")
            self.assertNotIn(JUG,[i["id"] for i in b.game.inventory("sleeper.actor")])
            pulse_until("departed")
            self.assertEqual(b.game.g.placement("neighbor.body")["frame"],"stairs.lower")
            self.assertEqual(water(),57)
            self.assertNotIn(b.runtime,repr(trace))
            return trace
        finally:
            w.close()

    def test_deterministic_complete_fetch_visit_and_restart(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/"a",Path(d)/"b"
            a.mkdir()
            b.mkdir()
            self.assertEqual(self.scenario(a),self.scenario(b))
