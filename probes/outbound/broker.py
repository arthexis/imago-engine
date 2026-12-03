"""Private P0 broker: one TLS session, explicit local operator approval, typed casts."""
import argparse
import asyncio
import ipaddress
import json
import os
from pathlib import Path
import re
import ssl
import stat
from dataclasses import dataclass, field

from websockets.asyncio.server import serve

IDENTITY = re.compile(r"[0-9a-f]{32}")
HELLO = re.compile(r"IMAGO2 HELLO ([0-9a-f]{32})")
CAST = re.compile(r"cast ([0-9a-f]{32}) (0|[1-9][0-9]{0,8}) (open|closed)")
APPROVE = re.compile(r"approve ([0-9a-f]{32})")
LEASE = 300
PAIR_TIMEOUT = 120
ACK_TIMEOUT = 25


@dataclass
class Session:
    ident: str
    ws: object
    approved: asyncio.Event = field(default_factory=asyncio.Event)
    ready: bool = False
    revision: int = 0
    door: str = "closed"
    pending: object = None
    expected: str = ""
    requested_door: str = ""


class Broker:
    def __init__(self, peer):
        self.peer = peer
        self.session = None
        self.used = set()
        self.last = "idle"

    async def handler(self, ws):
        s = None
        try:
            if ws.request.path != "/imago/p0" or ws.remote_address[0] != self.peer:
                return
            message = await asyncio.wait_for(ws.recv(), 5)
            m = HELLO.fullmatch(message) if isinstance(message, str) else None
            if not m or self.session is not None or m[1] in self.used or len(self.used) >= 32:
                return
            s = Session(m[1], ws)
            self.used.add(s.ident)
            self.session = s
            self.last = "awaiting operator approval"
            await asyncio.wait_for(s.approved.wait(), PAIR_TIMEOUT)
            await ws.send(f"IMAGO2 APPROVED {s.ident}")
            first = await asyncio.wait_for(ws.recv(), 5)
            if first != f"IMAGO2 READY {s.ident} 0 closed":
                return
            s.ready = True
            self.last = "ready"
            async with asyncio.timeout(LEASE):
                async for message in ws:
                    if s.pending is None or s.pending.done() or message != s.expected:
                        return
                    s.revision += 1
                    s.door = s.requested_door
                    s.pending.set_result({"status": "applied", "session": s.ident,
                                          "revision": s.revision, "door": s.door})
        except (TimeoutError, OSError):
            pass
        finally:
            if s is not None:
                if s.pending is not None and not s.pending.done():
                    s.pending.set_result({"status": "uncertain"})
                if self.session is s:
                    self.session = None
                    self.last = "disconnected; new approval required"
            await ws.close()

    async def command(self, command):
        s = self.session
        if command == "status":
            if s is None:
                return {"status": "offline", "detail": self.last}
            return {"status": "ready" if s.ready else "pending",
                    "session": s.ident, "revision": s.revision, "door": s.door,
                    "cast_pending": s.pending is not None}
        if m := APPROVE.fullmatch(command):
            if s is None or m[1] != s.ident or s.approved.is_set():
                return {"status": "rejected"}
            s.approved.set()
            return {"status": "approved", "session": s.ident}
        m = CAST.fullmatch(command)
        if not m:
            return {"status": "invalid"}
        if s is None or not s.ready or m[1] != s.ident:
            return {"status": "not-authorized"}
        if s.pending is not None:
            return {"status": "busy"}
        if int(m[2]) != s.revision or s.revision >= 999999999:
            return {"status": "stale", "revision": s.revision, "door": s.door}
        s.pending = asyncio.get_running_loop().create_future()
        s.requested_door = m[3]
        s.expected = f"IMAGO2 ACK {s.ident} {s.revision + 1} {m[3]}"
        try:
            await s.ws.send(f"IMAGO2 CAST {s.ident} {s.revision + 1} {m[3]}")
            return await asyncio.wait_for(asyncio.shield(s.pending), ACK_TIMEOUT)
        except Exception as exc:
            # Any failure after send is uncertain. Never replay a cast.
            await s.ws.close()
            return {"status": "uncertain", "detail": type(exc).__name__}
        finally:
            s.pending = None

    async def local(self, reader, writer):
        try:
            data = await asyncio.wait_for(reader.readline(), 2)
            if not data.endswith(b"\n") or len(data) > 128:
                result = {"status": "invalid"}
            else:
                result = await self.command(data[:-1].decode("ascii"))
            writer.write(json.dumps(result, separators=(",", ":")).encode() + b"\n")
            await writer.drain()
        except (ValueError, UnicodeError, TimeoutError, OSError):
            pass
        finally:
            writer.close()
            await writer.wait_closed()


