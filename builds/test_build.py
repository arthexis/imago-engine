import hashlib
import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import build
import download
import package
import workspace as ws


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        for mod in (ws, build):
            p = patch.object(mod, "ROOT", self.base / "jobs")
            p.start()
            self.addCleanup(p.stop)
        self.result = self.base / "result"

    def test_complete(self):
        with ws.workspace() as job:
            work = job.path / "attempt"
            work.mkdir()
            meta = build.sources(work, "probe")
            meta["checks"] = "synthetic host compile only"
            dist = work / "dist"
            dist.mkdir()
            job.run(["cc", "probes/webos/launcher.c", "-o", "dist/launcher"], cwd=work)
            (dist / "SHA256SUMS").write_text(ws.sha(dist / "launcher") + "  launcher\n")
            build.seal(work, self.result, meta)
        self.assertGreater(job.peak, 0)
        self.assertEqual(job.residual, 0)
        build.verify(self.result)
        with tarfile.open(self.result / "sources.tar.gz") as archive:
            for name in ("LICENSE", "NOTICE", "probes/webos/launcher.c", "builds/probe.sh"):
                self.assertTrue(archive.getmember(name).isfile())
        (self.result / "launcher").write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            build.verify(self.result)

    def test_reject_existing_output_and_symlink_parent(self):
        from argparse import Namespace
        self.result.mkdir()
        (self.result / "runtime").write_text("active")
        link = self.base / "alias"
        link.symlink_to(self.result)
        for output in (self.result, link / "new", ws.ROOT / "outside"):
            with self.assertRaises(ValueError):
                build.build(Namespace(output=output))
        self.assertEqual((self.result / "runtime").read_text(), "active")
        self.assertFalse((self.result / "new").exists())

    def test_long_dependency_paths(self):
        root = self.base / "engine/libretro/build"
        deps = root / "downloads"
        (deps / "picosha2").mkdir(parents=True)
        (deps / "picosha2/picosha2.h").write_text("fixture")
        name = "x" * 130
        for dep in ("ruby", "wabt", "libyaml", "zlib", "boost_predef"):
            folder = (root / "libretro-stage1" if dep == "boost_predef" else deps) / dep
            folder.mkdir(parents=True)
            build.git(folder, "init", "-q")
            (folder / name).write_text(dep)
            build.git(folder, "add", name)
            build.git(folder, "-c", "user.name=fixture", "-c", "user.email=test@example.invalid",
                      "commit", "-qm", "test")
        build.save_dependencies(self.base, {})
        with tarfile.open(self.base / "dependencies.tar.gz") as archive:
            self.assertEqual(archive.extractfile("dependencies/ruby/" + name).read(), b"ruby")
            self.assertTrue(all(n.startswith("dependencies/") for n in archive.getnames()))

    def test_failed_process(self):
        with self.assertRaises(subprocess.CalledProcessError):
            with ws.workspace() as job:
                job.run(["bash", "-c", "echo object > temp; exit 2"], cwd=job.path)
        self.assertFalse(job.path.exists())

    def test_real_cancel(self):
        with self.assertRaises(KeyboardInterrupt):
            with ws.workspace() as job:
                job.run(["bash", "-c", "kill -TERM $PPID; sleep 15"])
        self.assertFalse(job.path.exists())

    def test_bad_hash(self):
        with self.assertRaises(ValueError):
            with ws.workspace() as job:
                dist = job.path / "dist"
                dist.mkdir()
                (dist / "launcher").write_text("bad")
                (dist / "SHA256SUMS").write_text("bad")
                build.seal(job.path, self.result, {"target": "probe"})
        self.assertFalse(self.result.exists())

    def test_locked_expired_foreign(self):
        with ws.workspace() as job:
            marker = job.path / ".owner"
            os.utime(marker, (1, 1))
            foreign = ws.ROOT / ("a" * 32)
            foreign.mkdir(mode=0o700)
            (foreign / ".owner").write_text(marker.read_text())
            ws.expire()
            self.assertTrue(job.path.exists())
            self.assertTrue(foreign.exists())
            with self.assertRaises(BlockingIOError):
                with ws.workspace(job.path.name):
                    self.fail()

    def test_expiry_and_resume(self):
        for resume in (True, False):
            with self.assertRaises(RuntimeError):
                with ws.workspace(keep=True) as job:
                    (job.path / "part").write_text("resume")
                    raise RuntimeError
            self.assertTrue(job.residual)
            if resume:
                with ws.workspace(job.path.name) as other:
                    self.assertEqual((other.path / "part").read_text(), "resume")
            else:
                os.utime(job.path / ".owner", (1, 1))
                ws.expire()
            self.assertFalse(job.path.exists())

    def test_links_and_escape(self):
        receipt = self.base / "local-only"
        receipt.write_text("safe")
        with ws.workspace() as job:
            (job.path / "outside").symlink_to(self.base)
            with self.assertRaises(ValueError):
                ws.inventory(job.path)
        link = ws.ROOT / ("b" * 32)
        link.symlink_to(self.base)
        for key in (link.name, "../local-only", str(self.base), ""):
            with self.assertRaises(ValueError):
                with ws.workspace(key):
                    self.fail()
        self.assertEqual(receipt.read_text(), "safe")

    def test_checkpoint_reuse(self):
        with self.assertRaises(RuntimeError):
            with ws.workspace(keep=True) as job:
                job.attempt = job.path / "attempt-first"
                job.attempt.mkdir()
                (job.attempt / "private").write_bytes(b"private")
                downloads = job.path / "downloads"
                downloads.mkdir(mode=0o700)
                archive = downloads / "sdk"
                with tarfile.open(archive, "w:gz") as tar:
                    tar.add(job.attempt / "private", arcname="sdk/example")
                digest = ws.sha(archive)
                archive.rename(downloads / digest)
                raise RuntimeError
        self.assertFalse(job.attempt.exists())
        with ws.workspace(job.path.name) as other, patch.dict(
                os.environ, IMAGO_DOWNLOADS=str(downloads), IMAGO_KEEP="0"):
            download.unpack("offline.tar.gz", digest, other.path / "sdk")
            self.assertTrue((other.path / "sdk/example").is_file())
            (downloads / digest).write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                download.unpack("offline.tar.gz", digest, other.path / "bad")

    def test_ipk_roundtrip(self):
        with ws.workspace() as job:
            d = job.path
            (d / "debian-binary").write_bytes(b"2.0\n")
            for section, name, data in (
                ("control", "control", f"Package: {package.APP}\nVersion: 0.1.0\n".encode()),
                ("data", f"usr/palm/applications/{package.APP}/launcher", b"synthetic"),
            ):
                with tarfile.open(d / (section + ".tar.gz"), "w:gz") as archive:
                    item = tarfile.TarInfo(name)
                    item.mode, item.size = 0o755, len(data)
                    archive.addfile(item, io.BytesIO(data))
            job.run(["ar", "rc", "test.ipk", "debian-binary", "control.tar.gz",
                     "data.tar.gz"], cwd=d)
            package.inspect(d / "test.ipk", {"launcher": hashlib.sha256(data).hexdigest()})
            with self.assertRaises(ValueError):
                package.inspect(d / "test.ipk", {"launcher": "invalid"})
