import unittest
from probes.genesis.native_trace import (
    FIELDS, MAX_STEPS, NativeTrace, assert_same_fixture_trace,
)


def observation(serial=1, revision=2, frame=90):
    data = dict.fromkeys(FIELDS, 0)
    data.update(input=serial, revision=revision, frame=frame, sample_frame=frame-1,
                scene="Scene_Map", state="idle", commands="-")
    return data


class NativeTraceTests(unittest.TestCase):
    def test_unresolved_input_is_unknown_and_cannot_be_replayed(self):
        trace = NativeTrace()
        self.assertEqual(trace.start("right", 1), 1)
        self.assertEqual(trace.document()["steps"][0]["outcome"], "unknown")
        with self.assertRaises(ValueError):
            trace.start("right", 1)
        with self.assertRaises(ValueError):
            trace.observe(1, observation(serial=2), 2)
        with self.assertRaises(ValueError):
            assert_same_fixture_trace(trace.document(), trace.document())

    def test_observation_not_commit_claim(self):
        trace = NativeTrace()
        trace.start("look", 2)
        trace.observe(1, observation(), 2)
        step = trace.document()["steps"][0]
        self.assertEqual(step["outcome"], "assertions_matched")
        self.assertEqual(step["before_revision"], step["after_revision"])
        step["key"] = "changed"
        self.assertEqual(trace.document()["steps"][0]["key"], "look")
        with self.assertRaises(ValueError):
            trace.observe(1, observation(), 2)

    def test_repeat_comparison_and_divergence(self):
        def run(frame, revision=2):
            trace = NativeTrace()
            trace.start("right", 1)
            trace.observe(1, observation(revision=revision, frame=frame), revision)
            return trace.document()
        assert_same_fixture_trace(run(10), run(500))
        with self.assertRaises(AssertionError):
            assert_same_fixture_trace(run(10), run(500, 3))

    def test_reject_unknown_keys_and_extra_fields(self):
        trace = NativeTrace()
        with self.assertRaises(ValueError):
            trace.start("arbitrary", 1)
        trace.start("right", 1)
        with self.assertRaises(ValueError):
            trace.observe(1, dict(observation(), nonce="secret"), 2)
        with self.assertRaises(ValueError):
            trace.observe(1, observation(), 3)

    def test_invalid_release_serial(self):
        trace = NativeTrace()
        trace.start("right", 1)
        obs = observation()
        obs["released_input"] = 2
        with self.assertRaises(ValueError):
            trace.observe(1, obs, 2)

    def test_capacity(self):
        trace = NativeTrace()
        for serial in range(1, MAX_STEPS + 1):
            trace.start("look", 2)
            trace.observe(serial, observation(serial), 2)
        with self.assertRaises(ValueError):
            trace.start("look", 2)
