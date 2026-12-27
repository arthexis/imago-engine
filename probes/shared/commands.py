"""Evennia character commands. Only transient observation cursors live here."""
import json
from pathlib import Path
import time
import secrets
from imago_engine.projection import atomic_write, bounded_read

from django.conf import settings
from evennia import Command


def exchange(root, key, action, revision):
    nonce = secrets.token_hex(16)
    request = [nonce, [key, action, revision]]
    atomic_write(root / "request", json.dumps(request).encode())
    deadline = time.monotonic() + .75
    while time.monotonic() < deadline:
        try:
            tag, view = json.loads(bounded_read(root / "response", 8192))
            if tag == nonce:
                return view
        except FileNotFoundError:
            pass
        yield .02
    raise TimeoutError


def describe(v):
    hour, minute = divmod(v["minute"] % 1440, 60)
    lines = [f"{v['room']} {hour:02}:{minute:02} (r{v['revision']}, {v['control']} control)",
             "You see " + ", ".join(v["visible"]) + ".",
             "Carrying " + (", ".join(v["inventory"]) or "nothing") + "."]
    if v["knock"]:
        lines.append("Someone knocks at the entrance.")
    if "jug" in v:
        lines.append(f"{v['jug']}: {v['portions']} portions.")
    if "reserve" in v:
        lines.append(f"Reserve: {v['reserve']}.")
    return "\n".join(lines)


class CmdLook(Command):
    key = "look"
    aliases = ["l"]
    action = "look"

    def func(self):
        account = getattr(self.session, "account", None)
        if (not account or account.pk != getattr(settings, "GENESIS_ACCOUNT", None)
                or self.caller.account != account):
            self.msg("Not authorized.")
            return
        if self.args.strip():
            self.msg("Use look or fill jug.")
            return
        cursor = getattr(self.session, "genesis_cursor", None)
        self.session.genesis_cursor = None
        try:
            root = Path(settings.GENESIS_ROOT)
            key = (root / "key").read_text()
            rev = None
            if self.action != "look":
                if not cursor or cursor[:2] != (account.pk, key):
                    self.msg("Look first.")
                    return
                rev = cursor[2]
            if getattr(self.session, "genesis_pending", False):
                self.msg("Please wait.")
                return
            self.session.genesis_pending = True
            try:
                v = yield from exchange(root, key, self.action, rev)
            finally:
                self.session.genesis_pending = False
            if self.session.account != account or self.caller.account != account:
                return
            if not v or (rev is not None and not v.get("confirmed")):
                self.msg("Not confirmed. Look again.")
                return
            if rev is None:
                self.session.genesis_cursor = (account.pk, key, v["revision"])
            self.msg(("Filled. " if rev is not None else "") + describe(v))
        except (OSError, ValueError):
            self.msg("Connection uncertain. Use look to refresh.")


class CmdFill(CmdLook):
    key = "fill jug"
    aliases = []
    action = "fill jug"
