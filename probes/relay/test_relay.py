"""Exercise the native relay with the real Ruby mailbox logic in a child process."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest

from cli import request

HERE = Path(__file__).resolve().parent
MOCK = r'''#!/usr/bin/env python3
import os, pathlib, sys
cfg=pathlib.Path(sys.argv[sys.argv.index("--config")+1]).read_text()
root=pathlib.Path(next(l.split('"')[1] for l in cfg.splitlines() if l.startswith("savefile_directory")))
mailbox=root/"mkxp-z/Saves/Imago Mailbox Probe-/ImagoMailbox"
os.execvp("ruby", ["ruby", "-e", "require ARGV[0]; m=ImagoMailbox.new(ARGV[1]); loop { m.poll; sleep 0.025 }", os.environ["IMAGO_TEST_RUBY"], str(mailbox)])
'''


class RelayTest(unittest.TestCase):
    def test_single_session_and_authority(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            home.mkdir()
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-O2",
                            "-DIMAGO_RELAY_HOST_TEST", f"-DRELAY_PORT={port}", "-DLEASE_MS=30000",
                            "-DWAIT_MS=10000", str(HERE / "relay.c"), "-o", str(root / "launcher")], check=True)
            frontend = root / "retroarch"
            frontend.write_text(MOCK)
            frontend.chmod(0o700)
            env = dict(os.environ, HOME=str(home), IMAGO_TEST_RUBY=str(HERE.parent / "mailbox" / "mailbox.rb"))
            process = subprocess.Popen([str(root / "launcher")], env=env, stdout=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    keys = list(home.glob(".imago-p0-relay/run-*/saves/mkxp-z/Saves/Imago Mailbox Probe-/ImagoMailbox/pair"))
                    if keys and keys[0].with_name("ack").exists():
                        break
                    self.assertIsNone(process.poll(), "native relay exited before guest ready")
                    time.sleep(0.05)
                else:
                    self.fail("relay did not initialize")
                key = keys[0].read_text().strip()
                self.assertEqual(request("0"*32, "STATUS", port), "IMAGO1 ERROR auth")
                self.assertEqual(request(key, "STATUS", port), "IMAGO1 0 closed ready")
                self.assertEqual(request(key, "CAST 0 open", port), "IMAGO1 1 open applied")
                self.assertEqual(request(key, "CAST 0 closed", port), "IMAGO1 1 open stale")
                self.assertEqual(request(key, "STATUS", port), "IMAGO1 1 open ready")
                self.assertEqual(request(key, "CAST 1 closed", port), "IMAGO1 2 closed applied")
                with socket.create_connection(("127.0.0.1",port), timeout=2) as s:
                    s.sendall(f"IMAGO1 {key} CAST 2 arbitrary\n".encode())
                    self.assertEqual(s.recv(96), b"IMAGO1 ERROR invalid\n")
                self.assertEqual(request(key, "STATUS", port), "IMAGO1 2 closed ready")
                self.assertIsNone(process.poll())
            finally:
                process.terminate()
                process.wait(timeout=5)
            self.assertFalse(keys[0].exists())


if __name__ == "__main__":
    unittest.main()
