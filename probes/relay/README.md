# P0 remote diagnostic relay

This is a bounded feasibility probe, not the production transport or a general-purpose MCP endpoint. A new app instance owns one fresh mailbox, a native parent and one RGSS guest. The native parent binds only IPv4 loopback port 37843. No external listener, public endpoint, persistent credential, raw command execution or filesystem path accepted. It creates a random 128-bit per-launch key from /dev/urandom, rendered in the diagnostic game's screen; never logs the key or embeds it in the IPK. Key expires when the app exits or after a five-minute lease; eight failed auth attempts stop the session. Keep screenshot/key private; delete temporary key files after use. Fresh private save root .imago-p0-relay. Existing player and P0 scripted app remain unchanged. No full save/persistence contract yet.

## Scope and transport

Use the already authorized Developer Mode SSH forwarding path from 001, binding the local tunnel explicitly to loopback. Verify forward implementation and target loopback reachability before using it; do not expose port to LAN, open firewall, bypass jail or assume the app network namespace is shared. If forwarding cannot reach app loopback, mark BLOCKED and evaluate a separately approved outbound pinned-TLS relay following gway-webos-tv #56 transport patterns (not voice credentials or service). Existing authenticated tunnel protects traffic in transit, random capability restricts local access; it is only a lab transport, not suitable for player enrollment. No persistent service, no automatic reconnection after uncertain cast.

One strict ASCII request per connection: IMAGO1 <32-hex-key> STATUS or IMAGO1 <key> CAST <expected-revision> <open|closed> followed by newline. Status is read-only. Cast compare-and-set increments revision only after exact guest ack; stale revision rejected; timeout/publish failure ends session rather than falsely report success. No generated code, no arbitrary operation, no role promotion. Guest ack is not same as screenshot, verify visible manifestation separately. After connection loss query STATUS before retry if session still alive; don't replay against fresh session.

## Validation

```sh
python3 -m unittest discover -s probes/relay -v
python3 probes/relay/build_fixture.py /tmp/Imago-Relay-Probe.mkxpz
```

Host tests use the real Ruby mailbox and native C relay, not the real WASI guest or TV. ARM CI builds launcher and fixture and checks script syntax. Stage as distinct diagnostic app com.arthexis.imago.p0relay with pinned accepted 0.2.4 frontend/core/libs, preserve original licenses, verify exact artifact digests; update assembler allowlist explicitly. Physical test: launch, observe private session key, use existing loopback SSH tunnel, run client status and two independent casts while TV remains running. CLI reads key by terminal prompt or private file, not argv:

```sh
python3 probes/relay/cli.py status
python3 probes/relay/cli.py cast 0 open
python3 probes/relay/cli.py cast 1 closed
```

MCP later calls the same command API with server-owned session context and explicit authority; this prototype intentionally does not register a permanent tool or imply natural-language casting. The current CLI is a narrow typed command, not the P1 semantic engine. Reconcile user-facing results, verify no reload and reject stale/unauthorized requests; test lease cleanup. Keep lab package private. Developer Mode access and existing TV authorization do not authorize public routes/new persistent credentials.
