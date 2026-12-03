# P2 support surfaces — first increment

A furniture item has a stable semantic identity and a reviewed horizontal
surface profile (`tabletop`, `seat`, or `bed`). Geometry supplies the height,
footprint and orientation. Schema 11 preserves existing worlds without
inventing furniture affordances; the new Genesis fixture explicitly registers
its table and bed. Seat and bed profiles are metadata, not yet body postures.

A trusted ordinary adapter may submit
`{"action":"place_on","target":"book","support":"table"}` for a carried item.
The first version uses one deterministic centered placement; it verifies
same-frame visibility and reach, contact, horizontal footprint, frame bounds,
solid collisions and overlapping objects including non-solid objects.
Placement and removal from inventory are atomic and ledgered, with a durable
support identity. Taking the object again removes that identity. Loaded
furniture and supported items cannot be moved by generic authoring placement
until a reviewed transfer exists. No free-form movement, gravity, stacking,
load capacity, or arbitrary surface orientation is simulated.

The contextual carried-item menu offers the parameterized command only if a
usable local tabletop exists. The fixed stock map protocol cannot project a
relocated book, so do not expose this action in that native bridge until
dynamic item projection and target selection are implemented. Existing TV
controls and fixed floor book acceptance are unchanged.

Next: generalized item location projection and target chooser; then authored
seating/lying anchors, body posture and reach, stand-up collision checks,
under-furniture perception, and posture-dependent sprites. Actual webOS
acceptance is a separate gate. No deployment or merge in this increment.
