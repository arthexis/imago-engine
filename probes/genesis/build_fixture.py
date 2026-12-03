"""Package only original test scripts in a deterministic RGSS3 fixture."""
from pathlib import Path
import hashlib
import sys
import zipfile
import zlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from probes.mailbox.probe import marshal_int,marshal_string

def build(output):
    script=(HERE/"context_client.rb").read_bytes()+b"\n"+(HERE/"fixture_scene.rb").read_bytes()
    payload=b"\x04\x08["+marshal_int(1)+b"["+marshal_int(3)+b"i"+marshal_int(1)+marshal_string(b"Imago context")+marshal_string(zlib.compress(script,9))
    ini=b"[Game]\nLibrary=System\\RGSS301.dll\nScripts=Data\\Scripts.rvdata2\nTitle=Imago Context\nRTP=\n"
    with zipfile.ZipFile(output,"x",zipfile.ZIP_STORED) as z:
        for name,data in (("Data/Scripts.rvdata2",payload),("Game.ini",ini)):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.external_attr=0o100644<<16;z.writestr(info,data)
    return hashlib.sha256(Path(output).read_bytes()).hexdigest()
