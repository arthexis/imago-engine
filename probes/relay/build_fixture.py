"""Build distinct relay fixture from the accepted original data-only game."""
import argparse
import hashlib
from pathlib import Path
import sys
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "mailbox"))
from probe import marshal_int, marshal_string


def build(output):
    mailbox = (HERE.parent / "mailbox" / "mailbox.rb").read_bytes()
    scene = (HERE.parent / "mailbox" / "scene.rb").read_text()
    old = 'label.bitmap.draw_text(0, 56, 544, 26, "B: exit", 1)'
    new = '''begin
          pair = File.open("/Save/ImagoMailbox/pair", "rb") { |f| f.read(34) }
          pair = pair && /\\A[0-9a-f]{32}\\n\\z/.match(pair) ? pair.strip : "unavailable"
        rescue StandardError
          pair = "unavailable"
        end
        label.bitmap.font.size = 18
        label.bitmap.draw_text(0, 56, 544, 26, "Session: #{pair}", 1)
        label.bitmap.font.size = 22'''
    if scene.count(old) != 1:
        raise ValueError("unexpected source scene")
    script = mailbox + b"\n" + scene.replace(old, new).encode("utf-8")
    payload = (b"\x04\x08[" + marshal_int(1) + b"[" + marshal_int(3)
               + b"i" + marshal_int(1) + marshal_string(b"Imago relay")
               + marshal_string(zlib.compress(script, 9)))
    ini = b"[Game]\nLibrary=System\\RGSS301.dll\nScripts=Data\\Scripts.rvdata2\nTitle=Imago Mailbox Probe\nRTP=\n"
    with zipfile.ZipFile(output, "x", zipfile.ZIP_STORED) as archive:
        for name, data in (("Data/Scripts.rvdata2", payload), ("Game.ini", ini)):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    return hashlib.sha256(Path(output).read_bytes()).hexdigest()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    print(build(p.parse_args().output))
