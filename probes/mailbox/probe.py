"""Host-only fixture builder and single-writer mailbox publisher (stdlib)."""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile
import zipfile
import zlib

HERE = Path(__file__).resolve().parent


def marshal_int(n):
    if n == 0:
        return b"\0"
    if 0 < n <= 122:
        return bytes([n + 5])
    data = n.to_bytes((n.bit_length() + 7) // 8, "little")
    return bytes([len(data)]) + data


def marshal_string(data):
    return b'"' + marshal_int(len(data)) + data


def build(output):
    script = (HERE / "mailbox.rb").read_bytes() + b"\n" + (HERE / "scene.rb").read_bytes()
    payload = (b"\x04\x08[" + marshal_int(1) + b"[" + marshal_int(3)
               + b"i" + marshal_int(1) + marshal_string(b"Imago mailbox")
               + marshal_string(zlib.compress(script, 9)))
    ini = b"[Game]\nLibrary=System\\RGSS301.dll\nScripts=Data\\Scripts.rvdata2\nTitle=Imago Mailbox Probe\nRTP=\n"
    with zipfile.ZipFile(output, "x", zipfile.ZIP_STORED) as archive:
        for name, data in (("Data/Scripts.rvdata2", payload), ("Game.ini", ini)):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    return hashlib.sha256(Path(output).read_bytes()).hexdigest()


def publish(directory, revision, door):
    if type(revision) is not int or not 1 <= revision <= 999999999:
        raise ValueError("revision out of range")
    if door not in ("open", "closed"):
        raise ValueError("invalid door state")
    directory = Path(directory)
    # Explicit lab path, no remote service. Use a fresh private directory per run.
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("expected existing private mailbox directory")
    fd, temporary = tempfile.mkstemp(prefix=".command-", dir=directory)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(f"IMAGO1 {revision} {door}\n".encode("ascii"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, directory / "command")
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    make = sub.add_parser("build")
    make.add_argument("output", type=Path)
    send = sub.add_parser("publish")
    send.add_argument("directory", type=Path)
    send.add_argument("revision", type=int)
    send.add_argument("door", choices=("open", "closed"))
    args = parser.parse_args()
    if args.operation == "build":
        print(build(args.output))
    else:
        publish(args.directory, args.revision, args.door)


if __name__ == "__main__":
    main()
