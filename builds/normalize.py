"""Canonicalize the two archives that Meson embeds in the native runtime."""
import hashlib
from pathlib import Path
import stat
import sys
import zipfile

ROOT = b"/imago/build"


def normalize(path, attempt):
    prefix = bytes(attempt)
    output = path.with_suffix(".normalized")
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(output, "x") as target:
        names = source.namelist()
        if len(names) != len(set(names)):
            raise ValueError("duplicate embedded ZIP entry")
        for name in sorted(names):
            entry = source.getinfo(name)
            data = source.read(entry)
            if name.endswith("/rbconfig.rb") or name == "lib/pkgconfig/ruby-3.3.pc":
                data = data.replace(prefix + b"/", ROOT + b"/")
            if prefix in data:
                raise ValueError(f"build path in {name}")
            # ZipInfo defaults to the earliest DOS date and no extra fields.
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            if entry.is_dir():
                info.external_attr = ((stat.S_IFDIR | 0o755) << 16) | 0x10
            else:
                mode = 0o755 if (entry.external_attr >> 16) & 0o111 else 0o644
                info.external_attr = (stat.S_IFREG | mode) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(info, data)
    output.replace(path)


if __name__ == "__main__":
    work = Path(sys.argv[1])
    build = work / "engine/libretro/build"
    for archive in ("dist.zip", "preload.zip"):
        normalize(build / "libretro-stage1" / archive, work)
    for part in ("libretro-stage1/preload.zip", "libretro-stage1/dist.zip", "lib/Dist/bin/ruby"):
        with (build / part).open("rb") as stream:
            print(part, hashlib.file_digest(stream, "sha256").hexdigest())
