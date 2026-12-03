"""Native launcher survives loss of an in-flight cast and a broker restart."""
import asyncio
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import unittest

from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from continuous_broker import Continuous
from recovery import Journal

HERE = Path(__file__).resolve().parent
FRONTEND = r'''#!/usr/bin/env python3
import os, pathlib, sys
cfg=pathlib.Path(sys.argv[sys.argv.index("--config")+1]).read_text()
root=pathlib.Path(next(l.split('"')[1] for l in cfg.splitlines() if l.startswith("savefile_directory")))
mailbox=root/"mkxp-z/Saves/Imago Mailbox Probe-/ImagoMailbox"
(mailbox/"child.pid").write_text(str(os.getpid()))
os.execvp("ruby", ["ruby", "-e", "require ARGV[0]; m=ImagoMailbox.new(ARGV[1]); loop { m.poll unless File.exist?(File.join(ARGV[1], 'pause')); sleep 0.025 }", os.environ["IMAGO_TEST_RUBY"], str(mailbox)])
'''
FIRST = "a"*32
SECOND = "b"*32
THIRD = "c"*32


class ContinuousTest(unittest.IsolatedAsyncioTestCase):
    async def test_native_reconnect_and_restart(self):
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
            journal = Journal(root / "journal.sqlite")
            broker = Continuous(journal, "127.0.0.1")
            frontend = root / "retroarch"
            frontend.write_text(FRONTEND)
            frontend.chmod(0o700)
            home = root / "home"
            home.mkdir()
            (root / "relay.ca.pem").write_bytes(cert.read_bytes())
            (root / "relay.name").write_text("localhost\n")
            exe = Path(os.environ["IMAGO_CONTINUOUS_CLIENT"])
            (root / "launcher").write_bytes(exe.read_bytes())
            (root / "launcher").chmod(0o700)
            env = dict(os.environ, HOME=str(home), IMAGO_TEST_RUBY=str(HERE.parent / "mailbox" / "mailbox.rb"))

            async def until(pred, seconds=20):
                for _ in range(seconds*20):
                    if pred():
                        return
                    await asyncio.sleep(.05)
                self.fail("timed out waiting for state")

            def listener(b, port=0):
                return serve(b.handler, "127.0.0.1", port, ssl=tls, max_size=256,
                             ping_interval=1, ping_timeout=2, close_timeout=1, compression=None)

            server = await listener(broker)
            port = server.sockets[0].getsockname()[1]
            (root / "relay.url").write_text(f"wss://127.0.0.1:{port}/imago/continuous\n")
            proc = await asyncio.create_subprocess_exec(str(root / "launcher"), env=env)
            try:
                await until(lambda: broker.pairing is not None)
                launch = broker.pairing.launch
                mailbox = next(home.glob(".imago-p0-continuous/run-*/saves/mkxp-z/Saves/Imago Mailbox Probe-/ImagoMailbox"))
                child = int((mailbox/"child.pid").read_text())
                self.assertEqual((await broker.command(f"cast {launch} 0 open {FIRST}"))["status"], "offline")
                self.assertEqual((await broker.command(f"approve {launch}"))["status"], "approved")
                await until(lambda: broker.active is not None)
                generation = broker.active.generation
                self.assertEqual((await broker.command(f"cast {launch} 0 open {FIRST}"))["status"], "applied")
                # Hold the actual Ruby guest before publishing the second command.
                (mailbox/"pause").touch()
                await asyncio.sleep(.1)
                task = asyncio.create_task(broker.command(f"cast {launch} 1 closed {SECOND}"))
                await until(lambda: (mailbox/"command").read_text() == "IMAGO1 2 closed\n")
                await broker.active.ws.close()
                self.assertEqual((await task)["status"], "uncertain")
                await until(lambda: broker.active is None)
                self.assertEqual(journal.current()["revision"], 1)
                self.assertIsNone(proc.returncode)
                os.kill(child, 0)
                # The guest completes while disconnected; reconnect must reconcile,
                # not replay the command or launch another guest.
                (mailbox/"pause").unlink()
                await until(lambda: journal.current()["revision"] == 2 and broker.active is not None)
                self.assertGreater(broker.active.generation, generation)
                self.assertEqual(journal.current()["last_request"], SECOND)
                self.assertIsNone(journal.pending(launch))
                self.assertEqual((await broker.command(f"cast {launch} 1 closed {SECOND}"))["duplicate"], True)
                # An impersonator knowing only the displayed identifier cannot resume.
                client_tls = ssl.create_default_context(cafile=str(cert))
                async with connect(f"wss://127.0.0.1:{port}/imago/continuous", ssl=client_tls,
                                   server_hostname="localhost") as bad:
                    await bad.send(f"IMAGO3 HELLO {launch} {'0'*32} 2 {SECOND} closed")
                    await asyncio.wait_for(bad.wait_closed(), 5)
                old = broker.active.generation
                # Real broker shutdown/reopen, same DB and certificate, same game.
                server.close()
                await server.wait_closed()
                journal.close()
                journal = Journal(root / "journal.sqlite")
                broker = Continuous(journal, "127.0.0.1")
                server = await listener(broker, port)
                await until(lambda: broker.active is not None)
                self.assertGreater(broker.active.generation, old)
                self.assertEqual(journal.current()["revision"], 2)
                self.assertEqual((await broker.command(f"cast {launch} 2 open {THIRD}"))["status"], "applied")
                self.assertEqual(journal.current()["revision"], 3)
                self.assertEqual(int((mailbox/"child.pid").read_text()), child)
                self.assertEqual(len(list(home.glob(".imago-p0-continuous/run-*"))), 1)
                self.assertIsNone(proc.returncode)
                os.kill(child, 0)
            finally:
                if proc.returncode is None:
                    proc.terminate()
                await asyncio.wait_for(proc.wait(), 5)
                server.close()
                await server.wait_closed()
                journal.close()


if __name__ == "__main__":
    unittest.main()
