"""Continuous lab channel; one explicitly enrolled native launch, no player authority."""
import argparse
import asyncio
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import signal
import ssl
import stat
import fcntl
from dataclasses import dataclass, field

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from broker import validate_bind, local_request
from recovery import Journal, Conflict

ID = r"[0-9a-f]{32}"
REV = r"(?:0|[1-9][0-9]{0,8})"
HELLO = re.compile(rf"IMAGO3 HELLO ({ID}) ({ID}) ({REV}) ({ID}|-) (open|closed)")
ACK = re.compile(rf"IMAGO3 ACK ({ID}) ({REV}) ({ID}) ({REV}) (open|closed)")
CAST = re.compile(rf"cast ({ID}) ({REV}) (open|closed) ({ID})")
RETRY = re.compile(rf"retry ({ID}) ({ID})")
PAIR = re.compile(rf"approve ({ID})")
DROP = re.compile(rf"disconnect ({ID})")
TIMEOUT = 25


@dataclass
class Connection:
    launch: str
    ws: object
    generation: int = 0
    approval: asyncio.Event = field(default_factory=asyncio.Event)
    waiter: object = None
    waiting_request: str = ""


class Continuous:
    def __init__(self, journal, peer):
        self.j = journal
        self.peer = peer
        self.active = None
        self.pairing = None
        self.j.db.execute("CREATE TABLE IF NOT EXISTS enrollment(launch TEXT PRIMARY KEY, proof_hash TEXT NOT NULL)")

    def enrolled(self, launch, digest):
        row = self.j.db.execute("SELECT proof_hash FROM enrollment WHERE launch=?", (launch,)).fetchone()
        return bool(row and hmac.compare_digest(row[0], digest))

    def enroll(self, launch, digest):
        # One transaction covers authority and the initial projection.
        with self.j.tx():
            if self.j.current() is not None:
                raise Conflict("existing launch; explicit resync required")
            self.j.db.execute("INSERT INTO runtime(singleton,device,launch) VALUES(1,?,?)", (launch, launch))
            self.j.db.execute("INSERT INTO enrollment VALUES(?,?)", (launch, digest))

    async def handler(self, ws):
        c = None
        try:
            if ws.request.path != "/imago/continuous" or ws.remote_address[0] != self.peer:
                return
            message = await asyncio.wait_for(ws.recv(), 5)
            m = HELLO.fullmatch(message) if isinstance(message, str) else None
            if not m:
                return
            launch, proof, rev, last, door = m.groups()
            digest = hashlib.sha256(proof.encode("ascii")).hexdigest()
            del proof, message, m
            c = Connection(launch, ws)
            if self.j.current() is None:
                if self.pairing is not None or (rev, last, door) != ("0", "-", "closed"):
                    return
                self.pairing = c
                approved = asyncio.create_task(c.approval.wait())
                closed = asyncio.create_task(ws.wait_closed())
                try:
                    done, _ = await asyncio.wait((approved, closed), timeout=120,
                                                 return_when=asyncio.FIRST_COMPLETED)
                    if approved not in done or closed in done:
                        return
                finally:
                    for task in (approved, closed):
                        task.cancel()
                    await asyncio.gather(approved, closed, return_exceptions=True)
                self.enroll(launch, digest)
                self.pairing = None
            elif not self.enrolled(launch, digest):
                return
            r = self.j.reconnect(launch, launch, int(rev), None if last == "-" else last, door)
            c.generation = r["generation"]
            old = self.active
            self.active = c
            if old is not None:
                await old.ws.close()
            await ws.send(f"IMAGO3 READY {launch} {c.generation} {r['state']}")
            async for message in ws:
                if self.active is not c:
                    return
                m = ACK.fullmatch(message) if isinstance(message, str) else None
                if not m or (m[1], int(m[2])) != (launch, c.generation):
                    return
                result = self.j.acknowledge(launch, launch, c.generation, m[3], int(m[4]), m[5])
                if c.waiter is not None and not c.waiter.done() and (m[3] == c.waiting_request or result["state"] == "blocked"):
                    c.waiter.set_result({"status": "applied" if result["state"] == "ready" else "blocked",
                                         "request": m[3], "revision": result["revision"], "door": result["door"]})
                if result["state"] == "blocked":
                    return
        except (TimeoutError, OSError, ConnectionClosed, Conflict):
            pass
        finally:
            if c is not None:
                if self.pairing is c:
                    self.pairing = None
                if self.active is c:
                    self.active = None
                    self.j.disconnect(c.launch, c.launch, c.generation)
                if c.waiter is not None and not c.waiter.done():
                    c.waiter.set_result({"status": "uncertain"})
            await ws.close()

    async def command(self, cmd):
        c = self.active
        if cmd == "status":
            r = self.j.current()
            if self.pairing is not None:
                return {"status": "pending", "launch": self.pairing.launch}
            if r is None:
                return {"status": "offline"}
            return {"status": r["state"], "launch": r["launch"], "generation": r["generation"],
                    "revision": r["revision"], "door": r["door"], "connected": c is not None,
                    "pending": self.j.pending(r["launch"])}
        if m := PAIR.fullmatch(cmd):
            p = self.pairing
            if p is None or p.launch != m[1] or p.approval.is_set():
                return {"status": "rejected"}
            p.approval.set()
            return {"status": "approved"}
        if m := DROP.fullmatch(cmd):
            if c is None or c.launch != m[1]:
                return {"status": "offline"}
            await c.ws.close()
            return {"status": "disconnected"}
        m, retry = CAST.fullmatch(cmd), RETRY.fullmatch(cmd)
        if not (m or retry):
            return {"status": "invalid"}
        if c is None or c.launch != (m or retry)[1]:
            return {"status": "offline"}
        if c.waiter is not None:
            return {"status": "busy"}
        try:
            if retry:
                row = self.j.retry(c.launch, c.launch, c.generation, retry[2])
            else:
                row, send = self.j.issue(c.launch, c.launch, c.generation, m[4], int(m[2]), m[3])
                if not send:
                    return {"status": row["state"], "request": row["request"], "duplicate": True}
        except Conflict:
            return {"status": "conflict"}
        c.waiter = asyncio.get_running_loop().create_future()
        c.waiting_request = row["request"]
        try:
            await c.ws.send(f"IMAGO3 CAST {c.launch} {c.generation} {row['request']} {row['base']+1} {row['door']}")
            return await asyncio.wait_for(asyncio.shield(c.waiter), TIMEOUT)
        except (TimeoutError, OSError, ConnectionClosed):
            await c.ws.close()
            return {"status": "uncertain"}
        finally:
            c.waiter = None
            c.waiting_request = ""

    async def local(self, reader, writer):
        try:
            data = await asyncio.wait_for(reader.readline(), 2)
            if len(data) > 160 or not data.endswith(b"\n"):
                return
            result = await self.command(data[:-1].decode("ascii"))
            writer.write(json.dumps(result, separators=(",", ":")).encode() + b"\n")
            await writer.drain()
        except (ValueError, UnicodeError, TimeoutError, OSError):
            pass
        finally:
            writer.close()
            await writer.wait_closed()


