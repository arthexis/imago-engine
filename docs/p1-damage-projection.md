# First material manifestation
The controlled-language command `crack door` supports an intact oak-door.v1 instance with a reviewed material and condition. Cracking is a direct Fraying/Matter operation on matter.condition, not inferred from an arbitrary integrity scalar. It does not unlock, break hinges, set a numeric fracture threshold or open passage. Unknown and unsupported patterns produce capability gaps. Existing worlds without the new condition field remain readable; no historical rewrite, use a new fixture for this increment.

Original deterministic 32x32 RGBA PNGs for intact/cracked doors are authored in code and indexed in the Supernal Library by immutable archetype, visible signature, role and style. Only these exact reviewed fixture bytes and provenance are accepted. This is a conservative first asset validator, not arbitrary image generation or asset promotion. Both variants are staged by seed --library; preview is read-only with respect to library assets. Repeated manifestations reuse the same content hash.

    python3 -m imago_engine --world damage.db seed --library library.db
    python3 -m imago_engine --world damage.db preview "crack door" --library library.db
    python3 -m imago_engine --world damage.db cast PREVIEW_ID --library library.db
    python3 -m imago_engine --world damage.db projections

The committed cast includes a pending projection outbox record and exact asset bytes in the same world transaction, so later library loss cannot prevent dispatch and a failed stage rolls back the cast. Bytes are copied for this small prototype; production needs bounded content-addressed retention. No renderer, transport or applied acknowledgement yet. Do not claim the TV has changed. The first adapter should consume typed projection deltas and return a verified revision/hash receipt; the unresolved P0 final cast is not replayed. No game deployment, generated arbitrary code, dice or remote auth.
