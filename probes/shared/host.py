"""Disposable Linux pilot. One event loop owns all Genesis transactions."""
import argparse
import select
import time
import re
import json
from pathlib import Path
import secrets
import sys

from imago_engine.consumption import refill_check
from imago_engine.genesis_fixture import playable_apartment_operations, place
from imago_engine.ontology import Invalid
from imago_engine.period1967 import RESIDENT, SOURCE, JUG, minute, state
from imago_engine.world import World
from imago_engine.projection import atomic_write, bounded_read
from probes.genesis.context_bridge import Bridge, PERIOD_STRIDE_SECONDS


class Apartment(Bridge):
    def __init__(self, root):
        root.mkdir(mode=0o700)
        mail = root / "map"
        mail.mkdir(mode=0o700)
        world = World(root / "world")
        # Only the host advances simulation time. Map pulses refresh snapshots.
        super().__init__(world, mail, RESIDENT,
                         dict(controller="sleeper.npc", principal=None, generation=1),
                         native_map=True, minute_seconds=float("inf"))
        self.key = secrets.token_hex(32)
        self.text_control = False
        self.commit(playable_apartment_operations())
        self.commit([dict(op="period.setup", actor=RESIDENT, context=self.context)])
        self.commit([dict(op="simulation.enable")])
        self.commit([place("sleeper.body", "living", [4, 2, 0],
                           [.6, .6, 1.75], layer="inhabitants")])
        self.mud = root / "mud"
        self.mud.mkdir(mode=0o700)
        atomic_write(self.mud / "key", self.key.encode())

    def commit(self, ops):
        rev = self.w.revision
        self.w.commit(f"pilot.{rev}", "operator", rev, ops, role="operator")

    def tick(self):
        # Manual operator steps use the same cadence as continuous play.
        self.period_active = max(self.period_stride_at, self.period_active + PERIOD_STRIDE_SECONDS)
        self._period_pulse(self.w.revision)

    def authorize_request(self, verb, target):
        if verb == "sync" and target != "map13":
            raise Invalid("period only")
        if self.text_control and verb not in ("sync", "pulse", "look"):
            raise Invalid("observe only")

    def view(self):
        # No await between the authorized view and its revision-checked details.
        v = self.game.view(RESIDENT, context=self.context, role="adapter")
        seen = {i["id"] for i in v["visible"]}
        carried = {i["id"] for i in v["inventory"]}
        with self.w.tx():
            if self.w.revision != v["revision"]:
                raise Invalid("refresh")
            body = self.game._body(RESIDENT, self.context)
            out = dict(revision=v["revision"], room=v["frame"], minute=minute(self.w.db),
                       visible=[i["label"] for i in v["visible"]],
                       inventory=[i["label"] for i in v["inventory"]],
                       control="text" if self.text_control else "map",
                       knock=v["frame"] in ("living", "bedroom")
                       and state(self.w.db)["phase"] == "knocking")
            if JUG in carried:
                out["jug"] = JUG
                out["portions"] = self.w.db.execute(
                    "SELECT portions FROM ordinary_consumables WHERE item=?", (JUG,)
                ).fetchone()[0]
            if SOURCE in seen:
                try:
                    self.game._near(body, SOURCE)
                except Invalid:
                    pass
                else:
                    out["reserve"] = self.w.db.execute(
                        "SELECT units FROM ordinary_water_sources WHERE item=?", (SOURCE,)
                    ).fetchone()[0]
            return out

    def look_note(self, target):
        if target not in ("inventory", JUG, SOURCE):
            return ""
        v = self.view()
        if "jug" not in v:
            return ""
        note = f"\n{JUG}: {v['portions']} portions."
        if "reserve" in v:
            note += f" Reserve: {v['reserve']}."
        return note

    def handoff(self):
        v = self.view()
        if self.text_control or "jug" not in v or state(self.w.db)["phase"] != "waiting_fetch":
            raise Invalid("no borrowed jug")
        # The text pilot cannot walk. Never strand it outside refill range.
        with self.w.tx():
            body = self.game._body(RESIDENT, self.context)
            refill_check(self.game, RESIDENT, body, JUG)
        self.commit([dict(op="embodiment.claim", actor=RESIDENT,
                          controller="pilot.text", principal="pilot.account",
                          generation=self.context["generation"])])
        control = self.game.e.control(RESIDENT)
        self.context = {k: control[k] for k in self.context}
        self.text_control = True

    def dispatch(self, packet):
        if not isinstance(packet, list) or len(packet) != 3:
            raise Invalid("bad request")
        key, verb, revision = packet
        if not isinstance(key, str) or not key.isascii() or not secrets.compare_digest(key, self.key):
            raise Invalid("denied")
        if verb == "look":
            return self.view()
        if verb != "fill jug" or not self.text_control or type(revision) is not int:
            raise Invalid("denied")
        v = self.view()
        if (revision != v["revision"] or "jug" not in v or v["portions"]
                or state(self.w.db)["phase"] != "waiting_fetch"):
            raise Invalid("refresh")
        # One ledger identity for the entire loan, even across a lost reply.
        receipt = self.game.execute("pilot.fill", RESIDENT, revision,
                                    dict(action="refill", target=JUG),
                                    context=self.context, role="adapter")
        after = self.view()
        if (receipt["duplicate"] or receipt["revision"] != after["revision"]
                or receipt["outcome"]["portions"] != after["portions"]):
            raise Invalid("refresh")
        return dict(after, confirmed=True)

    def poll_text(self):
        request = self.mud / "request"
        try:
            data = bounded_read(request, 512)
        except (FileNotFoundError, Invalid):
            return
        if data == getattr(self, "last_packet", None):
            return
        self.last_packet = data
        try:
            nonce, packet = json.loads(data)
            if not isinstance(nonce, str) or not re.fullmatch("[0-9a-f]{32}", nonce):
                return
        except (TypeError, ValueError, RecursionError):
            return
        try:
            result = self.dispatch(packet)
        except Invalid:
            result = None
        atomic_write(self.mud / "response", json.dumps([nonce, result]).encode())


def run(root, manual):
    apt = Apartment(root)
    try:
        print("ready", flush=True)
        last = time.monotonic()
        while True:
            if not manual:
                now = time.monotonic()
                apt.period_active += min(now - last, PERIOD_STRIDE_SECONDS)
                last = now
                apt._period_pulse(apt.w.revision)
            apt.poll()
            apt.poll_text()
            if not select.select([sys.stdin], [], [], .01)[0]:
                continue
            command = sys.stdin.readline()
            if not command:
                break
            try:
                if command.strip() == "handoff":
                    apt.handoff()
                elif manual and command.strip() == "tick":
                    apt.tick()
                else:
                    raise Invalid("unknown")
                print("ok", flush=True)
            except Invalid:
                print("denied", flush=True)
    finally:
        apt.w.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--manual", action="store_true")
    args = parser.parse_args()
    run(args.root, args.manual)
