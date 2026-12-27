"""Public artistic soundtrack projection of reviewed Spirit resonance qualities.

No Spirit Sight, Essence, magic authorization or hidden resonance disclosure.
A track is an asset identity, not the resonance itself.
"""
from .geometry import Geometry
from .ontology import Invalid

VERSION = "soundscape.v1"
TRACKS = {"restful": "restful", "domestic": "domestic", "transit": "transit", "home": "apartment"}
ACTION_CUES = {
    "open": "door_open", "close": "door_close", "traverse": "transition",
    "take": "pickup", "drop_auto": "place", "drop_held": "place", "place_book": "place", "read": "paper", "eat": "fabric", "drink": "fabric", "refill": "fabric", "pour_glass": "fabric",
    "talk": "talk", "operate": "computer", "sit": "fabric",
    "lie": "fabric", "stand": "fabric", "crouch": "fabric",
    "move": "step", "slide": "step", "look": "look", "under": "look", "menu": "menu",
    "visit_invite": "talk", "visit_fetch": "talk", "visit_refuse": "talk", "visit_return": "talk", "visit_dismiss": "talk",
    "memory_peek": "look", "memory_recall": "menu",
    "dialogue_next": "none", "dialogue_observe": "look",
    "dialogue_thread": "menu", "dialogue_interrupt": "none",
}
UI_CUES = ("cursor", "confirm", "cancel", "error")
CUES = frozenset(ACTION_CUES.values()) | frozenset(UI_CUES) | {"none","knock"}

def resolve(world, frame, *, listener_mm=None):
    """Resolve the ordinary physical mix. Only trusted adapters supply position."""
    Geometry(world).frame(frame)
    field = world.entity(frame)["aspects"]["spirit"]["properties"].get("resonance", {})
    quality = field.get("value") if field.get("state") == "known" else None
    if isinstance(quality, dict):
        quality = _public_quality(quality, listener_mm)
    return {"version": VERSION, "track": TRACKS.get(quality, "silence")}


def _public_quality(field, listener_mm):
    base = field["public_base"]
    if listener_mm is None:
        return base
    x, y, _ = listener_mm
    scores = {}
    for zone in field["zones"]:
        if zone["visibility"] != "public" or zone["plane"] != "physical":
            continue
        quality = zone["quality"]
        left, top, right, bottom = zone["rect_mm"]
        if quality in TRACKS and left <= x < right and top <= y < bottom:
            scores[quality] = scores.get(quality, 0) + zone["strength"]
    # A half-strength base wins ties. Equal overlays use stable semantic IDs.
    scores[base] = scores.get(base, 0) + 500
    return min(scores, key=lambda q: (-scores[q], q != base, q))


def cue(verb, kind, *, failed=False):
    if failed or kind == "error":
        return "error"
    if kind == "map" and verb == "sync":
        return "none"
    return ACTION_CUES.get(verb, "none")
