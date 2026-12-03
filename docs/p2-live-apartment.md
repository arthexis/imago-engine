# Genesis live apartment (schema 21, map9)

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
