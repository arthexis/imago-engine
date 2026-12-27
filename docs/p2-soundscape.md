# P2 soundscape: resonance, music and ordinary effects

The Spirit resonance property is the authored semantic quality of a space.
The soundtrack is a derived, public artistic projection; it is not an audible
Spirit Sight ability. Initially the apartment uses three reviewed qualities:
restful (bedroom), domestic (living room), transit (landing). Unknown or
unmapped qualities are silent. The music identity is selected from a fixed
catalog, never directly from arbitrary property text or file paths.

The opt-in map3 protocol preserves map and map2 clients unchanged. It appends
an allowlisted AUDIO track/cue receipt to responses. A successful action has
its own cue; a rejected action uses error. Replayed mailbox receipts do not
replay audio in the client. A same-track move does not restart BGM. Stock
cursor/confirm/cancel/buzzer sounds are independent UI feedback. Original
short PCM loops and effects are generated deterministically in the package,
not borrowed from the donor. Volumes are initial lab defaults. BGM changes
currently replace the track; crossfades and mixing remain future work.

Further extensions can build on the local field below with stable
IDs, source/provenance, frame/plane, local metric region or tile mask,
quality, fixed-point intensity and explicit visibility. Resolve overlaps
deterministically at the listener position (base room resonance plus local
contributions) and project a bounded mix of approved musical layers,
transitions, filters and positional sound emitters. Same semantic field can
later drive reviewed Spirit, Essence and Loci mechanics, but do not derive
hidden information from ordinary soundtrack. Preserve existing singular
property as base or migrate explicitly. No new Spirit magic permissions,
world ticks, accumulation, or hidden-source music cues in this increment.

Host tests validate profile resolution, old protocol compatibility, exact
action receipts and generated PCM headers. Ruby doubles validate BGM identity
and one-shot effects. Actual stock playback and physical audio acceptance
remain separate gates.

The original-asset RGSS guest fixture now calls the actual Audio API for
initial playback, an effect without restarting music, a track change and stop
before the existing contextual window checks. This exercises decoding/API
compatibility with the frontend muted; it does not prove audible output.

## Local resonance v1 (#9)

The original string remains a public base. Genesis 1967 uses home across
bedroom and living, including study, kitchen and bath. Operators can replace
a frame's known Spirit resonance via the existing audited set operation.
Example value for a synthetic listening zone (coordinates in local mm)

```json
{"version":"resonance.v1","public_base":"home","zones":[
  {"id":"desk","source":"fixture.v1","plane":"physical","visibility":"public",
   "quality":"restful","strength":600,"rect_mm":[1000,2000,1500,3000]}
]}
```

Up to 32 unique zones per frame. Source identifies the authored contribution.
Map audio samples the controlled physical body's horizontal bounds center
in the receipt transaction. Rectangles include lower edges and exclude upper
edges. Discard hidden and unmapped zones before summing integer strengths
(1–1000) by quality. The base starts at 500 and wins ties, then lexical
quality order breaks remaining ties. These weights are provisional artistic
policy. A frame-only query returns the base. Unknown base alone is silent.

The stock channel selects one existing loop and keeps it playing across
identical choices. Radio and action effects are independent. No zones are
added to the default apartment. No spirit perception grants, event decay,
Essence production or new recordings. Future Aeon Score playback could
consume approved cue IDs only. Keep source data inside the engine.
Run python -m unittest discover -s tests -p test_soundscape.py for the
synthetic mailbox walk, persistence and replay.
