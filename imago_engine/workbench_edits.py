"""Local disposable authoring workspace, never an editor of an existing world.

No browser/MCP write route. A trusted operator explicitly creates the workspace.
Preview uses the real canonical transaction on a throwaway copy. Apply only
accepts an opaque in-process preview identity, once, at its exact revision.
"""
import hashlib
import json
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
        self.previews = {}
        try:
            self.world.commit("fixture.seed", "operator", 0, seed_operations, role="operator")
        except BaseException:
            self.world.close()
            raise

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
        if len(self.previews) >= MAX_PREVIEWS:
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
            self.previews[token] = record
            return json.loads(encode({k:v for k,v in record.items() if k not in ("request_id","fingerprint")}))
        finally:
            scratch.close()

    def apply(self, token):
        record = self.previews.get(identifier(token))
        if record is None or record["state"] != "previewed":
            raise Conflict("unknown or consumed preview; reconcile, do not replay")
        if self.world.revision != record["base_revision"]:
            record["state"] = "stale"
            raise Conflict("stale preview")
        # Consume before dispatch. An interrupted commit is reconciled by the
        # exact canonical receipt, never blindly retried.
        record["state"] = "unknown"
        try:
            result = self.world.commit(record["request_id"], "operator", record["base_revision"],
                                       record["operations"], role="operator")
        except Conflict:
            record["state"] = "rejected"
            raise
        if result.get("duplicate") or result.get("changes") != record["changes"]:
            raise Conflict("unexpected canonical receipt; reconcile")
        record["state"] = "committed"
        return self.reconcile(token)

    def reconcile(self, token):
        record = self.previews.get(identifier(token))
        if record is None:
            raise Conflict("unknown preview")
        row = self.world.db.execute("SELECT revision,fingerprint,changes FROM events WHERE request_id=?",
                                    (record["request_id"],)).fetchone()
        if row is not None:
            if (row["fingerprint"] != record["fingerprint"] or row["revision"] != record["result_revision"]
                    or json.loads(row["changes"]) != record["changes"]):
                raise Conflict("receipt mismatch")
            record["state"] = "committed"
        return {"preview":token, "state":record["state"], "revision":row["revision"] if row else None}