def validate_bind(bind, peer, allow_lan):
    host, target = ipaddress.IPv4Address(bind), ipaddress.IPv4Address(peer)
    if host.is_loopback and target.is_loopback:
        return
    if not allow_lan or not host.is_private or not target.is_private or host.is_unspecified:
        raise ValueError("explicit private IPv4 LAN bind and peer required")
    if host.is_loopback or target.is_loopback:
        raise ValueError("inconsistent addresses")


async def run(args):
    validate_bind(args.bind, args.peer, args.allow_lan)
    root = args.directory.resolve(strict=True)
    st = root.stat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise ValueError("broker directory must be private and owned by operator")
    local = root / "operator.sock"
    if local.exists() or local.is_symlink():
        raise FileExistsError(local)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(args.cert, args.key)
    broker = Broker(args.peer)
    try:
        async with serve(broker.handler, args.bind, args.port, ssl=tls,
                         max_size=128, max_queue=2, open_timeout=5, close_timeout=2,
                         ping_interval=10, ping_timeout=10, compression=None):
            control = await asyncio.start_unix_server(broker.local, path=local, limit=128)
            local.chmod(0o600)
            async with control:
                await asyncio.sleep(args.duration)
    finally:
        local.unlink(missing_ok=True)


async def local_request(path, command):
    reader, writer = await asyncio.open_unix_connection(path, limit=1024)
    try:
        writer.write(command.encode("ascii") + b"\n")
        await writer.drain()
        result = await asyncio.wait_for(reader.readline(), ACK_TIMEOUT + 5)
        return json.loads(result)
    finally:
        writer.close()
        await writer.wait_closed()


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    sub = parser.add_subparsers(dest="op", required=True)
    server = sub.add_parser("serve")
    server.add_argument("--bind", default="127.0.0.1")
    server.add_argument("--peer", default="127.0.0.1")
    server.add_argument("--allow-lan", action="store_true")
    server.add_argument("--port", type=int, default=37844)
    server.add_argument("--cert", required=True)
    server.add_argument("--key", required=True)
    server.add_argument("--duration", type=int, default=420)
    sub.add_parser("status")
    approve = sub.add_parser("approve")
    approve.add_argument("session")
    cast = sub.add_parser("cast")
    cast.add_argument("session")
    cast.add_argument("revision", type=int)
    cast.add_argument("door", choices=("open", "closed"))
    a = parser.parse_args()
    if a.op == "serve":
        if not 1 <= a.duration <= 600:
            parser.error("duration must be 1–600 seconds")
        asyncio.run(run(a))
        return
    if a.op != "status" and not IDENTITY.fullmatch(a.session):
        parser.error("invalid public session identifier")
    command = "status" if a.op == "status" else f"approve {a.session}" if a.op == "approve" else f"cast {a.session} {a.revision} {a.door}"
    result = asyncio.run(local_request(a.directory / "operator.sock", command))
    print(json.dumps(result))
    raise SystemExit(int(result["status"] not in {"ready", "pending", "approved", "applied"}))


if __name__ == "__main__":
    main()
