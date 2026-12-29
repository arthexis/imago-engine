# Private Linux builds and recovery (#41)

Use Python 3.11+, Git and the prerequisites in the matching Actions workflow.
Run from the repository root, with a new output directory in a trusted private
parent outside scratch. Never point output at an active runtime. All results
are local and may include working edits. Never upload them.

| Target for python3 builds/build.py | Recipe and checks |
| --- | --- |
| native | P0 libretro and P1 native, Ubuntu 24.04 x86_64, recursive engine checkout under engine/ at ef4d336850bf749b531386522109a165c002354b. WASI SDK 30, Binaryen 126, make, Meson, Ninja, ELF, identity and ldd. Guest and graphics tests consume the sealed core separately. |
| session | P1 transport and native, host Mongoose client. build_session_client.sh NEW delegates here. |
| probe, relay | P0 webOS and scoped relay, aarch64 Linux host to webOS ARM32. SDK and compiler flags in builds/sdk.sh and the target script. |
| outbound, genesis | P0 outbound and P2 lab, native transport tests then the same cross compiler. |
| ipk | Private P0 only. assemble.py is the low-level directory exporter. Its standalone output remains caller-owned. Use the wrapper for temporary assembly and inspection. |

Example commands, with private inputs supplied locally only

```sh
python3 builds/build.py probe --output /private/new-launcher
python3 builds/build.py verify --output /private/new-launcher
python3 builds/build.py ipk --output /private/new-package \
  --base "$ACCEPTED_IPK" --launcher "$LAUNCHER" --launcher-sha "$VERIFIED_SHA" \
  --fixture "$VERIFIED_FIXTURE" --source-evidence "$PRIVATE_SOURCE_BUNDLE"
```

Use an installed ares-package supporting --no-minify. Keep the original base,
fixture, matching launcher result, reviewed corresponding-source and license
bundle, original compute receipts and rollback separately. The evidence file
is opaque. The operator must establish its completeness and provenance.
Packaging validates the accepted base, launcher, fixture, frontend and core,
then compares the packaged application against the staged file hashes including
licenses. Unknown layouts fail closed. There is no installation or distribution
step. Historical licensing work in #38 remains open.

The build reads tracked working files under the listed source roots, including
uncommitted edits. Stage new source paths in the Git index before building.
Untracked files and the original checkout are never cleaned. sources.tar.gz holds
the actual tracked inputs, recipes, workflows, notices and licenses. Native
builds keep upstream dependency sources at their resolved commits in
dependencies.tar.gz alongside the engine recipes and patches. Retain the distribution toolchain and system package
records for any release review. The receipt identifies build checks only.
Keep later acceptance receipts independently. Compare the printed receipt
digest with an independently retained copy. Verification detects changes,
not simultaneous substitution of the result and trusted digest.

## Lifetime and GWay Box

- Only /tmp/imago-build-UID/ followed by a generated 32-hex job ID is scratch.
  Exclude those owned trees from recovery backups, after confirming no requested
  resume depends on them. Never exclude an entire checkout, engine, dist,
  .native-runtime, private inputs, source bundles, recovery or receipt directories.
- SDK archives are removed after extraction by default. SDK trees, downloads,
  compiler temporaries, venvs, packaging stages and build objects die with the job.
  No routine diagnostic log is retained by the wrapper. Keep the short metrics,
  revision and receipt digest from stdout. CI retains only its existing allowlist.
- Use --keep-on-failure to retain checked download archives for a retry (2 GiB
  allocated limit per job). Repeat the command with --resume ID and a fresh
  output. Recheck every archive and start a new attempt. No partial object or
  package is trusted. Without downloads a retry is cold. No shared writable
  cache. Historical stage and runtime caches lack the new source evidence.
- SIGINT, TERM and HUP stop the child process group. On next invocation,
  abandoned jobs older than 24 hours are eligible only with matching owner,
  directory identity and exclusive lease. Busy jobs, mounts and ambiguous
  trees are skipped. SIGKILL/power loss can leave scratch until then.
- Metrics count allocated file blocks at job boundaries and approximately
  every two seconds during commands. The sampled peak can miss short spikes.
  Result bytes are separate. An interrupted output without a verified receipt
  must be quarantined for review. The runner never deletes output paths.

Run python3 -B -m unittest discover -s builds -v without network or devices.
A local host launcher fixture used about 1.5 MB of staging and left zero
allocated scratch bytes after normal completion, failure and SIGTERM.
This is a small lifecycle measurement, not a capacity estimate for ARM or WASI.

### Native runtime inputs and verification (#38)

Keep the pinned upstream checkout intact. The native snapshot omits
`engine/assets/GMGSx.sf2` before copying and applies `builds/runtime.py`
before creating `sources.tar.gz`. The archive already contains the modified
engine, including the stage-one generator and PhysFS callbacks. Apply the
overlay only once. When updating the pin, review the four input hashes
and refresh the overlay checksums in `probes/projection/runtime-build.sh`.

No SoundFont is selected by default. To supply your own authorized bank,
set `"midiSoundFont": "Audio/custom.sf2"` in the game's `mkxp.json` and
make that file available under the virtual game root. Missing banks have
no bundled fallback. The Linux loader masks the path from FluidSynth's
host loaders. The build checks the final ELF for a bank symbol and RIFF
SoundFont data.

For two independent native builds, compare `ruby_types_sha256` in the
receipts. WABT 1.0.37 already hashes each serialized function signature
in `mkxp-sandbox-ruby_0.c`. The generator matches all 90 declarations by
name and emits those 32-byte constants in sorted order. Verification
regenerates the header before cleanup. This check covers the identifiers
only. Full ELF reproducibility and redistribution clearance remain open.
Historical private IPKs contain prebuilt inputs and are unchanged.

### Comparing native rebuilds

P0 and P1 each run `python3 builds/build.py native --isolated-container --output .native-runtime`
in a fresh Ubuntu 24.04 container with its own private /tmp. This opt-in
uses a fixed job and attempt name so tool paths embedded by Ruby/WASI
are stable. Existing jobs block admission. Resume and keep-on-failure
are unavailable in this mode. Ordinary builds retain random paths.

The recipe fixes the epoch, timezone, locale and Binaryen worker count,
maps compiler paths and rewrites Ruby configuration paths in the embedded
ZIP only. Entries are sorted with fixed dates, modes and no host extras.
Ruby callback names use the return and argument types. A second Ruby
process must reproduce both generated C++ binding files.
Compare the logged SHA-256 values of both ZIPs, WASM Ruby, the function
type header, BUILD-IDENTITY and mkxp-z_libretro.so across independent
runs at the same revision. The receipt and source TAR include job metadata
and are outside the ELF comparison. Publication remains on hold.
