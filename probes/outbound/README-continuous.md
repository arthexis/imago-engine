# Continuous channel lab acceptance

This adds an independent native launcher and broker; the accepted single-session P0 diagnostic stays available. Build with p0-outbound.yml, which runs the original tests plus the native reconnect test. The new artifact is continuous-launcher, using the same original RGSS fixture and pinned Mongoose dependency.

- Same game child remains alive offline, even if TLS is unavailable; reconnect with bounded exponential backoff and liveness timeout. Native parent reconciles a pending guest operation before reconnecting. Unknown guest outcome freezes further casts instead of killing gameplay or guessing.
- One explicit enrollment of a public launch identifier displayed by the game, verified against the pending broker connection. The native parent additionally generates a random, undisplayed launch proof in memory and transmits it only inside verified TLS; broker persists only its hash, atomically with enrollment. Reconnect of the same running process requires the proof. No persistent device enrollment, no secret in the package or CLI. A new process is a different launch and cannot inherit authority.
- Broker uses private SQLite journal and Unix socket, with single-process lock. Session generation fences old sockets. Request identity and exact revision/door receipt reconcile a lost acknowledgement after connection loss or broker restart. No blind recast: explicit retry only if the journal verifies the guest remains at base. This is a live-process recovery model, not crash-safe game-save persistence or production canonical world state.
- Existing endpoint certificate and hostname validation retained. For lab testing use a separate package with a new app ID, the public certificate, relay.name and relay.url ending in /imago/continuous, and the existing reviewed private LAN binding. No new route, firewall exception or production bridge credential. Never reuse the old ephemeral lab socket or existing world journal for a fresh launch without reviewed resync. Stop temporary service after acceptance.

Run from private directory, using the pinned Python environment from P0:

    python continuous_broker.py --directory PRIVATE serve --bind APPROVED_LAN_IP --peer TV_IP --allow-lan --port APPROVED_PORT --cert CERT --key KEY --duration 3600
    python continuous_broker.py --directory PRIVATE status
    python continuous_broker.py --directory PRIVATE approve DISPLAYED_LAUNCH_ID
    python continuous_broker.py --directory PRIVATE cast LAUNCH_ID 0 open UNIQUE_32_HEX_REQUEST
    python continuous_broker.py --directory PRIVATE disconnect LAUNCH_ID
    python continuous_broker.py --directory PRIVATE status

Operator disconnect deliberately closes only the socket, not the TV game. Reconcile before casting again. Restart broker using the same private state directory, certificate and port. Explicit retry uses the same request ID and projection, never new semantics. Native guest pending timeout blocks reconnect until explicit recovery design; full durable snapshot/resync remains open. Broker shutdown removes its operator socket. Native game is not limited by broker duration, so close the diagnostic explicitly after testing.

Host acceptance asserts one child PID across forced disconnection, delayed Ruby mailbox acknowledgement, reconnect and broker restart, rejects a spoofed public launch identity and repeats a request without mutation. Physical acceptance remains distinct: verify a separate TV app, capture revisions before/after disconnect and broker restart, preserve the running game for at least 30 minutes, test failure states and clean up. The long-lived Watchtower route and scoped device enrollment remain later reviewed integration, not enabled by this code.
