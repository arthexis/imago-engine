import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

import build
import ruby_types
import runtime


class Runtime(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_external_bank(self):
        exe = self.root / "test"
        subprocess.run(["c++", "-std=c++17", "-Wall", "-Werror",
                        Path(__file__).with_name("test_external_sf.cpp"), "-o", exe], check=True)
        subprocess.run([exe], check=True)

    def test_snapshot_excludes_bank(self):
        engine = self.root / "checkout"
        dest = self.root / "engine"
        subprocess.run(["git", "init", "-q", engine], check=True)
        bank = engine / runtime.BANK
        bank.parent.mkdir()
        bank.write_bytes(b"synthetic")
        (engine / "other").touch()
        build.git(engine, "add", ".")
        build.snapshot(engine, dest, ["."], exclude={runtime.BANK})
        self.assertFalse((dest / runtime.BANK).exists())
        self.assertTrue((dest / "other").is_file())
        self.assertEqual(bank.read_bytes(), b"synthetic")
        with self.assertRaisesRegex(ValueError, "review engine overlay"):
            (dest / "assets").mkdir()
            (dest / "assets/meson.build").touch()
            runtime.prepare(dest)

    def fixture(self, path, order):
        path.mkdir(parents=True)
        declarations, values = [], []
        for i in order:
            declarations.append(f"FUNC_TYPE_DECL_EXTERN_T(t{i});\n")
            digest = hashlib.sha256(str(i).encode()).digest()
            escaped = "".join(f"\\x{b:02x}" for b in digest)
            values.append(f'FUNC_TYPE_EXTERN_T(t{i}) = "{escaped}";\n')
        (path / "mkxp-sandbox-ruby-impl.h").write_text("".join(declarations))
        source = path / "mkxp-sandbox-ruby_0.c"
        source.write_text("".join(reversed(values)))
        return source

    def test_reproducible(self):
        a, b = self.root / "a", self.root / "b"
        self.fixture(a, range(90))
        self.fixture(b, reversed(range(90)))
        header = ruby_types.generate(a)
        self.assertEqual(header, ruby_types.generate(b))
        self.assertEqual(len(header.splitlines()), 90)
        self.assertTrue(header.startswith(b'#define t0 "\\x5f\\xec'))

    def test_invalid(self):
        for i, types in enumerate([range(89), range(91), [0] * 90]):
            source = self.fixture(self.root / str(i), types)
            with self.assertRaises(ValueError):
                ruby_types.generate(source.parent)
        source = self.fixture(self.root / "bad", range(90))
        source.write_text(source.read_text().replace("t0)", "unknown)"))
        with self.assertRaises(ValueError):
            ruby_types.generate(source.parent)

    def test_verify(self):
        path = self.root / "engine/libretro/build/libretro-stage1/ruby"
        self.fixture(path, range(90))
        header = path / "mkxp-sandbox-ruby-func-types.h"
        header.write_bytes(ruby_types.generate(path))
        core = self.root / "dist/mkxp-z_libretro.so"
        core.parent.mkdir()
        core.write_bytes(b"RIFFLISTsfbkINFOsdtapdta")
        self.assertEqual(runtime.verify_native(self.root), hashlib.sha256(header.read_bytes()).hexdigest())
        for content in (b"mkxp_gmgsx_sf2", b"xxxRIFF\x10\0\0\0sfbkLIST\x04\0\0\0INFO"):
            core.write_bytes(content)
            with self.assertRaisesRegex(ValueError, "embedded"):
                runtime.verify_native(self.root)
        header.write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "non-reproducible"):
            runtime.verify_native(self.root)
