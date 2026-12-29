# P0-A3 / P0-B2 checkpoint

Refs #35. Run the existing private stock fixture with
`python probes/genesis/run_stock.py --project PRIVATE_DONOR --frontend RETROARCH --core PINNED_CORE --output NEW_PRIVATE_DIR --period`.
The period option builds a disposable map13 package with the original adapter,
logical input shim, fixed host clock and no TV pairing. It never loads a live
world or a reference trace as commands. The scenario checks inner menu without
movement, opens the bedroom door, gates the exact portal movement request until
a second direction is sampled after neutral, checks two canonical moves, then
sits and stands with the Dagger edge. Schema 4 separates input and release
observations, pending state, transfer and grip. A guest receipt observation
is not an assertion of visual application. Screenshot digest and before/after
semantic checkpoint observations bound the capture; they are not exact GPU
frame synchronization.

The host-only map13 ledger test checks setup identities, a no-op pulse,
door and movement transactions, rejected movement and chair sit/stand.
Adapter-double face/D-pad tests remain separate from physical acceptance.
The actual protected stock run is pending; public native CI is not stock
donor acceptance. Fixed clock and logical input are not Bluetooth coverage.
Do not upload the generated donor package or donor scripts to the public repo.

Local MCP inspection:
`python -m imago_engine.workbench_mcp --world EXISTING_PRIVATE_DB`.
The stdio server exposes only workbench_inspect, calling the same bounded
read-only function as workbench_cli. Path is operator-configured, not
caller-provided. No remote registration, browser listener, edit capability
or deployment. Test coverage checks output parity and path/argument fencing.


## P0-B3 local browser candidate

Run `python -m imago_engine.workbench_browser --world EXISTING_PRIVATE_DB`.
The operator starts a loopback-only HTTP listener (ephemeral port by default),
opens the printed URL and pastes the per-process random token into the page.
Only the existing read-only inspection function is exposed, using bounded
pagination identical to CLI/MCP. No world path or SQL is accepted from the
browser. Authentication uses a bearer header, never a URL or persistent
browser storage; do not share the terminal output or enable proxy forwarding.
Host and Origin checks reject rebinding and cross-origin requests. Responses
are non-cacheable; there is no public listener, write route or provider
registration. Stop with Ctrl-C. This is an operator-local session, not a
multi-user authorization system, and SQLite may maintain WAL shared-memory
sidecars. Use disposable fixtures for acceptance. Physical/stock native
acceptance and richer entity/geometry/clock/asset inspection remain pending.

## P0-B4 inspection views

All three interfaces accept `view` (summary, entities, frames, placements,
portals, clock, ledger, assets), bounded `limit`, `offset` for list views,
`after` for ledger/summary, and optional expected world `revision` to reject
stale multi-page reads. Summary's original shape remains unchanged. Geometry
uses canonical integer millimetres. Entity lists expose identity/kind/pattern
and modified revision, not raw aspect payloads. Ledger lists operation names,
not raw operations or request identifiers. Clock includes current visit phase
when present. An optional operator-selected existing `--library` enables
asset digest/size/license/provenance metadata, never asset bytes; its snapshot
is independent of the world snapshot (not an atomic cross-database claim).
No arbitrary paths or SQL accepted from callers; no migrations or writes.

## P0-A4 host visit/reconnect and protected route

The deterministic host test runs a fresh map13 bridge twice with an injected
clock, takes the neighbor's jug, restarts the host using the same disposable
SQLite world and a new private mailbox, rejects the prior runtime request,
checks resync without a repeated setup/clock catch-up, fills and returns the
jug, and observes departure. It compares normalized ledger/phase/time traces.
Authoring positioning checkpoints are explicit test-only placement operations;
this does not assert native movement or real guest reconnect.

A private workflow-only acceptance branch was created in the private donor
repository based on the unchanged pinned donor revision. It selects an exact
public engine commit, reuses the retained private native core after checksum
verification, and writes only bounded evidence in the private repository.
The runner failed before executing any steps due to account billing/spending
limits; native stock acceptance remains unverified. No public donor artifact,
runtime binary upload, donor main change, deployment or live TV action.


