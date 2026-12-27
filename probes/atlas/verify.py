"""Black-box smoke test. No Imago or Blood imports in the oracle."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image


def run(binary, source, keys="", reject=False, pointer=()):
    result = subprocess.run([binary, source, "--capture", keys, *map(str, pointer)], capture_output=True, timeout=10,
                            env=dict(os.environ, SDL_VIDEODRIVER="dummy"))
    if reject:
        assert result.returncode in (1, 2) and not result.stdout
        return
    assert result.returncode == 0, result.stderr
    frame = Image.open(io.BytesIO(result.stdout)).convert("RGB")
    assert frame.size == (1140, 820)
    return frame


def main(binary, source):
    original = source.read_bytes()
    trace = json.loads(original)
    first, knock, opened = trace["frames"]
    assert [f["revision"] for f in trace["frames"]] == [3, 10, 12]
    assert first["phase"] == "approaching" and knock["phase"] == "knocking"
    assert opened["minute"] == 541 and opened["omitted"] == "stairs.lower"

    def item(frame, key):
        return next(i for i in frame["items"] if i["id"] == key)

    assert item(first, "door.bedroom")["bounds"]["x"] == 3800
    assert not item(opened, "door.bedroom")["boxes"]
    assert len(item(first, "table")["boxes"]) == 5
    assert item(first, "neighbor.body")["bounds"] != item(knock, "neighbor.body")["bounds"]
    assert item(first, "sleeper.body")["bounds"]["y"] == 12000
    assert item(knock, "door.bedroom.source")["bounds"]["x"] == 3000

    initial = run(binary, source)
    final = run(binary, source, "]]")
    # 38 pixels/metre, plan origin (132, 72). Test the scene, not the captions.
    assert initial.getpixel((280, 548)) == (241, 132, 100)
    assert final.getpixel((280, 548)) == (96, 216, 171)
    assert initial.getpixel((180, 540)) == final.getpixel((256, 540)) == (244, 202, 116)
    assert initial.tobytes() == run(binary, source, "]][[").tobytes()
    for keys in ["g", "p", "c", "+", "a", "\t"]:
        assert initial.tobytes() != run(binary, source, keys).tobytes()
    # Select the door with and without the ceiling overlay. Identity must
    # survive replay, while the state and collision count must change.
    panel = (730, 185, 1130, 600)
    door = run(binary, source, "@", pointer=(280, 548))
    ceiling = run(binary, source, "c@", pointer=(280, 548))
    assert door.crop(panel).tobytes() == ceiling.crop(panel).tobytes()
    changed = run(binary, source, "@]]", pointer=(280, 548))
    for region, same in [((748, 190, 1120, 260), True), ((748, 390, 1120, 425), False),
                         ((748, 484, 1120, 515), False)]:
        assert (door.crop(region).tobytes() == changed.crop(region).tobytes()) == same
    assert door.crop(panel).tobytes() != initial.crop(panel).tobytes()
    assert run(binary, source, "p").getpixel((280, 548)) == (16, 30, 40)
    assert source.read_bytes() == original
    with TemporaryDirectory() as folder:
        bad = Path(folder) / "bad"
        for data in [b"{", b"{}", original.replace(b"author.mm.v1", b"author.mm.v9"),
                     original.replace(b'"w":200', b'"w":-200'), b"x" * 2097153]:
            assert data != original
            bad.write_bytes(data)
            run(binary, bad, reject=True)
    print("RGB", hashlib.sha256(initial.tobytes()).hexdigest())


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