async def run(a):
    validate_bind(a.bind, a.peer, a.allow_lan)
    root = a.directory.resolve(strict=True)
    st = root.stat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise ValueError("private owner-only directory required")
    with (root / "broker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = root / "operator.sock"
        # Only our prior socket, inside the locked private directory, may be removed.
        if path.exists() or path.is_symlink():
            st = path.lstat()
            if not stat.S_ISSOCK(st.st_mode) or st.st_uid != os.getuid():
                raise ValueError("unsafe operator socket")
            path.unlink()
        j = Journal(root / "journal.sqlite")
        try:
            broker = Continuous(j, a.peer)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.minimum_version = ssl.TLSVersion.TLSv1_2
            tls.load_cert_chain(a.cert, a.key)
            stopped = asyncio.Event()
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.add_signal_handler(sig, stopped.set)
            async with serve(broker.handler, a.bind, a.port, ssl=tls, max_size=256,
                             max_queue=2, open_timeout=5, close_timeout=2,
                             ping_interval=10, ping_timeout=10, compression=None):
                control = await asyncio.start_unix_server(broker.local, path=path, limit=160)
                path.chmod(0o600)
                async with control:
                    try:
                        await asyncio.wait_for(stopped.wait(), a.duration)
                    except TimeoutError:
                        pass
        finally:
            path.unlink(missing_ok=True)
            j.close()


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory", type=Path, required=True)
    sub = p.add_subparsers(dest="op", required=True)
    server = sub.add_parser("serve")
    server.add_argument("--bind", default="127.0.0.1")
    server.add_argument("--peer", default="127.0.0.1")
    server.add_argument("--allow-lan", action="store_true")
    server.add_argument("--port", type=int, default=8889)
    server.add_argument("--cert", required=True)
    server.add_argument("--key", required=True)
    server.add_argument("--duration", type=int, default=3600)
    sub.add_parser("status")
    for op in ("approve", "disconnect"):
        sub.add_parser(op).add_argument("launch")
    cast = sub.add_parser("cast")
    cast.add_argument("launch")
    cast.add_argument("revision", type=int)
    cast.add_argument("door", choices=("open", "closed"))
    cast.add_argument("request")
    retry = sub.add_parser("retry")
    retry.add_argument("launch")
    retry.add_argument("request")
    a = p.parse_args()
    if a.op == "serve":
        if not 1 <= a.duration <= 7200:
            p.error("lab duration must be 1–7200 seconds")
        asyncio.run(run(a))
        return
    cmd = a.op
    if a.op != "status":
        cmd += " " + a.launch
    if a.op == "cast":
        cmd += f" {a.revision} {a.door} {a.request}"
    if a.op == "retry":
        cmd += " " + a.request
    result = asyncio.run(local_request(a.directory / "operator.sock", cmd))
    print(json.dumps(result))
    raise SystemExit(int(result["status"] not in {"ready","pending","approved","applied","disconnected","retryable"}))


if __name__ == "__main__":
    main()
