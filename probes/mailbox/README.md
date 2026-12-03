# P0 live mailbox probe

This is an original, asset-free RPG Maker VX Ace / RGSS3 feasibility fixture, not the semantic engine. No RTP, generated code execution, network listener, API credentials, or existing game modification. The private single-writer mailbox uses a deliberately small ASCII protocol rather than requiring a JSON gem on the guest. It tests guest filesystem visibility, not production authentication.

## Host validation

From repository root:

```sh
python3 -m unittest discover -s probes/mailbox -v
python3 probes/mailbox/probe.py build /tmp/Imago-Mailbox-Probe.mkxpz
```

Python 3.11+ and Ruby (host interpreter) are needed for tests. Build uses only Python stdlib; fixed ZIP timestamps and original source. The fixture contains Game.ini and Ruby Marshal/Zlib Scripts.rvdata2. No overwrite of existing archive. The tests decode the actual archive via Ruby and keep a single Ruby process alive for host writes, ack, malformed/gap/stale/conflicting/duplicate records. Host Ruby is **not** the WASI RGSS guest.

## Controlled runtime acceptance (not yet run)

Use a separate private test instance/library entry, existing reviewed content-only import mechanism if available, or a host mkxp-z instance; do not modify a running game archive or existing TV app. Preserve existing app/rollback. No system changes or interruption without an agreed testing window. Establish the actual guest cwd/VFS mapping and a fresh private mailbox directory for this instance; the pinned libretro guest uses /Save/ImagoMailbox when /Save exists, otherwise a relative ImagoMailbox on a standalone runtime. The core maps /Save to the frontend's save directory plus mkxp-z/Saves/<punycode game title>; confirm the actual effective directory from runtime logs. Never guess a live host path or write into other games' saves. If no supported path is exposed, record BLOCKED and inspect the pinned VFS; do not bypass the jail.

Once mapping is confirmed, launch fixture and capture initial brown closed door, revision 0, ready ack. From the host, substituting the **verified** mailbox path:

```sh
python3 probes/mailbox/probe.py publish "$MAILBOX" 1 open
python3 probes/mailbox/probe.py await "$MAILBOX" 1 open applied
python3 probes/mailbox/probe.py publish "$MAILBOX" 2 closed
python3 probes/mailbox/probe.py await "$MAILBOX" 2 closed applied
```

Wait for ack before next publish. Expect green open door at rev 1 then brown closed at rev 2, without relaunching; record screenshots and exact artifact SHA. Ack should read IMAGO1 1 open applied then IMAGO1 2 closed applied. Validate gap/stale/conflict/malformed input leaves displayed door and revision unchanged. Poll every 15 frames; ack is written directly and closed; the host requires the entire expected newline-terminated record, rejects partial or mismatched bytes, and times out. The pinned WASI guest implements rename by copy/delete, so guest atomic rename is not guaranteed. Errors are shown by class name. A repeated identical record leaves prior acknowledgement unchanged; a duplicate observed after a different record is explicitly reported. This is a state projection test, not collision or full dynamic map generation. B exits. No persistence yet: a fresh launch needs a new clean mailbox; don't reuse records across launches. Production protocol needs session identity, durable world revision and recovery, transport authentication, size/timeout controls and safe resync. If host can write but guest cannot see or ack, report exact failure and retain the native runtime baseline. TV acceptance remains pending until actually observed.

## Isolated actual-core host test

With a compatible native Linux build of the pinned libretro core and RetroArch available, run from an existing graphical session or Xvfb:

```sh
python3 probes/mailbox/run_libretro.py --frontend /path/to/retroarch --core /path/to/mkxp-z_libretro.so --output /path/to/new-evidence-directory
```

The runner builds the fixture, creates separate save/system/config directories, launches the provided frontend with explicit config and captures logs. It checks ready, open, closed, invalid, stale, conflicting and gap acknowledgements in a single process; records a JSON receipt and terminates only its own child. No host game saves, TV apps or settings are used. This proves actual guest I/O if successful, not physical TV rendering or full gameplay persistence. An isolated CI workflow builds the pinned host core; the existing TV ARM32 artifacts cannot be executed directly on the ARM64 gway-001 host without a compatible userspace.
