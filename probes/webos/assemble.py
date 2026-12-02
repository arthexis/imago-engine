"""Stage a separate private diagnostic app from the exact accepted runtime IPK."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

BASE_SHA = "087d7d8c5abb0ca82923502acf29e33edba55aa3f46001382823fd285453294f"
FIXTURE_SHA = "444b7023b46a0e256ba3a2f6968b9c942dea6557caedee4a9944c1c959a3e516"
CORE_SHA = "5e3d16d4502b251ad3a7de105b3edcd9fc5857807f30339f1c873f4f158de5d4"
FRONTEND_SHA = "b7283eff381262e0e241b17fbee3015a613d8a76b5f4b0ec2f1545d04035801d"
PREFIX = "usr/palm/applications/com.arthexis.aeon.rpgplayer/"
APP_ID = "com.arthexis.imago.p0probe"
KEEP = (
    "appinfo.json", "retroarch", "cores/mkxp-z_libretro.so",
    "lib/libSDL2-2.0.so.0", "lib/libatomic.so.1", "lib/libstdc++.so.6",
    "icon160.png", "licenses/RetroArch-COPYING", "licenses/mkxp-z-COPYING",
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(data, expected):
    if digest(data) != expected:
        raise ValueError("artifact hash mismatch")
    return data


def stage(base, launcher, launcher_sha, fixture, output):
    base, launcher, fixture, output = map(Path, (base, launcher, fixture, output))
    checked(base.read_bytes(), BASE_SHA)
    executable = checked(launcher.read_bytes(), launcher_sha)
    content = checked(fixture.read_bytes(), FIXTURE_SHA)
    payload = subprocess.check_output(["ar", "p", str(base), "data.tar.gz"])
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
        members = {}
        for relative in KEEP:
            matches = [m for m in archive.getmembers() if m.name == PREFIX + relative]
            if len(matches) != 1 or not matches[0].isfile():
                raise ValueError("missing/unsafe runtime member: " + relative)
            members[relative] = archive.extractfile(matches[0]).read()
    checked(members["retroarch"], FRONTEND_SHA)
    checked(members["cores/mkxp-z_libretro.so"], CORE_SHA)
    original = json.loads(members.pop("appinfo.json"))
    # Retain only required native app metadata, no old app ID or services.
    info = {k: original[k] for k in ("type", "main", "icon", "largeIcon", "vendor", "resolution") if k in original}
    info.update(id=APP_ID, title="Imago P0 Probe", version="0.1.0", main="launcher")
    if info.get("type") != "native":
        raise ValueError("unexpected app type")
    output.mkdir(mode=0o700)
    for relative, data in members.items():
        dst = output / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        dst.chmod(0o755 if relative == "retroarch" or relative.endswith(".so") or ".so." in relative else 0o644)
    (output / "launcher").write_bytes(executable)
    (output / "launcher").chmod(0o755)
    (output / "Imago-Mailbox-Probe.mkxpz").write_bytes(content)
    (output / "appinfo.json").write_text(json.dumps(info, indent=2) + "\n")
    (output / "IMAGO-PROVENANCE.json").write_text(json.dumps(
        {"base": BASE_SHA, "core": CORE_SHA, "frontend": FRONTEND_SHA,
         "launcher": launcher_sha, "fixture": FIXTURE_SHA, "private_lab_only": True}, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "launcher", "launcher-sha", "fixture", "output"):
        p.add_argument("--" + name, required=True)
    a = p.parse_args()
    stage(a.base, a.launcher, a.launcher_sha, a.fixture, a.output)
