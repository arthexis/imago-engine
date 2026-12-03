"""Host TLS end-to-end with native C launcher and the actual Ruby mailbox."""
import asyncio
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import unittest
import sys

from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from broker import Broker, validate_bind

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "relay"))
from test_relay import MOCK


class TLS(unittest.IsolatedAsyncioTestCase):
    async def test_native(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cert, key = root / "cert.pem", root / "key.pem"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "ec",
                            "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                            "-keyout", str(key), "-out", str(cert), "-days", "1",
                            "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"],
                           check=True, capture_output=True)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert, key)
            broker = Broker("127.0.0.1")
            frontend = root / "retroarch"
            frontend.write_text(MOCK)
            frontend.chmod(0o700)
            home = root / "home"
            home.mkdir()
            (root / "relay.ca.pem").write_bytes(cert.read_bytes())
            (root / "relay.name").write_text("localhost\n")
            exe = Path(os.environ["IMAGO_OUTBOUND_CLIENT"])
            (root / "launcher").write_bytes(exe.read_bytes())
            (root / "launcher").chmod(0o700)
            env = dict(os.environ, HOME=str(home), IMAGO_TEST_RUBY=str(HERE.parent / "mailbox" / "mailbox.rb"))

            async def until(pred):
                for _ in range(200):
                    if pred():
                        return
                    await asyncio.sleep(.05)
                self.fail("timed out waiting for state")

            async with serve(broker.handler, "127.0.0.1", 0, ssl=tls, max_size=128, compression=None) as server:
                port = server.sockets[0].getsockname()[1]
                (root / "relay.url").write_text(f"wss://127.0.0.1:{port}/imago/p0\n")
                # Wrong TLS name fails before any enrollment.
                (root / "relay.name").write_text("wrong.local\n")
                bad = await asyncio.create_subprocess_exec(str(root / "launcher"), env=env)
                self.assertNotEqual(await asyncio.wait_for(bad.wait(), 20), 0)
                self.assertIsNone(broker.session)
                (root / "relay.name").write_text("localhost\n")
                proc = await asyncio.create_subprocess_exec(str(root / "launcher"), env=env)
                try:
                    await until(lambda: broker.session is not None)
                    s = broker.session
                    ident = s.ident
                    self.assertEqual((await broker.command(f"cast {ident} 0 open"))["status"], "not-authorized")
                    self.assertEqual((await broker.command("approve " + "0"*32))["status"], "rejected")
                    self.assertEqual((await broker.command("approve " + ident))["status"], "approved")
                    await until(lambda: s.ready)
                    self.assertEqual((await broker.command(f"cast {ident} 0 open"))["status"], "applied")
                    self.assertEqual((await broker.command(f"cast {ident} 0 closed"))["status"], "stale")
                    self.assertEqual((await broker.command(f"cast {ident} 1 closed"))["status"], "applied")
                    self.assertEqual((await broker.command("status"))["revision"], 2)
                    self.assertIsNone(proc.returncode)
                    # Actual private Unix operator socket; no TCP operator listener.
                    path = root / "operator.sock"
                    control = await asyncio.start_unix_server(broker.local, path=path)
                    async with control:
                        from broker import local_request
                        self.assertEqual((await local_request(path, "status"))["revision"], 2)
                    await s.ws.close()
                    await until(lambda: broker.session is None)
                    self.assertEqual((await broker.command(f"cast {ident} 2 open"))["status"], "not-authorized")
                    # Old identifiers may not enroll again on this broker.
                    client_tls = ssl.create_default_context(cafile=str(cert))
                    async with connect(f"wss://127.0.0.1:{port}/imago/p0", ssl=client_tls,
                                       server_hostname="localhost") as replay:
                        await replay.send(f"IMAGO2 HELLO {ident}")
                        await asyncio.wait_for(replay.wait_closed(), 5)
                    self.assertIsNone(broker.session)
                finally:
                    if proc.returncode is None:
                        proc.terminate()
                    await asyncio.wait_for(proc.wait(), 5)

    def test_binding(self):
        validate_bind("127.0.0.1", "127.0.0.1", False)
        for bind, peer, allow in [("0.0.0.0", "192.168.1.7", True),
                                  ("192.168.1.100", "192.168.1.7", False),
                                  ("8.8.8.8", "192.168.1.7", True)]:
            with self.assertRaises(ValueError):
                validate_bind(bind, peer, allow)


if __name__ == "__main__":
    unittest.main()
