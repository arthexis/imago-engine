"""Private P0 packaging. Never install, sign, upload or extract an untrusted tar."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

from workspace import inventory, regular, sha

APP = "com.arthexis.imago.p0probe"


def members(ipk, section):
    data = subprocess.check_output(["ar", "p", ipk, section + ".tar.gz"])
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        seen = set()
        for item in archive:
            name = item.name.removeprefix("./")
            if name.startswith("/") or ".." in name.split("/") or name in seen:
                raise ValueError("unsafe package member")
            seen.add(name)
            if item.isdir():
                continue
            if not item.isfile():
                raise ValueError("non-regular package member")
            yield name, item.mode, archive.extractfile(item).read()


def inspect(ipk, expected):
    parts = subprocess.check_output(["ar", "t", ipk]).decode().splitlines()
    if sorted(parts) != ["control.tar.gz", "data.tar.gz", "debian-binary"]:
        raise ValueError("unexpected IPK layout")
    control = {name: data for name, _, data in members(ipk, "control")}
    fields = control["control"].decode().splitlines()
    for key, value in (("Package", APP), ("Version", "0.1.0")):
        if [line.split(":", 1)[1].strip() for line in fields
                if line.startswith(key + ":")] != [value]:
            raise ValueError("wrong IPK identity")
    actual = {}
    prefix = f"usr/palm/applications/{APP}/"
    for name, mode, data in members(ipk, "data"):
        if name == f"usr/palm/packages/{APP}/packageinfo.json":
            if json.loads(data)["id"] != APP:
                raise ValueError("wrong package metadata")
            continue
        if not name.startswith(prefix):
            raise ValueError("unexpected package payload")
        relative = name[len(prefix):]
        if relative in ("launcher", "retroarch") and not mode & 0o111:
            raise ValueError("not executable")
        actual[relative] = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError("payload mismatch")


def package(job, work, args, env, meta):
    inputs = {k: regular(Path(getattr(args, k)).absolute())
              for k in ("base", "launcher", "fixture", "source_evidence")}
    meta["inputs"] = {k: sha(v) for k, v in inputs.items()}
    meta["private_lab_only"] = True
    meta["recipe"] += " --base BASE --launcher LAUNCHER --fixture FIXTURE " \
                      "--source-evidence EVIDENCE --launcher-sha " + args.launcher_sha
    app = work / "app"
    job.run([sys.executable, "probes/webos/assemble.py", "--base", inputs["base"],
             "--launcher", inputs["launcher"], "--launcher-sha", args.launcher_sha,
             "--fixture", inputs["fixture"], "--output", app], cwd=work, env=env)
    expected = inventory(app)
    tool = Path(shutil.which("ares-package")).resolve()
    meta["packager_sha256"] = sha(tool)
    out = work / "packaged"
    out.mkdir()
    job.run([tool, "--no-minify", "-o", out, app], cwd=work, env=env)
    ipk, = out.glob("*.ipk")
    inspect(regular(ipk), expected)
    result = work / "dist"
    result.mkdir()
    ipk.rename(result / "probe.ipk")
    evidence = inputs["source_evidence"]
    if not evidence.stat().st_size:
        raise ValueError("empty source evidence")
    shutil.copyfile(evidence, result / "source-evidence")
    if sha(result / "source-evidence") != meta["inputs"]["source_evidence"]:
        raise ValueError("source evidence changed")
    meta["payload"] = expected
