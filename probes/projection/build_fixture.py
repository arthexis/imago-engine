"""Build separate RGSS3 data-only projection fixture with original library PNGs."""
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
    intact,cracked=door_sprite("intact"),door_sprite("cracked")
    script=(HERE/"consumer.rb").read_bytes()+b"\n"
    script+=("IMAGO_ASSET=['"+cracked.hex()+"'].pack('H*')\nIMAGO_HASH='"+hashlib.sha256(cracked).hexdigest()+"'\n").encode()
    script+=(HERE/"scene.rb").read_bytes()
    payload=(b"\x04\x08["+marshal_int(1)+b"["+marshal_int(3)+b"i"+marshal_int(1)
             +marshal_string(b"Imago semantic projection")+marshal_string(zlib.compress(script,9)))
    ini=b"[Game]\nLibrary=System\\RGSS301.dll\nScripts=Data\\Scripts.rvdata2\nTitle=Imago Semantic Projection\nRTP=\n"
    with zipfile.ZipFile(output,"x",zipfile.ZIP_STORED) as archive:
        for name,data in (("Data/Scripts.rvdata2",payload),("Game.ini",ini),
                          ("Graphics/Pictures/intact.png",intact),("Graphics/Pictures/cracked.png",cracked)):
            entry=zipfile.ZipInfo(name,(1980,1,1,0,0,0));entry.external_attr=0o100644<<16
            archive.writestr(entry,data)
    return hashlib.sha256(Path(output).read_bytes()).hexdigest()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("output",type=Path)
    print(build(p.parse_args().output))
