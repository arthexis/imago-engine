"""Fetch one pinned SDK. A failed job may reuse only checked archives."""
import os
from pathlib import Path
import subprocess
import sys

from workspace import sha


def unpack(url, expected, destination):
    archive = Path(os.environ["IMAGO_DOWNLOADS"]) / expected
    if not archive.exists():
        part = Path(os.environ["RUNNER_TEMP"]) / "download.part"
        subprocess.run(["curl", "-fLsS", "--retry", "2", url, "-o", part], check=True)
        if sha(part) != expected:
            raise ValueError("SDK checksum mismatch")
        part.rename(archive)
    elif sha(archive) != expected:
        raise ValueError("invalid checkpoint")
    target = Path(destination)
    target.mkdir(exist_ok=True)
    flags = [] if url.endswith(".bz2") else ["--strip-components=1"]
    subprocess.run(["tar", "-xf", archive, "-C", target, *flags], check=True)
    if os.environ["IMAGO_KEEP"] != "1":
        archive.unlink()


if __name__ == "__main__":
    unpack(*sys.argv[1:])
