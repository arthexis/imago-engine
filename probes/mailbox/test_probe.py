import subprocess
import tempfile
import unittest
from pathlib import Path
import zipfile

from probe import HERE, await_ack, build, publish


class ProbeTests(unittest.TestCase):
    def test_reproducible_original_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.mkxpz", Path(tmp) / "b.mkxpz"
            self.assertEqual(build(a), build(b))
            with zipfile.ZipFile(a) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(set(archive.namelist()), {"Game.ini", "Data/Scripts.rvdata2"})
                self.assertIn(b"RTP=\n", archive.read("Game.ini"))
                data = Path(tmp) / "scripts"
                data.write_bytes(archive.read("Data/Scripts.rvdata2"))
                decoded = subprocess.check_output(
                    ["ruby", "-rzlib", "-e", "print Zlib::Inflate.inflate(Marshal.load(File.binread(ARGV[0]))[0][2])", str(data)],
                    timeout=10,
                )
            self.assertEqual(decoded, (HERE / "mailbox.rb").read_bytes() + b"\n" + (HERE / "scene.rb").read_bytes())
            subprocess.run(["ruby", "-c", str(HERE / "scene.rb")], check=True, timeout=10)

    def test_partial_ack_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ack"
            for data in (b"IMAGO1 1 open applied", b"IMAGO1 1 open applied\nextra", b"IMAGO1 0 closed ready\n"):
                path.write_bytes(data)
                with self.assertRaises(TimeoutError):
                    await_ack(tmp, 1, "open", "applied", timeout=0.06)
            path.write_bytes(b"IMAGO1 1 open applied\n")
            self.assertEqual(await_ack(tmp, 1, "open", "applied"), "IMAGO1 1 open applied")

    def test_live_cross_process_mailbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "ImagoMailbox"
            # The same Ruby object stays alive for all messages, no game restart.
            driver = (
                "require ARGV[0]; m = ImagoMailbox.new(ARGV[1]); "
                "STDIN.each_line { m.poll; puts(m.io_error || m.acknowledgement.strip); STDOUT.flush }"
            )
            with subprocess.Popen(
                ["ruby", "-e", driver, str(HERE / "mailbox.rb"), str(directory)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            ) as guest:
                def poll(expected):
                    guest.stdin.write("poll\n")
                    guest.stdin.flush()
                    self.assertEqual(guest.stdout.readline().strip(), expected)
                    revision, door, status = expected.split()[1:]
                    self.assertEqual(await_ack(directory, int(revision), door, status), expected)
                try:
                    poll("IMAGO1 0 closed ready")
                    publish(directory, 1, "open")
                    poll("IMAGO1 1 open applied")
                    poll("IMAGO1 1 open applied")
                    publish(directory, 1, "closed")
                    poll("IMAGO1 1 open conflict")
                    publish(directory, 1, "open")
                    poll("IMAGO1 1 open duplicate")
                    publish(directory, 3, "closed")
                    poll("IMAGO1 1 open gap")
                    (directory / "command").write_bytes(b"invalid\n")
                    poll("IMAGO1 1 open invalid")
                    (directory / "command").write_bytes(b"x" * 4096)
                    poll("IMAGO1 1 open invalid")
                    publish(directory, 2, "closed")
                    poll("IMAGO1 2 closed applied")
                    publish(directory, 1, "open")
                    poll("IMAGO1 2 closed stale")
                    with self.assertRaises(ValueError):
                        publish(directory, 0, "open")
                    with self.assertRaises(ValueError):
                        publish(directory, 3, "execute")
                finally:
                    guest.stdin.close()
                    guest.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
