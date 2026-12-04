"""Operator-side CLI for an explicitly approved, local TV lab session.

It cannot approve a launch or change the world directly. Commands are single
use and the acknowledgement comes from the actual rendered RGSS guest.
"""
import argparse
import json
import os
from pathlib import Path
import time

KEYS=("UP","DOWN","LEFT","RIGHT","X","Y","A","B","L3")

def status(root):
    root=root.resolve(strict=True)
    if root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077:
        raise ValueError("session directory must be private and operator-owned")
    return json.loads((root/"status.json").read_text())

def press(root,key,frames):
    s=status(root)
    if key not in KEYS or not 1<=frames<=30:raise ValueError("invalid input")
    if s["state"]!="ready" or not s["lab_enabled"] or s["lab_pending"] is not None:
        raise ValueError("approved idle lab session required")
    seq=s["lab_sequence"]+1;launch=s["launch"]
    # Exclusive create and atomic publication; never overwrite another
    # operator's command, including one whose acknowledgement is uncertain.
    lock=root/"lab-command.lock"
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.close(fd)
    try:
        if (root/"lab-command").exists() or status(root)!=s:
            # Gameplay pulses can update revision; only input/session fields
            # are relevant to safe command submission.
            latest=status(root)
            if (root/"lab-command").exists() or any(latest[k]!=s[k] for k in ("state","launch","lab_sequence","lab_pending")):
                raise ValueError("session changed")
        tmp=root/"lab-command.tmp"
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:f.write(f"IMAGOC-TV INPUT {launch} {seq} {key} {frames}\n")
        os.replace(tmp,root/"lab-command")
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            try:r=json.loads((root/"lab-receipt.json").read_text())
            except FileNotFoundError:r={}
            if r.get("sequence")==seq and r.get("launch")==launch:return r
            current=status(root)
            if current["launch"]!=launch or current["state"]!="ready":raise RuntimeError("session closed")
            time.sleep(.05)
        raise TimeoutError("input uncertain; do not replay")
    finally:lock.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--session",required=True,type=Path)
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("status");q=sub.add_parser("press");q.add_argument("key",choices=KEYS);q.add_argument("--frames",type=int,default=8)
    a=p.parse_args();print(json.dumps(status(a.session) if a.command=="status" else press(a.session,a.key,a.frames),indent=2))
if __name__=="__main__":main()