## P0-B5 / C1 disposable authoring and manifestation candidates

`EditWorkspace` creates a new owner-only directory and canonical SQLite
fixture; it refuses existing paths. Only reviewed object/book/furniture
matter condition/integrity/mass edits are accepted. Preview executes the
actual World.commit on an in-memory backup, returns canonical changes,
and stores a bounded opaque one-use preview. Apply commits through
World.commit with the exact base revision and request identity; stale
or consumed previews reject. Uncertain outcomes can be inspected against
the exact canonical fingerprint; no automatic retry. Preview metadata is
process-local, not a restart-durable authorization journal. No HTTP or MCP
write route, arbitrary SQL, existing-world authoring, or provider activation.

Manifestation v1 captures bounded placed-entity geometry and reviewed
matter fields from a read-only SQLite snapshot. Version negotiation,
fresh stream identity, ordered snapshot/delta, exact base/target digests,
full candidate validation and staged atomic in-memory swap are implemented.
A receive acknowledgement is distinct from in-memory application;
neither is a durable native receipt. Discard leaves prior state intact.
Fresh stream snapshot is explicit resync. No asset bytes, executable
payloads, native renderer integration, or persistent delivery journal yet.
The existing reviewed P1 door transport remains unchanged.

Protected native alternative investigation: the donor repository has no
registered self-hosted runners. Existing gway-001 ARM/webOS binaries
cannot substitute for a verified compatible host frontend; no RetroArch,
Ruby or QEMU executables were found on PATH. No infrastructure provision,
billing change, public donor workflow or installation is authorized.


## P0-B6 / C2 durable local receipts

The explicitly created disposable edit workspace now persists preview bodies
and dispatch state in its own canonical world database, in separate Workbench
metadata tables. Reopening requires an existing private owner-only workspace
with the expected schema, seed receipt and marker. An unknown dispatch stays
unknown even if no event is found; exact canonical event fingerprint and
changes reconcile a committed response without a second commit. No remote
write route or automatic resume of an uncertain action.

The derived replica has a separate private SQLite journal. An asset envelope
binds full target entity/role/style references to exact content hashes, sizes,
license/provenance and patterns. Exact library selection is explicit, not a
visual inference. Verify bytes before staging and again before applying;
asset references cannot select files or executable operations. Full desired
bindings replace previous bindings. The staged envelope and received status
survive restart; atomic state, reference digest and application receipt
commit together. Exact receipt lookup is read-only in meaning, and duplicate
application is rejected. A durable derived receipt is explicitly not native
renderer evidence. Bounded asset/receipt budgets fail closed. No asset or
binary publication, and no canonical world mutation by the replica.


## P0-C3 reviewed native sprite evidence

The synthetic real WASI door fixture now stages a canonical placed-entity
snapshot/delta with reviewed asset bytes in a private durable replica. The
exact pending native delivery identity is bound before dispatch. The
existing native guest acknowledgement and actual screenshot pixel checks
remain required. A separate scoped native sprite observation is retained
before reopening the replica and applying its pending derived frame.
Recovery reads exact persisted intent and observation, without replaying
the canonical cast or rendering request. This is evidence for one reviewed
sprite, not native manifestation of all world entities or the private donor.
No database or runtime binaries are added to public artifact uploads.


## P0-B7 revision-fenced browser pagination

The browser now pins the first successful world revision and exposes explicit
next-page and restart controls. Summary/ledger use revision cursors, other
list views use offsets, and clock has no pagination. Stale world revisions
return HTTP 409 instead of a generic 503; invalid inspection parameters
return 400. The browser refuses automatic cursor advancement outside exact
JavaScript integer precision; CLI/MCP remain available for full 64-bit
values. Asset library pages are explicitly independent of the world revision.
No new routes, write capability, credential storage or provider activation.
