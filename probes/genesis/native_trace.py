"""Bounded native acceptance evidence for disposable Genesis fixtures only.

An observation matching the fixture assertion is not proof that a particular
world transaction committed. Frame and sample_frame distinguish observation from normalized fixture
input sampling. This recorder never sends input or imports a live session receipt.
"""
KEYS = frozenset(("look", "interact", "cancel", "confirm",
                  "up", "down", "left", "right"))
FIELDS = ("input", "sequence", "revision", "scene", "state", "map",
          "x", "y", "direction", "moving", "blocked", "commands",
          "index", "door", "book", "preview", "stance", "pending", "transfer", "grip", "portal", "released_input", "frame", "sample_frame")
MAX_STEPS = 128


class NativeTrace:
    def __init__(self, fixture="stock-apartment-v1"):
        if fixture not in ("stock-apartment-v1", "stock-map13-v1"):
            raise ValueError("unknown fixture")
        self.fixture = fixture
        self._steps = []

    def start(self, key, revision):
        if key not in KEYS or type(revision) is not int or revision < 0:
            raise ValueError("invalid fixture input")
        if len(self._steps) >= MAX_STEPS or (
            self._steps and self._steps[-1]["outcome"] != "assertions_matched"
        ):
            raise ValueError("trace full or previous input unresolved")
        serial = len(self._steps) + 1
        self._steps.append({"input": serial, "key": key,
                            "before_revision": revision, "outcome": "unknown"})
        return serial

    def observe(self, serial, observation, revision):
        if not self._steps or serial != len(self._steps):
            raise ValueError("unexpected fixture serial")
        step = self._steps[-1]
        if step["outcome"] != "unknown":
            raise ValueError("observation already recorded")
        if set(observation) != set(FIELDS):
            raise ValueError("unexpected observation fields")
        for field in FIELDS:
            value = observation[field]
            if field in ("scene", "state", "commands"):
                if not isinstance(value, str) or not 0 < len(value) <= 512:
                    raise ValueError("invalid observation string")
            elif type(value) is not int:
                raise ValueError("invalid observation integer")
        if (observation["input"] != serial or type(revision) is not int
                or revision < step["before_revision"]
                or observation["revision"] != revision
                or observation["blocked"] or not 0 <= observation["released_input"] <= serial
                or not 0 <= observation["sample_frame"] <= observation["frame"]):
            raise ValueError("uncorrelated fixture observation")
        step.update(outcome="assertions_matched", observation=dict(observation),
                    after_revision=revision)

    def document(self):
        # Return a detached copy, without runtime nonce, credentials, raw
        # mailbox content or paths. No trace field is executable.
        from copy import deepcopy
        return {"schema": 4, "fixture": self.fixture,
                "steps": deepcopy(self._steps)}


def assert_same_fixture_trace(reference, actual):
    """Compare repeated executions of the reviewed stock scenario.

    Neither reference nor actual supplies commands to the runtime. Ignore
    observation frame only; it is diagnostic and may vary by render timing.
    Reject incomplete or unknown evidence instead of treating it as success.
    """
    for trace in (reference, actual):
        if (not isinstance(trace, dict)
                or set(trace) != {"schema", "fixture", "steps"}
                or trace["schema"] != 4
                or trace["fixture"] not in ("stock-apartment-v1", "stock-map13-v1")
                or not isinstance(trace["steps"], list)
                or not 0 < len(trace["steps"]) <= MAX_STEPS):
            raise ValueError("invalid fixture trace")
    def stable(trace):
        result = []
        validator = NativeTrace(trace["fixture"])
        for step in trace["steps"]:
            if (not isinstance(step, dict)
                    or set(step) != {"input", "key", "before_revision",
                                     "outcome", "observation", "after_revision"}
                    or step["outcome"] != "assertions_matched"):
                raise ValueError("incomplete fixture trace")
            serial = validator.start(step["key"], step["before_revision"])
            if step["input"] != serial:
                raise ValueError("unexpected fixture serial")
            validator.observe(serial, step["observation"], step["after_revision"])
            obs = dict(step["observation"])
            del obs["frame"]
            del obs["sample_frame"]
            del obs["released_input"]
            if trace["fixture"] == "stock-map13-v1":
                del obs["sequence"]  # no-op live pulses are frame-scheduled
            result.append(dict(step, observation=obs))
        return result
    if reference["fixture"] != actual["fixture"] or stable(reference) != stable(actual):
        raise AssertionError("stock fixture trace diverged")
