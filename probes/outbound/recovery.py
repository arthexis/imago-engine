"""Durable P0 transport recovery model, not the canonical world ledger.

Caller MUST authenticate the device and authorize operator operations separately.
Only a single runtime and an allowlisted door projection are supported.
"""
import contextlib
import re
import sqlite3

IDENT = re.compile(r"[0-9a-f]{32}")


class Conflict(ValueError):
    pass


def ident(value):
    if not isinstance(value, str) or not IDENT.fullmatch(value):
        raise Conflict("invalid identifier")
    return value


class Journal:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS runtime(
              singleton INTEGER PRIMARY KEY CHECK(singleton=1),
              device TEXT NOT NULL, launch TEXT NOT NULL,
              generation INTEGER NOT NULL DEFAULT 0,
              revision INTEGER NOT NULL DEFAULT 0,
              last_request TEXT, door TEXT NOT NULL DEFAULT 'closed',
              state TEXT NOT NULL DEFAULT 'offline'
            );
            CREATE TABLE IF NOT EXISTS commands(
              request TEXT PRIMARY KEY, launch TEXT NOT NULL,
              base INTEGER NOT NULL, door TEXT NOT NULL,
              state TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS one_pending
              ON commands(launch) WHERE state IN ('pending','retryable');
        """)
        # On broker restart, no previously connected socket retains authority.
        with self.tx():
            self.db.execute("UPDATE runtime SET state='offline' WHERE state!='blocked'")

    @contextlib.contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def close(self):
        self.db.close()

    def current(self):
        row = self.db.execute("SELECT * FROM runtime WHERE singleton=1").fetchone()
        return dict(row) if row else None

    def pending(self, launch):
        row = self.db.execute(
            "SELECT * FROM commands WHERE launch=? AND state IN ('pending','retryable')",
            (launch,)).fetchone()
        return dict(row) if row else None

    def initialize(self, device, launch):
        """Explicit new-world fixture authorization; never called by reconnect."""
        with self.tx():
            if self.current() is not None:
                raise Conflict("existing runtime; explicit resync required")
            self.db.execute("INSERT INTO runtime(singleton,device,launch) VALUES(1,?,?)",
                            (ident(device), ident(launch)))

    def _runtime(self, device, launch):
        r = self.current()
        if not r or (r["device"], r["launch"]) != (ident(device), ident(launch)):
            raise Conflict("different runtime; explicit resync required")
        return r

    def _active(self, device, launch, generation):
        r = self._runtime(device, launch)
        if r["generation"] != generation or r["state"] != "ready":
            raise Conflict("stale or inactive connection")
        return r

    def _block(self):
        self.db.execute("UPDATE runtime SET state='blocked' WHERE singleton=1")

    def _applied(self, request, revision, door):
        self.db.execute("UPDATE commands SET state='applied' WHERE request=?", (request,))
        self.db.execute("UPDATE runtime SET revision=?,last_request=?,door=?,state='ready' WHERE singleton=1",
                        (revision, request, door))

    def reconnect(self, device, launch, revision, last_request, door):
        """Reconcile an authenticated guest receipt, replacing the old generation."""
        if type(revision) is not int or revision < 0 or door not in ("open", "closed"):
            raise Conflict("invalid guest receipt")
        if last_request is not None:
            ident(last_request)
        with self.tx():
            r = self._runtime(device, launch)
            self.db.execute("UPDATE runtime SET generation=generation+1 WHERE singleton=1")
            if r["state"] == "blocked":
                return self.current()
            p = self.pending(launch)
            if p and (revision, last_request, door) == (p["base"]+1, p["request"], p["door"]):
                self._applied(p["request"], revision, door)
            elif (revision, last_request, door) == (r["revision"], r["last_request"], r["door"]):
                if p:
                    self.db.execute("UPDATE commands SET state='retryable' WHERE request=?", (p["request"],))
                    self.db.execute("UPDATE runtime SET state='retryable' WHERE singleton=1")
                else:
                    self.db.execute("UPDATE runtime SET state='ready' WHERE singleton=1")
            else:
                self._block()
            return self.current()

    def disconnect(self, device, launch, generation):
        with self.tx():
            r = self._runtime(device, launch)
            if r["generation"] != generation:
                return False
            if r["state"] != "blocked":
                self.db.execute("UPDATE runtime SET state='offline' WHERE singleton=1")
            return True

    def issue(self, device, launch, generation, request, expected, door):
        request = ident(request)
        if type(expected) is not int or door not in ("open", "closed"):
            raise Conflict("invalid cast")
        with self.tx():
            r = self._active(device, launch, generation)
            prior = self.db.execute("SELECT * FROM commands WHERE request=?", (request,)).fetchone()
            if prior:
                if (prior["launch"], prior["base"], prior["door"]) != (launch, expected, door):
                    raise Conflict("request ID conflict")
                return dict(prior), False
            if expected != r["revision"] or expected >= 999999999 or self.pending(launch):
                raise Conflict("stale or pending")
            self.db.execute("INSERT INTO commands VALUES(?,?,?,?,?)",
                            (request, launch, expected, door, "pending"))
            return self.pending(launch), True

    def retry(self, device, launch, generation, request):
        """Explicit resend of identical projection only after base receipt verified."""
        request = ident(request)
        with self.tx():
            r = self._runtime(device, launch)
            p = self.pending(launch)
            if (r["generation"] != generation or r["state"] != "retryable" or
                not p or p["request"] != request or p["state"] != "retryable"):
                raise Conflict("retry not authorized by reconciliation")
            self.db.execute("UPDATE commands SET state='pending' WHERE request=?", (request,))
            self.db.execute("UPDATE runtime SET state='ready' WHERE singleton=1")
            return self.pending(launch)

    def acknowledge(self, device, launch, generation, request, revision, door):
        request = ident(request)
        if type(revision) is not int or door not in ("open", "closed"):
            raise Conflict("invalid acknowledgement")
        with self.tx():
            r = self._active(device, launch, generation)
            if (request, revision, door) == (r["last_request"], r["revision"], r["door"]):
                return self.current()
            p = self.pending(launch)
            if not p or p["state"] != "pending" or (request, revision, door) != (
                    p["request"], p["base"]+1, p["door"]):
                self._block()
            else:
                self._applied(request, revision, door)
            return self.current()
