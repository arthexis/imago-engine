"""Local disposable authoring workspace, never an editor of an existing world.

No browser/MCP write route. A trusted operator explicitly creates the workspace.
Preview uses the real canonical transaction on a throwaway copy. Apply only
accepts an opaque durable preview identity, once, at its exact revision.
"""
import hashlib
import json
import os
import stat
import secrets
from pathlib import Path
from .ontology import Invalid, identifier, property_value
from .world import World, Conflict, encode

MAX_PREVIEWS = 32
EDIT_KINDS = frozenset(("object", "furniture", "book"))
PROPERTIES = frozenset(("condition", "integrity", "mass"))


class EditWorkspace:
    def __init__(self, root, seed_operations):
        self.root = Path(root).absolute()
        self.root.mkdir(mode=0o700)  # must not exist; never open a caller's world
        self.world = World(self.root / "world.db")
        try:
            os.chmod(self.root / "world.db", 0o600)
            self.world.commit("fixture.seed", "operator", 0, seed_operations, role="operator")
            with self.world.tx():
                self.world.db.execute("CREATE TABLE workbench_workspace(singleton INTEGER PRIMARY KEY CHECK(singleton=1), version INTEGER NOT NULL)")
                self.world.db.execute("INSERT INTO workbench_workspace VALUES(1,1)")
                self.world.db.execute("""CREATE TABLE workbench_previews(
                    token TEXT PRIMARY KEY, body TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('previewed','unknown','stale','rejected','committed')))""")
        except BaseException:
            self.world.close()
            raise

    @classmethod
    def reopen(cls, root):
        # Explicit local operator action, restricted to previously created
        # private workspaces. Never create or migrate an existing world.
        from .workbench_inspect import open_readonly
        from .migrations import CURRENT
        root = Path(root).absolute()
        path = root / "world.db"
        for item, kind in ((root, stat.S_ISDIR), (path, stat.S_ISREG)):
            st = item.lstat()
            if not kind(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise Invalid("private workspace required")
        db = open_readonly(path)
        try:
            if db.execute("SELECT schema_version FROM world_meta WHERE singleton=1").fetchone()[0] != CURRENT:
                raise Invalid("workspace schema mismatch")
            if db.execute("SELECT version FROM workbench_workspace WHERE singleton=1").fetchone()[0] != 1:
                raise Invalid("not a disposable edit workspace")
            db.execute("SELECT token,body,state FROM workbench_previews LIMIT 0")
            if not db.execute("SELECT 1 FROM events WHERE request_id='fixture.seed' AND revision=1").fetchone():
                raise Invalid("missing workspace seed receipt")
        finally:
            db.close()
        instance = cls.__new__(cls)
        instance.root = root
        instance.world = World(path)
        return instance

    def _record(self, token):
        row = self.world.db.execute("SELECT body,state FROM workbench_previews WHERE token=?",
                                    (identifier(token),)).fetchone()
        if row is None:
            raise Conflict("unknown preview")
        record = json.loads(row["body"])
        record["state"] = row["state"]
        return record

    def close(self):
        self.world.close()

    @staticmethod
    def _operation(world, edit):
        if not isinstance(edit, dict) or set(edit) != {"entity", "property", "value"}:
            raise Invalid("invalid edit")
        entity = identifier(edit["entity"])
        prop = edit["property"]
        if not isinstance(prop, str) or prop not in PROPERTIES:
            raise Invalid("unreviewed edit property")
        if world.entity(entity)["kind"] not in EDIT_KINDS:
            raise Invalid("unreviewed edit target kind")
        if prop == "integrity" and (type(edit["value"]) not in (int, float) or not 0 <= edit["value"] <= 1):
            raise Invalid("integrity outside normalized range")
        return {"op":"set", "id":entity, "arcanum":"matter", "property":prop,
                "value":property_value("known", edit["value"], "workbench.authoring.v1")}

    def preview(self, edit, *, revision):
        if type(revision) is not int or revision != self.world.revision:
            raise Conflict("stale preview revision")
        if self.world.db.execute("SELECT count(*) FROM workbench_previews").fetchone()[0] >= MAX_PREVIEWS:
            raise Invalid("preview budget exhausted; open new workspace")
        scratch = World(":memory:")
        try:
            self.world.db.backup(scratch.db)
            if scratch.revision != revision:
                raise Conflict("world changed during preview")
            op = self._operation(scratch, edit)
            token = secrets.token_hex(16)
            request = "workbench." + token
            fingerprint = hashlib.sha256(encode({"actor":"operator","base":revision,"ops":[op]}).encode()).hexdigest()
            result = scratch.commit(request, "operator", revision, [op], role="operator")
            # Canonical changes, not a speculative handwritten simulation.
            record = {"preview":token, "base_revision":revision, "result_revision":result["revision"],
                      "operations":[op], "changes":result["changes"], "request_id":request,
                      "fingerprint":fingerprint, "state":"previewed"}
            with self.world.tx():
                if self.world.revision != revision:
                    raise Conflict("world changed during preview")
                if self.world.db.execute("SELECT count(*) FROM workbench_previews").fetchone()[0] >= MAX_PREVIEWS:
                    raise Invalid("preview budget exhausted")
                self.world.db.execute("INSERT INTO workbench_previews VALUES(?,?,?)",
                                      (token, encode(record), "previewed"))
            return json.loads(encode({k:v for k,v in record.items() if k not in ("request_id","fingerprint")}))
        finally:
            scratch.close()

    def apply(self, token):
        # Persist the dispatch fence before canonical commit. A crash in the
        # intervening gap remains unknown, even if no event is found.
        stale = False
        with self.world.tx():
            record = self._record(token)
            if record["state"] != "previewed":
                raise Conflict("consumed preview; reconcile, do not replay")
            stale = self.world.revision != record["base_revision"]
            self.world.db.execute("UPDATE workbench_previews SET state=? WHERE token=?",
                                  ("stale" if stale else "unknown",token))
        if stale:
            raise Conflict("stale preview")
        # Any exception after dispatch leaves an unknown durable receipt.
        result = self.world.commit(record["request_id"], "operator", record["base_revision"],
                                   record["operations"], role="operator")
        if result.get("duplicate") or result.get("changes") != record["changes"]:
            raise Conflict("unexpected canonical receipt; reconcile")
        return self.reconcile(token)

    def reconcile(self, token):
        with self.world.tx():
            record = self._record(token)
            row = self.world.db.execute("SELECT revision,fingerprint,changes FROM events WHERE request_id=?",
                                        (record["request_id"],)).fetchone()
            if row is not None:
                if (record["state"] not in ("unknown","committed") or
                        row["fingerprint"] != record["fingerprint"] or row["revision"] != record["result_revision"]
                        or json.loads(row["changes"]) != record["changes"]):
                    raise Conflict("receipt mismatch")
                self.world.db.execute("UPDATE workbench_previews SET state='committed' WHERE token=?", (token,))
                record["state"] = "committed"
            elif record["state"] == "committed":
                raise Conflict("committed receipt missing")
            return {"preview":token, "state":record["state"], "revision":row["revision"] if row else None}
