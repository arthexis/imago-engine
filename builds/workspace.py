"""Private, single-owner Linux build scratch. No caller-supplied deletion paths."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import time
import uuid

ROOT = Path("/tmp") / f"imago-build-{os.getuid()}"
TTL = 86400
NAME = re.compile(r"[0-9a-f]{32}")


def regular(path):
    if not stat.S_ISREG(path.lstat().st_mode) or path.resolve() != path.absolute():
        raise ValueError("unsafe file")
    return path


def sha(path):
    with regular(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_dir():
            result[str(path.relative_to(root))] = sha(path)
    return result


def private(path):
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or path.resolve() != path.absolute()):
        raise ValueError("unsafe build directory")
    return info


def size(path):
    # Allocated file blocks, excluding directory metadata and symlink targets.
    total = 0
    for parent, _, files in os.walk(path):
        for name in files:
            try:
                total += (Path(parent) / name).lstat().st_blocks * 512
            except FileNotFoundError:
                pass
    return total


@contextlib.contextmanager
def locked(key, create=False):
    if not NAME.fullmatch(key):
        raise ValueError("invalid job ID")
    ROOT.mkdir(mode=0o700, exist_ok=True)
    private(ROOT)
    path = ROOT / key
    if create:
        path.mkdir(mode=0o700)
    info = private(path)
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        marker = path / ".owner"
        token = f"imago-v1 {key} {info.st_dev} {info.st_ino}"
        if create:
            with marker.open("x") as stream:
                stream.write(token)

        def validate():
            if (not os.path.samestat(private(path), os.fstat(fd))
                    or regular(marker).read_text() != token):
                raise ValueError("ownership changed")

        validate()
        yield path, fd, validate
    finally:
        os.close(fd)


def remove(path, validate):
    validate()
    if not shutil.rmtree.avoids_symlink_attacks:
        raise RuntimeError("requires fd-based rmtree")
    # Refuse nested mounts, including same-device bind mounts.
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        if Path(line.split()[4]).is_relative_to(path):
            raise ValueError("mounted job")
    shutil.rmtree(path)


def expire():
    if not ROOT.exists():
        return
    private(ROOT)
    for path in ROOT.iterdir():
        try:
            with locked(path.name) as (job, _, validate):
                if time.time() - (job / ".owner").stat().st_mtime >= TTL:
                    remove(job, validate)
        except (OSError, ValueError):
            continue  # busy, foreign, changed or already gone


class Job:
    def __init__(self, path, fd):
        self.path = path
        self.fd = fd
        self.attempt = None
        self.peak = 0
        self.residual = None

    def sample(self):
        self.peak = max(self.peak, size(self.path))

    def run(self, argv, **kwargs):
        # The process group inherits the lease even if the supervisor dies.
        with subprocess.Popen(argv, start_new_session=True, pass_fds=(self.fd,),
                              **kwargs) as child:
            try:
                while True:
                    self.sample()
                    try:
                        code = child.wait(timeout=2)
                        break
                    except subprocess.TimeoutExpired:
                        continue
                if code:
                    raise subprocess.CalledProcessError(code, argv)
            finally:
                if child.poll() is None:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        pass
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                child.wait()
                self.sample()


def interrupt(signum, frame):
    raise KeyboardInterrupt


@contextlib.contextmanager
def workspace(resume=None, keep=False, *, isolated=False):
    if isolated and (resume is not None or keep):
        raise ValueError("isolated container requires a fresh workspace")
    expire()
    key = resume if resume is not None else uuid.uuid4().hex
    if isolated:
        # Each disposable build container has a separate /tmp. Exclusive
        # creation and the normal lease still reject any existing directory.
        key = "0" * 32
    with locked(key, resume is None) as (path, fd, validate):
        job = Job(path, fd)
        previous = {s: signal.signal(s, interrupt)
                    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        success = False
        try:
            yield job
            success = True
        finally:
            for s in previous:
                signal.signal(s, signal.SIG_IGN)
            try:
                validate()
                job.sample()
                if not success and keep and job.attempt is not None:
                    # Never resume a partial compiler, local source or donor tree.
                    remove(job.attempt, validate)
                    keep = size(path) <= 2**31
                if not success and keep:
                    (path / ".owner").touch()
                    print("Resume ID", key, flush=True)
                else:
                    remove(path, validate)
                job.residual = size(path)
                print(json.dumps(dict(peak_bytes=job.peak, residual_bytes=job.residual)),
                      flush=True)
            finally:
                for s, handler in previous.items():
                    signal.signal(s, handler)
