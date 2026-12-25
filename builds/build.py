"""Run a reviewed build in private scratch and seal a fresh local result."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

import runtime
from workspace import ROOT, inventory, private, regular, sha, size, workspace

REPO = Path(__file__).resolve().parents[1]
ENGINE = "ef4d336850bf749b531386522109a165c002354b"
CHECKS = {
    "native": "engine revision, submodules, BUILD-IDENTITY, ELF64 x86-64, ldd",
    "session": "Mongoose hashes, host ELF",
    "probe": "SDK digest, ARM ELF32, interpreter and dynamic section",
    "relay": "SDK digest, ARM ELF32, interpreter and Ruby fixture syntax",
    "outbound": "Mongoose hashes, host TLS integration, SDK digest, ARM ELF32",
    "genesis": "Mongoose hashes, awake lifecycle, host WSS, SDK digest, ARM ELF32",
    "ipk": "pinned inputs, control identity, complete payload and licenses",
}


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, *args],
                                   env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))


def snapshot(root, dest, paths, exclude=()):
    # Use working bytes (including local edits), never export .git or untracked data.
    files = git(root, "ls-files", "--recurse-submodules", "-z", "--", *paths)
    for raw in files.split(b"\0"):
        if not raw:
            continue
        name = os.fsdecode(raw)
        if name in exclude:
            continue
        src, dst = root / name, dest / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_symlink() and src.resolve().is_relative_to(root) and root != REPO:
            if os.path.isabs(os.readlink(src)):
                raise ValueError("absolute source link")
            dst.symlink_to(os.readlink(src))
        else:
            shutil.copy2(regular(src), dst)


def sources(work, target):
    snapshot(REPO, work, ["builds", "probes", "imago_engine", "LICENSE",
                          "LICENSES", "NOTICE", ".github/workflows"])
    meta = {"revision": git(REPO, "rev-parse", "HEAD").decode().strip(),
            "target": target, "checks": CHECKS[target],
            "recipe": f"python3 builds/build.py {target} --output NEW"}
    if target == "native":
        engine = REPO / "engine"
        if engine.resolve() != engine or git(engine, "rev-parse", "HEAD").decode().strip() != ENGINE:
            raise ValueError("wrong engine")
        modules = git(engine, "submodule", "status", "--recursive").decode().splitlines()
        if any(not line.startswith(" ") for line in modules):
            raise ValueError("uninitialized or changed submodule")
        meta.update(engine=ENGINE, submodules=modules)
        snapshot(engine, work / "engine", ["."], exclude={runtime.BANK})
        runtime.prepare(work / "engine")
        (work / "engine-revision").write_text(ENGINE)
    with tarfile.open(work / "sources.tar.gz", "x:gz", compresslevel=3) as archive:
        for item in sorted(work.iterdir()):
            if item.name != "sources.tar.gz":
                archive.add(item, arcname=item.name)
    if target == "native":
        # Supply Meson's vcs_tag without copying Git history or updating the checkout.
        git(work / "engine", "init", "-q")
        objects = git(REPO / "engine", "rev-parse", "--path-format=absolute",
                      "--git-path", "objects")
        (work / "engine/.git/objects/info/alternates").write_bytes(objects)
        git(work / "engine", "update-ref", "--no-deref", "HEAD", ENGINE)
    return meta


def save_dependencies(work, meta):
    build = work / "engine/libretro/build"
    downloads = build / "downloads"
    deps = [downloads / name for name in ("ruby", "wabt", "libyaml", "zlib")]
    deps.append(build / "libretro-stage1/boost_predef")
    meta["dependencies"] = {}
    with tarfile.open(work / "dependencies.tar.gz", "x:gz", compresslevel=3) as archive:
        for dep in deps:
            meta["dependencies"][dep.name] = git(dep, "rev-parse", "HEAD").decode().strip()
            # Store pristine sources. Engine patches and flags are in the recipe.
            with subprocess.Popen(["git", "-C", dep, "archive", "HEAD"],
                                  stdout=subprocess.PIPE) as child:
                with tarfile.open(fileobj=child.stdout, mode="r|") as source:
                    for item in source:
                        data = source.extractfile(item) if item.isfile() else None
                        item.name = f"dependencies/{dep.name}/{item.name}"
                        # A Git PAX path overrides TarInfo.name for long or UTF-8
                        # paths. Regenerate it with the dependency prefix intact.
                        item.pax_headers.pop("path", None)
                        archive.addfile(item, data)
                if child.wait():
                    raise ValueError("source archive failed")
        header = regular(downloads / "picosha2/picosha2.h")
        archive.add(header, arcname="dependencies/picosha2.h")


def verify(output):
    receipt = json.loads(regular(output / "receipt.json").read_text())
    files = inventory(output)
    del files["receipt.json"]
    if not files or receipt["files"] != files or "sources.tar.gz" not in files:
        raise ValueError("result changed")
    return receipt


def seal(work, output, meta):
    result = work / "dist"
    files = inventory(result)
    if not files or "receipt.json" in files:
        raise ValueError("invalid build output")
    if meta["target"] != "ipk":
        sums = regular(result / "SHA256SUMS").read_text().splitlines()
        expected = sorted(f"{h}  {n}" for n, h in files.items() if n != "SHA256SUMS")
        if not expected or sorted(sums) != expected:
            raise ValueError("checksum mismatch")
        print(*sums, sep="\n")
    (work / "sources.tar.gz").rename(result / "sources.tar.gz")
    if meta["target"] == "native":
        evidence = result / "dependencies.tar.gz"
        (work / evidence.name).rename(evidence)
        with tarfile.open(evidence) as archive:
            names = {m.name.split("/")[1] for m in archive if m.isfile()}
            if names != set(meta["dependencies"]) | {"picosha2.h"}:
                raise ValueError("incomplete dependency sources")
    dep = work / "tmp/transport"
    if meta["target"] in ("outbound", "genesis", "session"):
        for name in ("mongoose.c", "mongoose.h"):
            shutil.copy2(regular(dep / name), result / name)
    meta["files"] = inventory(result)
    with tarfile.open(result / "sources.tar.gz") as archive:
        for required in ("LICENSE", "NOTICE", "builds/build.py", "builds/workspace.py"):
            if not archive.getmember(required).isfile():
                raise ValueError("missing source evidence")
    print(json.dumps({"target": meta["target"], "checks": meta["checks"],
                      "evidence": {k: v for k, v in meta["files"].items()
                                   if k.endswith(".tar.gz")}}))
    output.mkdir(mode=0o700)
    for name in meta["files"]:
        shutil.move(result / name, output / name)
    if inventory(output) != meta["files"]:
        raise ValueError("output copy failed")
    with (output / "receipt.json").open("x") as stream:
        json.dump(meta, stream, indent=2, sort_keys=True)
    verify(output)


def build(args):
    output = args.output.absolute()
    if (output.resolve() != output or output.is_relative_to(ROOT)
            or not output.parent.is_dir() or output.exists() or output.is_symlink()):
        raise ValueError("need a new output path outside scratch")
    if args.isolated_container and args.target != "native":
        raise ValueError("isolated container mode is native only")
    with workspace(args.resume, args.keep_on_failure, isolated=args.isolated_container) as job:
        if args.isolated_container:
            work = job.path / "attempt"
            work.mkdir(mode=0o700)
        else:
            work = Path(tempfile.mkdtemp(prefix="attempt-", dir=job.path))
        job.attempt = work
        downloads = job.path / "downloads"
        downloads.mkdir(mode=0o700, exist_ok=True)
        private(downloads)
        meta = sources(work, args.target)
        if args.isolated_container:
            meta["recipe"] += " --isolated-container"
        tmp = work / "tmp"
        tmp.mkdir()
        env = dict(os.environ, RUNNER_TEMP=str(tmp), TMPDIR=str(tmp),
                   XDG_CACHE_HOME=str(tmp / "cache"), PYTHONDONTWRITEBYTECODE="1",
                   IMAGO_DOWNLOADS=str(downloads), IMAGO_ATTEMPT=str(work),
                   IMAGO_KEEP=str(int(args.keep_on_failure)))
        if args.target == "ipk":
            from package import package
            package(job, work, args, env, meta)
        else:
            job.run(["bash", "-euo", "pipefail", f"builds/{args.target}.sh"],
                    cwd=work, env=env)
        if args.target == "native":
            meta["ruby_types_sha256"] = runtime.verify_native(work)
            print("ruby_types_sha256=" + meta["ruby_types_sha256"])
            save_dependencies(work, meta)
        job.sample()
        meta["sampled_peak_bytes"] = job.peak
        seal(work, output, meta)
    verify(output)
    print(json.dumps(dict(result_bytes=size(output), revision=meta["revision"],
                          receipt_sha256=sha(output / "receipt.json"))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=[*CHECKS, "verify"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--keep-on-failure", action="store_true")
    parser.add_argument("--resume")
    parser.add_argument("--isolated-container", action="store_true",
                        help="stable native paths in a disposable container with private /tmp")
    for option in ("base", "launcher", "fixture", "launcher-sha", "source-evidence"):
        parser.add_argument("--" + option)
    args = parser.parse_args()
    if args.target == "verify":
        verify(args.output)
        print(sha(args.output / "receipt.json"))
    else:
        build(args)
