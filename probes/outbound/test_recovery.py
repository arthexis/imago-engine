import tempfile
import unittest
from pathlib import Path

from recovery import Conflict, Journal

DEVICE = "a" * 32
LAUNCH = "b" * 32
FIRST = "c" * 32
SECOND = "d" * 32


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "journal.sqlite"
        self.j = Journal(self.path)
        self.j.initialize(DEVICE, LAUNCH)
        self.g = self.j.reconnect(DEVICE, LAUNCH, 0, None, "closed")["generation"]

    def tearDown(self):
        self.j.close()
        self.tmp.cleanup()

    def cast(self):
        return self.j.issue(DEVICE, LAUNCH, self.g, FIRST, 0, "open")

    def restart(self):
        self.j.close()
        self.j = Journal(self.path)

    def test_lost_ack_reconciled_once_across_restart(self):
        self.assertTrue(self.cast()[1])
        self.restart()
        with self.assertRaises(Conflict):
            self.cast()
        r = self.j.reconnect(DEVICE, LAUNCH, 1, FIRST, "open")
        self.assertEqual((r["revision"], r["state"]), (1, "ready"))
        self.assertIsNone(self.j.pending(LAUNCH))
        self.g = r["generation"]
        self.assertFalse(self.cast()[1])
        self.assertEqual(self.cast()[0]["state"], "applied")
        self.assertEqual(self.j.acknowledge(DEVICE, LAUNCH, self.g, FIRST, 1, "open")["revision"], 1)
        self.assertTrue(self.j.issue(DEVICE, LAUNCH, self.g, SECOND, 1, "closed")[1])

    def test_unapplied_requires_explicit_retry(self):
        self.cast()
        self.j.disconnect(DEVICE, LAUNCH, self.g)
        r = self.j.reconnect(DEVICE, LAUNCH, 0, None, "closed")
        self.assertEqual(r["state"], "retryable")
        new = r["generation"]
        with self.assertRaises(Conflict):
            self.j.issue(DEVICE, LAUNCH, new, SECOND, 0, "closed")
        with self.assertRaises(Conflict):
            self.j.retry(DEVICE, LAUNCH, self.g, FIRST)
        self.assertFalse(self.j.disconnect(DEVICE, LAUNCH, self.g))
        self.assertEqual(self.j.retry(DEVICE, LAUNCH, new, FIRST)["request"], FIRST)
        self.assertEqual(self.j.acknowledge(DEVICE, LAUNCH, new, FIRST, 1, "open")["state"], "ready")

    def test_inconsistent_state_blocks(self):
        self.cast()
        r = self.j.reconnect(DEVICE, LAUNCH, 1, SECOND, "open")
        self.assertEqual(r["state"], "blocked")
        self.restart()
        self.assertEqual(self.j.reconnect(DEVICE, LAUNCH, 0, None, "closed")["state"], "blocked")

    def test_fresh_launch_requires_resync_and_wrong_device_rejected(self):
        with self.assertRaises(Conflict):
            self.j.reconnect(DEVICE, FIRST, 0, None, "closed")
        with self.assertRaises(Conflict):
            self.j.reconnect(FIRST, LAUNCH, 0, None, "closed")
        with self.assertRaises(Conflict):
            self.j.initialize(DEVICE, FIRST)

    def test_duplicate_pending_and_conflicting_payload(self):
        self.assertTrue(self.cast()[1])
        self.assertFalse(self.cast()[1])
        with self.assertRaises(Conflict):
            self.j.issue(DEVICE, LAUNCH, self.g, FIRST, 0, "closed")
        with self.assertRaises(Conflict):
            self.j.issue(DEVICE, LAUNCH, self.g, SECOND, 0, "closed")

    def test_old_connection_cannot_ack(self):
        self.cast()
        r = self.j.reconnect(DEVICE, LAUNCH, 0, None, "closed")
        with self.assertRaises(Conflict):
            self.j.acknowledge(DEVICE, LAUNCH, self.g, FIRST, 1, "open")
        self.assertEqual(r["state"], "retryable")


if __name__ == "__main__":
    unittest.main()
