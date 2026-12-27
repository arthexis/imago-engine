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

## Schema 26 · local Spirit zones

Migration from 25 preserves the scalar resonance and adds an empty
spirit_resonance_zone table keyed by Spirit pattern and local zone ID.
Genesis 1967 still shares Home across the domestic interior. Example
operator World.commit operation for a synthetic listening zone

```json
{"op":"spirit.zone.set","frame":"bedroom","id":"desk","source":"fixture.v1",
 "plane":"physical","visibility":"public","quality":"restful",
 "strength":600,"rect_mm":[1000,2000,1500,3000]}
```

Use spirit.zone.remove with frame and id to retire a zone. Up to 32
zones per pattern. The map bridge samples the controlled physical body's
horizontal center in the receipt transaction. Bounds in local mm include
lower edges and exclude upper edges. SQL filters hidden rows before summing
strengths (1–1000) per quality. Mapped qualities compete with the base,
which starts at 500 and wins ties. Other ties use lexical order. These
weights are provisional. Frame-only queries keep the base. Radio and
action effects stay separate. No new default zones, Sight, Essence,
decay, multitrack audio or recordings.

Host tests validate profile resolution, old protocol compatibility, exact
action receipts and generated PCM headers. Ruby doubles validate BGM identity
and one-shot effects. Actual stock playback and physical audio acceptance
remain separate gates.

The original-asset RGSS guest fixture now calls the actual Audio API for
initial playback, an effect without restarting music, a track change and stop
before the existing contextual window checks. This exercises decoding/API
compatibility with the frontend muted; it does not prove audible output.
