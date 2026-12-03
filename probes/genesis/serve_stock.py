"""Explicit local laboratory session, private mailbox, no remote listener."""
import argparse
from pathlib import Path
import sys
import time
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from probes.genesis.context_bridge import Bridge
from imago_engine.world import World
from imago_engine.genesis_fixture import playable_apartment_operations
def main():
    p=argparse.ArgumentParser();p.add_argument("--world",required=True,type=Path);p.add_argument("--mailbox",required=True,type=Path)
    p.add_argument("--seconds",type=int,default=120);a=p.parse_args()
    if not 1<=a.seconds<=3600:p.error("bounded laboratory session required")
    if a.world.exists() or a.mailbox.exists():p.error("fresh world and mailbox required")
    a.mailbox.mkdir(parents=True,mode=0o700)
    w=World(a.world)
    try:
        w.commit("seed","operator",0,playable_apartment_operations(),role="operator")
        b=Bridge(w,a.mailbox,"sleeper.actor",{"controller":"sleeper.npc","principal":None,"generation":1},native_map=True)
        end=time.monotonic()+a.seconds
        while time.monotonic()<end:
            b.poll();time.sleep(.05)
    finally:w.close()
if __name__=="__main__":main()
