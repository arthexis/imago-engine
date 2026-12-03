# P0 outbound TLS relay

The inbound native loopback experiment is blocked on the physical target. This alternative uses a **TV-initiated** TLS WebSocket to a dedicated bounded broker on 001, borrowing the proven pinned Mongoose 7.23 TLS implementation from the existing AEon voice experiment, without reusing voice credentials or modifying the core.

The TV generates a fresh **public** 128-bit session identifier, displayed in the diagnostic game using the already tested relay fixture. It is not a credential. The local operator must compare the identifier with the physically observed TV display and explicitly approve that exact pending connection. Never approve based only on a network-provided identifier. The broker accepts a single pending/approved client from the explicit configured peer and a fixed /imago/p0 route. TLS validates the configured trust anchor and server hostname. The operator interface is a private owner-only Unix socket, not a TCP endpoint. No persistent player credential, automated secret extraction, microphone, public endpoint, or generated code. Approval is scoped to one connection and expires; no reconnect or replay against a new session without new approval. This is lab enrollment, not production device identity or player awakening.

On the host, install the pinned websockets dependency in an isolated environment (CI uses websockets==15.0.1). Create a fresh private directory and a short-lived reviewed TLS certificate with an appropriate SAN, private key retained only by 001; package only the public certificate/trust anchor, endpoint and expected name as relay.ca.pem, relay.url and relay.name in a **separate** diagnostic app. Never ship server key or a credential. Do not reuse other app data roots. Reuse verified pinned ARM32 runtime and original fixture, preserve licenses and source availability. Validate package provenance and target IP/route before use.

Local-only by default:

```sh
python3 probes/outbound/broker.py --directory /path/to/private-run serve --cert /path/to/cert --key /path/to/key
python3 probes/outbound/broker.py --directory /path/to/private-run status
python3 probes/outbound/broker.py --directory /path/to/private-run approve <public-session-id-observed-on-TV>
python3 probes/outbound/broker.py --directory /path/to/private-run cast <session-id> 0 open
python3 probes/outbound/broker.py --directory /path/to/private-run cast <session-id> 1 closed
```

A physical test requires an explicit private IPv4 bind and exact TV peer via --allow-lan --bind <001-LAN-IP> --peer <TV-LAN-IP>. Use an approved short test window, verify address and exposure, no firewall or public gateway changes. Default lease 300s, pending approval 120s, bounded process duration max 600s; no listener on the TV. The broker only reports applied after a matching session/revision/door acknowledgement from the native parent, which verifies the RGSS mailbox. Unknown outcomes terminate the session; never automatically recast. Session ID not a secret; operator approval is the authority. Future production design needs authenticated device enrollment, durable world/session revision, reconciliation and scoped GWay MCP. Current P0 is an ephemeral command-only fixture, not production semantic casting or persistence.

Host integration tests exercise native C transport, actual Ruby mailbox, TLS certificate hostname validation, explicit approval, stale revision, reconnect/replay rejection and Unix socket. ARM32 CI verifies compilation; physical native network access, certificate verification on target, manual pairing and visual remote casting remain acceptance gates.
