"""Build v2 session fixture without altering the accepted v1 fixture."""
import argparse
import hashlib
from pathlib import Path
import sys
import zipfile
import zlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
sys.path.insert(0,str(HERE.parent/"mailbox"))
from probe import marshal_int,marshal_string
from imago_engine.representation import door_sprite
def build(output):
    images={s:door_sprite(s) for s in ("intact","cracked")}
    hashes={s:hashlib.sha256(data).hexdigest() for s,data in images.items()}
    script=(HERE/"session_consumer.rb").read_bytes()+b"\n"
    script+=("IMAGO_HASHES={"+",".join("'"+s+"'=>'"+h+"'" for s,h in hashes.items())+"}\n").encode()
    script+=(HERE/"session_scene.rb").read_bytes()
    payload=b"\x04\x08["+marshal_int(1)+b"["+marshal_int(3)+b"i"+marshal_int(1)+marshal_string(b"Imago session projection")+marshal_string(zlib.compress(script,9))
    ini=b"[Game]\nLibrary=System\\RGSS301.dll\nScripts=Data\\Scripts.rvdata2\nTitle=Imago Session Projection\nRTP=\n"
    with zipfile.ZipFile(output,"x",zipfile.ZIP_STORED) as z:
        for name,data in [("Data/Scripts.rvdata2",payload),("Game.ini",ini)]+[("Graphics/Pictures/"+s+".png",v) for s,v in images.items()]:
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.external_attr=0o100644<<16;z.writestr(info,data)
    return hashlib.sha256(Path(output).read_bytes()).hexdigest()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("output",type=Path);print(build(p.parse_args().output))
