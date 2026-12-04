# Genesis live apartment (schema 21, map9)

## Genesis TV visit cadence

The 1967 TV session starts at 09:00; roughly one canonical minute passes
per 60 seconds of active map play, with no long-gap/menu catch-up. The
resident can consult the mechanical watch; there is no HUD clock.
The visitor begins moving after a short introductory beat, then takes up
to one collision-checked half-metre step per 0.75 active seconds. Door and
water effects still go through canonical actions. The visitor waits 12
canonical minutes before departing unanswered and does not expire a
borrowed jug. Lying recovers fatigue gradually. From a fresh, rested body,
ordinary need thoughts reach threshold on the scale of hours (thirst
about 4h40, hunger 7h, fatigue about 16h), not during a typical demo visit.
These are game pacing values, not a real physiology model.

The accelerated fixture described below remains the technical baseline
for older map protocols and deterministic projections. Only the paired
Genesis TV map13 uses the realtime cadence.


One deterministic minute kernel advances the canonical clock, expires timed
influences, evolves Life pressure and calls reviewed NPC routines in stable
actor order. Forecast and historical reconstruction invoke the same kernel
in isolated simulation. Life evolution is opt-in per persisted world:
hunger +1 every 10 minutes, thirst +1 every 5, awake fatigue +1 every 3,
lying fatigue -2 per minute. Unknown pressures start at zero. These are demo
parameters, not physiology claims. Player-controlled bodies evolve Life but
never receive autonomous movement. Only existing reviewed routines act;
hunger/thirst consumption is not implemented yet.

Production map9 enables the profile on initial negotiation. The private
host accepts map pulses; at most one minute per two elapsed monotonic
seconds, no catch-up, no tick when client is absent. Map client pulses
roughly every 30 frames when idle, including idle walking intervals; no
pulses in contextual menus/dialogue. This deliberately pauses simulation
during reading/decision scenes until concurrent-action revision handling
is designed. Legacy map8 deterministic acceptance remains separate.

Map9 projects clock and the neighbor's actual same-room millimetre position
and posture, hides the event in other rooms, and uses native events with
fractional visual interpolation. Bed/chair/door states remain canonical.
No other-room NPC coordinates or private Mind contents are sent. Physical
movement is accepted by the host, including when the tile mask is too
coarse; only a matching receipt overrides the mask. Existing fixture sprite
catalog remains limited; not a general arbitrary-world asset streaming
system. No clock HUD or complete NPC animation yet.

Tests verify deterministic shared forecast/live evolution, history, stale
and replay rejection, rate-limited pulses and room/posture projection.
Stock donor-backed physical acceptance is still required.

## Physical time instrument and finite supplies (map10)

No HUD clock. A new live demo seeds one actual Wristwatch into the resident's inventory once, using ordinary pickup, and adds a water bottle (3 portions) and food packet (2 portions) in the living room. Read or look at an accessible wristwatch to see HH:MM from canonical simulation time. Items can be dropped/reacquired and project only in the current room. Eat/drink uses ordinary actor authority, reach, free hands and finite portions, applies Life relief and releases temporary need thoughts when recovered. Empty packages remain physical objects. NPCs with active food/water thoughts seek visible same-room supplies, consume through the same resolver or approach one step. No refill, recipes, cross-room resource planning or nutrition model. Walking uses direction/step frames driven by confirmed NPC interpolation. Legacy acceptance remains map8. Physical map10 validation pending.

## Refillable water and resource navigation (schema 23, map11)

A finite dispenser on the landing stores 24 demo water portions. The reusable bottle has capacity 3; Refill requires a reachable source and an accessible bottle, transfers only available units, and retains both objects. No resource creation on reconnect. The neighbor uses authored remembered room facts in Mind rather than global positions of unseen resources, opens/traverses existing doors, seeks visible local food/water, and can collect an empty bottle and seek a remembered dispenser. Route search is bounded and local movement remains greedy; resources moved from remembered locations are not magically discovered. No food regeneration or plumbing simulation. Player and NPC item-use sprites animate only after successful action receipts or current-room routine state; animations are cosmetic, never execute consumption again. No HUD. Legacy map10 remains compatible; physical map11 acceptance pending.

## Memories (map12)

Copa inner menu adds Memories, an inventory-like paginated view of the controlled Mind's existing stack, top first. Twelve subjects per page, stable subject identities behind opaque revision-bound selections, no other Mind or forgotten Time events. X previews known facts without mutation; Y/B evokes the subject through the canonical mind.think operation, moves it to the top without duplication, and records the event in Time. B/Y after reading returns to the first page; A exits. No new schema or omniscient HUD. Temporary thoughts appear while present; expired thoughts disappear. Existing map11 and older clients unchanged. No spellcasting access yet.
