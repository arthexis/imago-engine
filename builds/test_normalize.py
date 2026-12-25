from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import normalize
import workspace as ws


class Reproducibility(unittest.TestCase):
    def test_paths_dates_modes_and_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = []
            for i in range(2):
                work = Path(tmp) / str(i)
                work.mkdir()
                path = work / "dist.zip"
                files = {"lib/": b"", "lib/rbconfig.rb": bytes(work) + b"/sdk", "bin/app": b"test"}
                files["lib/pkgconfig/ruby-3.3.pc"] = b"Libs: -L" + bytes(work) + b"/lib"
                with zipfile.ZipFile(path, "w") as z:
                    for name in sorted(files, reverse=bool(i)):
                        entry = zipfile.ZipInfo(name, (2024 + i, 1, 1, 0, 0, 0))
                        entry.external_attr = ((0o700 if name == "bin/app" else 0o600) | i*0o044) << 16
                        z.writestr(entry, files[name])
                normalize.normalize(path, work)
                with zipfile.ZipFile(path) as z:
                    self.assertEqual(z.read("lib/rbconfig.rb"), b"/imago/build/sdk")
                    self.assertEqual(z.read("bin/app"), b"test")
                    self.assertEqual(z.read("lib/pkgconfig/ruby-3.3.pc"), b"Libs: -L/imago/build/lib")
                    self.assertEqual(z.getinfo("bin/app").external_attr >> 16, 0o100755)
                    self.assertEqual(z.namelist(), sorted(files))
                results.append(path.read_bytes())
            self.assertEqual(*results)

    def test_unexpected_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dist.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("other.rb", tmp)
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                normalize.normalize(path, Path(tmp))
            self.assertEqual(before, path.read_bytes())

    def test_container_exclusion(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ws, "ROOT", Path(tmp) / "jobs"):
            with ws.workspace(isolated=True) as job:
                with self.assertRaises(FileExistsError), ws.workspace(isolated=True):
                    self.fail("reused active workspace")
                self.assertTrue(job.path.exists())
            self.assertFalse(job.path.exists())
            with ws.workspace(isolated=True) as other:
                self.assertEqual(job.path, other.path)
            with self.assertRaises(ValueError), ws.workspace(keep=True, isolated=True):
                self.fail("accepted persistent workspace")
