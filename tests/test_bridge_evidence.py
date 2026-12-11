import tempfile
import unittest
from pathlib import Path
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.projection import atomic_write
from probes.genesis.context_bridge import Bridge
from probes.genesis.bridge_evidence import BridgeEvidence


class BridgeEvidenceTests(unittest.TestCase):
    def test_exact_ordinary_identity_and_read_only_response(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            box = root / "mailbox"
            box.mkdir(mode=0o700)
            w = World(root / "world.db")
            self.addCleanup(w.close)
            w.commit("seed", "operator", 0, playable_apartment_operations(), role="operator")
            b = Bridge(w, box, "sleeper.actor", {
                "controller": "sleeper.npc", "principal": None, "generation": 1},
                native_map=True)
            evidence = BridgeEvidence(b)
            def send(seq, verb, target):
                atomic_write(box / "request", (
                    f"IMAGOC1 {b.runtime} {seq} {w.revision} {verb} {target}\n").encode())
                evidence.poll()
            send(1, "sync", "map")
            self.assertEqual(evidence.records[-1]["ledger"], [])
            send(2, "move", "right")
            row = evidence.records[-1]
            self.assertEqual(row["response_kind"], "map")
            self.assertEqual(row["ledger"][0]["identity_family"], "ordinary")
            self.assertEqual(row["ledger"][0]["revision"], w.revision)
            self.assertNotIn(b.runtime, repr(evidence.records))
            evidence.poll()
            self.assertEqual(len(evidence.records), 2)
            self.assertEqual(w.revision, row["response_revision"])

    def test_map13_setup_portal_and_seat_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            box = root / "mailbox"
            box.mkdir(mode=0o700)
            w = World(root / "world.db")
            try:
                w.commit("seed", "operator", 0, playable_apartment_operations(), role="operator")
                b = Bridge(w, box, "sleeper.actor", {
                    "controller": "sleeper.npc", "principal": None, "generation": 1},
                    native_map=True, clock=lambda: 0.0)
                evidence = BridgeEvidence(b)
                def send(verb, target):
                    seq = b.sequence + 1
                    atomic_write(box / "request", (
                        f"IMAGOC1 {b.runtime} {seq} {w.revision} {verb} {target}\n").encode())
                    evidence.poll()
                    return evidence.records[-1]
                setup = send("sync", "map13")
                self.assertEqual(setup["response_kind"], "map")
                self.assertEqual({r["identity_family"] for r in setup["ledger"]},
                                 {"period", "live"})
                rev = w.revision
                self.assertEqual(send("pulse", "map13")["ledger"], [])
                self.assertEqual(w.revision, rev)
                for verb, target in (("move", "right"), ("move", "right"),
                                     ("open", "door.bedroom"), ("move", "right"),
                                     ("move", "right"), ("move", "right")):
                    row = send(verb, target)
                    self.assertEqual(len(row["ledger"]), 1, row)
                    self.assertEqual(row["ledger"][0]["identity_family"], "ordinary")
                self.assertEqual(b.game.g.placement("sleeper.body")["position"], [2, 2, 0])
                self.assertEqual(b.game.g.placement("sleeper.body")["frame"], "living")
                row = send("move", "up")
                self.assertEqual(row["response_kind"], "error")
                self.assertEqual(row["ledger"], [])
                row = send("sit", "chair")
                self.assertEqual(row["response_kind"], "message")
                self.assertEqual(len(row["ledger"]), 1)
                row = send("stand", "self")
                self.assertEqual(row["response_kind"], "message")
                self.assertEqual(len(row["ledger"]), 1)
                self.assertEqual(b.game.g.placement("sleeper.body")["position"], [2, 2, 0])
                self.assertNotIn(b.runtime, repr(evidence.records))
            finally:
                w.close()
