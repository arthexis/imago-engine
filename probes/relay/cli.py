"""P0 diagnostic client. Use only through an authenticated local SSH tunnel."""
import argparse
import getpass
import re
import socket
import stat
from pathlib import Path

KEY = re.compile(r"[0-9a-f]{32}")
ACK = re.compile(rb"IMAGO1 ([0-9]{1,9}) (open|closed) (ready|applied|stale)\n")
ERROR = re.compile(rb"IMAGO1 ERROR (auth|invalid|publish|uncertain)\n")


def request(key, command, port=37843, timeout=25):
    if not KEY.fullmatch(key):
        raise ValueError("invalid session key")
    if command != "STATUS" and not re.fullmatch(r"CAST (0|[1-9][0-9]{0,8}) (open|closed)", command):
        raise ValueError("invalid command")
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as conn:
        conn.sendall(f"IMAGO1 {key} {command}\n".encode("ascii"))
        response = b""
        while len(response) < 96:
            part = conn.recv(96 - len(response))
            if not part:
                break
            response += part
        if not (ACK.fullmatch(response) or ERROR.fullmatch(response)):
            raise RuntimeError("invalid/incomplete relay response; outcome unknown")
        return response.decode("ascii").strip()


def read_key(path):
    if path is None:
        return getpass.getpass("TV session key: ").strip()
    path = Path(path)
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o077 or st.st_uid != __import__("os").getuid():
        raise ValueError("key file must be private and owned by current user")
    with path.open("r", encoding="ascii") as f:
        return f.read(34).strip()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=37843)
    p.add_argument("--key-file", type=Path)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("status")
    cast = sub.add_parser("cast")
    cast.add_argument("expected_revision", type=int)
    cast.add_argument("door", choices=("open", "closed"))
    a = p.parse_args()
    command = "STATUS" if a.action == "status" else f"CAST {a.expected_revision} {a.door}"
    result = request(read_key(a.key_file), command, a.port)
    print(result)
    return int(" ERROR " in result or result.endswith(" stale"))


if __name__ == "__main__":
    raise SystemExit(main())
