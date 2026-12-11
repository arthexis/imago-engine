"""Test-only bridge evidence. Never reads a live mailbox or submits requests.

Match exact durable ledger identities, not revision increments. A protocol
response is independent of a committed event and of guest application.
Only the stock fixture's known request families are recognized here.
"""
import hashlib
import json
from probes.genesis.context_bridge import REQUEST, MAX_RESPONSE
from imago_engine.projection import bounded_read
from imago_engine.ontology import Invalid

MAX_REQUESTS = 256


class BridgeEvidence:
    def __init__(self, bridge):
        self.bridge = bridge
        self.records = []

    def poll(self):
        b = self.bridge
        before = b.sequence
        # Capture intent before processing. A crash after a commit but before a
        # response stays unknown in this trace, never becomes a replay request.
        try:
            raw = bounded_read(b.root / "request", 320)
        except (FileNotFoundError, Invalid):
            return
        m = REQUEST.fullmatch(raw)
        if not m or m[1].decode() != b.runtime:
            return
        if int(m[2]) == before:
            # Only restore the exact prior response, never reread a new request.
            response = b.process(raw)
            if response is not None:
                from imago_engine.projection import atomic_write
                try: old = bounded_read(b.root / "response", MAX_RESPONSE)
                except (FileNotFoundError, Invalid): old = None
                if old != response: atomic_write(b.root / "response", response)
            return
        if int(m[2]) != before + 1:
            raise Invalid("unexpected fixture request sequence")
        if len(self.records) >= MAX_REQUESTS:
            raise Invalid("fixture bridge evidence exhausted")
        seq = int(m[2])
        record = {"sequence": seq, "base_revision": int(m[3]),
                  "verb": m[4].decode(), "target": m[5].decode(),
                  "protocol": "unknown", "ledger": []}
        self.records.append(record)
        # Process the exact bytes just captured, not a second mailbox read.
        response = b.process(raw)
        if response is None:
            record["protocol"] = "not_accepted"
            raise Invalid("fixture request not accepted; do not retry")
        from imago_engine.projection import atomic_write
        atomic_write(b.root / "response", response)
        head = response.split(b"\n", 1)[0].decode("ascii").split()
        if len(response) > MAX_RESPONSE or head[:3] != ["IMAGOC1", b.runtime, str(seq)]:
            raise Invalid("uncorrelated fixture response")
        record.update(protocol="responded", response_kind=head[4],
                      response_revision=int(head[3]))
        identity = b.runtime + "." + str(seq)
        ordinary = "ordinary." + hashlib.sha256(
            (b.actor + "\0" + identity).encode()).hexdigest()
        # Map13 setup has launch-scoped identities; cadence has sequence scope.
        # Only the initial sync may claim setup events, never subsequent polls.
        with b.w.tx():
            families = [("ordinary", ordinary), ("direct", identity),
                        ("tick", "tick." + identity), ("cadence", "cadence." + identity)]
            if record["verb"] == "sync" and seq == 1:
                families.extend((label, label + "." + b.runtime)
                                for label in ("period", "supplies", "refills", "live"))
            for label, key in families:
                row = b.w.db.execute(
                    "SELECT revision,actor,changes FROM events WHERE request_id=?",
                    (key,)).fetchone()
                if row is not None:
                    changes = json.loads(row["changes"])
                    item = {"identity_family": label, "revision": row["revision"],
                            "operations": [c["op"] for c in changes]}
                    if label == "ordinary" and len(changes) == 1:
                        item["action_result"] = changes[0]["outcome"].get("result")
                    record["ledger"].append(item)
            record["ledger"].sort(key=lambda item: item["revision"])
        # An empty ledger means no matching event in these reviewed families,
        # not a claim that no event occurred anywhere.

    def observe_guest(self, observation):
        # Sequence is allocated before a request is sent. Only a matching
        # response revision in a non-waiting state proves guest receipt.
        # Movement/render application is asserted separately by the scenario.
        seq = observation["sequence"]
        if not 1 <= seq <= len(self.records):
            return
        record = self.records[seq - 1]
        if (record["sequence"] == seq and record["protocol"] == "responded"
                and observation["revision"] == record["response_revision"]
                and observation["state"] not in ("waiting", "uncertain")
                and not observation["blocked"]):
            record.setdefault("guest_receipt_observed", {
                k: observation[k] for k in ("frame", "state", "scene",
                                             "map", "x", "y", "stance",
                                             "pending", "transfer")})
