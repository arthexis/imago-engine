"""Run via evennia test probes.shared.pilot_test inside a disposable game."""
from pathlib import Path
import time
import subprocess
import sys
import tempfile
from unittest.mock import patch

from django.test import override_settings
from evennia.utils.test_resources import EvenniaCommandTest
from .commands import CmdLook, CmdFill, exchange


class SharedTest(EvenniaCommandTest):
    def launch(self, *args):
        process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   text=True)
        def close():
            process.stdin.close()
            process.wait(timeout=5)
            process.stdout.close()
        self.addCleanup(close)
        return process

    def send(self, process, command):
        print(command, file=process.stdin, flush=True)
        line = process.stdout.readline().strip()
        self.assertTrue(line, command)
        return line

    def test_two_clients(self):
        self.exercise(False)

    def test_lost_confirmation(self):
        self.exercise(True)

    def exercise(self, lose_reply):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "pilot"
        host = self.launch(sys.executable, "-m", "probes.shared.host", str(root), "--manual")
        self.assertEqual(host.stdout.readline().strip(), "ready")
        native = self.launch("ruby", str(Path(__file__).with_name("map.rb")), str(root / "map"))

        def map_cmd(command, expected):
            self.assertIn(expected, self.send(native, command))

        def look():
            return self.call(CmdLook(), "")

        def fill():
            return self.call(CmdFill(), "")

        with override_settings(GENESIS_ROOT=root / "mud", GENESIS_ACCOUNT=self.account.pk):
            map_cmd("sync", "map ")
            packet = exchange(root / "mud", "wrong", "look", None)
            with self.assertRaises(StopIteration) as denied:
                while True:
                    time.sleep(next(packet))
            self.assertIsNone(denied.exception.value)
            with override_settings(GENESIS_ACCOUNT=self.account2.pk):
                self.assertIn("Not authorized", look())
                self.assertIn("Not authorized", fill())
            self.assertNotIn("neighbor.jug", look())
            self.assertNotIn("soul", look())
            self.assertIn("Not confirmed", fill())
            self.assertEqual(self.send(host, "handoff"), "denied")
            for _ in range(5):
                self.assertEqual(self.send(host, "tick"), "ok")
            self.assertIn("knocks", look())
            map_cmd("pulse", "map ")
            map_cmd("menu door.entrance", "visit_request")
            map_cmd("choose visit_request", "visit_fetch")
            map_cmd("choose visit_fetch", "message")
            map_cmd("look inventory", "neighbor.jug: 0")
            self.assertIn("neighbor.jug: 0", look())
            self.assertIn("Not confirmed", fill())
            self.assertEqual(self.send(host, "handoff"), "denied")
            for direction in "left left left down down down".split():
                map_cmd("move " + direction, "map ")
            self.assertIn("Reserve: 72", look())
            self.assertEqual(self.send(host, "handoff"), "ok")
            map_cmd("sync", "map ")
            map_cmd("move up", "error")
            self.assertIn("Not confirmed", fill())
            self.assertIn("text control", look())
            if lose_reply:
                def lost(*args):
                    receipt = yield from exchange(*args)
                    self.assertTrue(receipt["confirmed"])
                    raise TimeoutError
                with patch("probes.shared.commands.exchange", lost):
                    self.assertIn("uncertain", fill())
            else:
                self.assertIn("Filled.", fill())
            self.assertIn("Look first", fill())
            map_cmd("look inventory", "neighbor.jug: 15 portions. Reserve: 57.")
            native.stdin.close()
            native.wait(timeout=5)
            old_session = self.session
            self.teardown_session()
            self.setup_session()
            self.assertIsNot(old_session, self.session)
            self.assertIn("Look first", fill())
            self.assertIn("Reserve: 57", look())
            self.assertIn("Not confirmed", fill())
            self.assertIn("neighbor.jug: 15", look())
