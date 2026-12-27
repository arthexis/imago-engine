import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from imago_engine import fraying
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.ontology import Invalid, property_value
from imago_engine.player_magic import execute
from imago_engine.world import World

ACTOR = "demo.actor"
CTX = dict(controller="demo.player", principal="demo.user", generation=2)
DENIED = {"status":"unavailable"}
ACCOUNT = dict(op="magic.fixture_account", actor=ACTOR, opening=5, policy="test.tokens.v1")
GRANT = dict(op="magic.grant_fraying", actor=ACTOR, target="door.bedroom", id="permit",
             generation=2, price=3, reduction=100000)


def seed(w):
    # Construct a separate synthetic observer with no Genesis character sheet.
    ops = [op for op in playable_apartment_operations()
           if not (op["op"] == "genesis.sheet" and op["actor"] == "sleeper.actor")]
    for part in ("actor", "body", "npc", "mind", "soul"):
        ops = json.loads(json.dumps(ops).replace("sleeper." + part, "demo." + part))
    w.commit("seed", "operator", 0, ops, role="operator")
    w.commit("setup", "operator", 1, [
        dict(op="embodiment.claim", actor=ACTOR, controller=CTX["controller"],
             principal=CTX["principal"], generation=1),
        *[dict(op="set", id=door, arcanum="matter", property="integrity",
               value=property_value("known", 1, "test")) for door in ("door.bedroom","door.entrance")],
        ACCOUNT, GRANT, dict(GRANT, target="door.entrance", id="far")], role="operator")


class PlayerMagic(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "db"
        self.w = World(self.path)
        self.addCleanup(self.w.close)
        seed(self.w)

    def call(self, action="reserve", *, world=None, ctx=CTX, actor=ACTOR, **kwargs):
        options = dict(role="adapter", target="door.bedroom", grant="permit", request="one", revision=2)
        options.update(kwargs)
        return execute(world or self.w, actor, ctx, action=action, **options)

    def available(self):
        return self.w.db.execute("SELECT available FROM magic_available").fetchone()[0]

    def test_uniform_denial(self):
        for options in (dict(actor="neighbor.actor"), dict(ctx=dict(CTX, principal="observer")),
                        dict(ctx=dict(CTX, generation=1)), dict(target="door.entrance", grant="far"),
                        dict(target="missing"), dict(grant="missing"), dict(role="player"),
                        dict(request="x' OR 1=1"), dict(revision=True)):
            self.assertEqual(self.call(**options), DENIED)
        self.assertEqual(self.call("confirm"), DENIED)
        with self.assertRaises(Invalid):
            self.w.commit("deny", "operator", 2, [dict(ACCOUNT,actor="neighbor.actor")], role="operator")
        with self.assertRaises(Invalid):
            self.w.commit("self", ACTOR, 2, [GRANT], role="player")
        self.assertEqual(self.available(), 5)
        self.assertEqual(self.w.revision, 2)

    def test_revoke_and_reissue(self):
        self.assertEqual(self.call(), dict(status="reserved", price=3, reduction=100000))
        self.assertEqual(self.available(), 2)
        self.w.commit("revoke", "operator", 2, [
            dict(op="magic.revoke_fraying", actor=ACTOR, id="permit")], role="operator")
        self.assertEqual(self.call("confirm"), DENIED)
        self.assertEqual(self.call(revision=3), DENIED)
        self.assertEqual(self.available(), 5)
        self.w.commit("again", "operator", 3, [dict(GRANT, id="new")], role="operator")
        self.assertEqual(self.call(revision=4, grant="new")["status"], "reserved")

    def test_cancel_and_stale(self):
        self.assertEqual(self.call(), self.call())
        self.assertEqual(self.available(), 2)
        self.assertEqual(self.call("cancel"), {"status":"cancelled"})
        self.assertEqual(self.call("confirm"), DENIED)
        self.assertEqual(self.available(), 5)
        self.assertEqual(self.call(request="two")["status"], "reserved")
        self.w.commit("tick", "operator", 2, [dict(op="create", id="other", kind="book")], role="operator")
        self.assertEqual(self.call("confirm", request="two"), DENIED)
        self.assertEqual(self.available(), 5)

    def test_atomic_rollback(self):
        self.call()
        before = self.w.entity("door.bedroom")
        with patch.object(fraying, "receipt", side_effect=Invalid("late failure")):
            self.assertEqual(self.call("confirm"), DENIED)
        self.assertEqual(self.w.revision, 2)
        self.assertEqual(self.w.entity("door.bedroom"), before)
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM matter_fraying").fetchone()[0], 0)
        self.assertEqual(self.available(), 2)
        self.assertEqual(self.call("confirm")["status"], "committed")
        self.assertEqual(self.call("confirm", ctx=dict(CTX, generation=3)), DENIED)
        self.assertEqual(self.available(), 2)
        self.assertEqual(self.call(revision=3, request="next"), DENIED)

    def test_lost_control_releases_hold(self):
        self.call()
        self.w.commit("detach", "operator", 2, [
            dict(op="embodiment.detach", actor=ACTOR, aspect="mind")], role="operator")
        self.assertEqual(self.call("confirm"), DENIED)
        self.assertEqual(self.call("confirm", ctx=dict(CTX, generation=3)), DENIED)
        self.assertEqual(self.available(), 5)

    def test_revocation_keeps_debit_and_denies_receipt(self):
        self.call()
        self.assertEqual(self.call("confirm")["charged"], 3)
        self.w.commit("revoke", "operator", 3, [
            dict(op="magic.revoke_fraying", actor=ACTOR, id="permit")], role="operator")
        self.assertEqual(self.call("confirm"), DENIED)
        self.assertEqual(self.available(), 2)

    def test_operator_permission_does_not_substitute(self):
        self.call()
        self.w.db.execute("DELETE FROM property_capability WHERE capability='player_fraying'")
        self.assertEqual(self.call("confirm"), DENIED)
        self.assertEqual(self.call("cancel"), {"status":"cancelled"})
        self.assertEqual(self.available(), 5)

    def test_race(self):
        gate = Barrier(2, timeout=10)
        def attempt(key):
            w = World(self.path)
            try:
                gate.wait()
                return self.call(world=w, request=key)["status"]
            finally:
                w.close()
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(attempt, ["a", "b"]), ["reserved", "unavailable"])
        self.assertEqual(self.available(), 2)

    def test_cli_restart_and_retry(self):
        def cli(action):
            return json.loads(subprocess.check_output([sys.executable, "-m", "imago_engine",
                "--world", str(self.path), "game-fraying", ACTOR, action, "door.bedroom",
                "--grant", "permit", "--request", "one", "--revision", "2",
                "--controller", CTX["controller"], "--principal", CTX["principal"], "--generation", "2"]))
        self.assertEqual(cli("reserve"), {"status":"reserved","price":3,"reduction":100000})
        receipt = cli("confirm")
        self.assertEqual(receipt, {"status":"committed","revision":3,"charged":3})
        self.assertEqual(cli("confirm"), receipt)
        self.assertEqual(self.w.revision, 3)
        self.assertEqual(self.available(), 2)
        self.assertEqual(self.w.db.execute("SELECT integrity FROM matter_property m JOIN subjects u "
            "ON u.matter=m.pattern_id WHERE u.subject_id='door.bedroom'").fetchone()[0], .9)
        self.assertEqual(self.w.db.execute("PRAGMA foreign_key_check").fetchall(), [])
