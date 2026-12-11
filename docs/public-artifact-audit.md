# Public binary artifact publication hold (#38)

Snapshot: 2026-12-10, main 786bdce38fea3b1263b2690ae0cf9328d34b7c67.
GitHub artifact inventory returned 281 retained artifacts at 117 distinct
workflow head revisions. Metadata inventory, not a per-byte historical audit.

| Artifact type | Count | Sample artifact ID | Sample contents |
| --- | ---: | ---: | --- |
| Native runtime (recipe fa689fd…) | 90 | 16467281017 | core, checksums, build identity |
| Native manifestation evidence | 79 | 16467016886 | generated screenshots, receipts, logs |
| Genesis TV launcher | 37 | 16467491117 | launcher, awake library, Mongoose notice, checksums |
| Mailbox probe | 19 | 15676110054 | generated mkxpz, checksums |
| Libretro guest evidence | 16 | 15676485272 | receipt, log |
| webOS probe launcher | 16 | 15675990326 | launcher, checksums |
| webOS relay inputs | 14 | 15676035458 | launcher, generated mkxpz, checksums |
| webOS outbound inputs | 10 | 15676110559 | two launchers, generated mkxpz, Mongoose notice, checksums |

Downloaded one representative ZIP of each class and enumerated entries.
No complete corresponding-source bundle appeared in the compiled core or
Mongoose launcher samples. The observed build recipes identify upstream
commits and toolchain hashes but are not proof of complete corresponding
source or notices for the exact linked binaries. A generated mkxpz filename
is not proof of absence of donor content; further content/provenance review
is required. This does not certify historic artifacts.

## Immediate containment

- Current public workflows compile and test but do not upload dist binaries
  or generated packages. They print checksums instead.
- P1 builds/renders in one job, using existing exact cache restores only.
  On cache miss it builds in an Ubuntu 24.04 container using the original
  pinned recipe and verifies on the newer OpenGL-capable host. No new
  compiled-core artifact or binary cache is saved.
- P0's WASI cache is restore-only. Existing public caches and artifacts are
  retained pending review, not deleted or assumed private.
- Synthetic native evidence uploads remain limited to the existing
  explicit paths. They are public, not private. No private donor workflow
  or generated donor package is authorized here.
- Do not rerun historical workflow revisions or dispatch old branches
  that still upload binaries. Maintainers must bring active branches
  forward to the hold before running native jobs.

## Before lifting the hold

Produce an exact build/linked component inventory, upstream source and
recursive submodule identities, all required license texts and complete
corresponding source with build instructions. Establish access and retention
appropriate to the actual distribution method; review mixed-license
boundaries and donor exclusion. Review historical artifacts and caches
individually and determine remediation with the maintainer. No new
binary distribution is authorized by this document.


## Verified containment acceptance (2026-12-11 UTC)

At revision `1fff8df815326d2267689e4dbbc8bfd8558f0778` all nine
ordinary PR workflows passed. The explicit cache-bypass run
[48677229178](https://github.com/arthexis/imago-engine/actions/runs/48677229178)
also passed: both restores skipped, actual pinned WASI/native build succeeded,
and semantic manifestation, WSS recovery and contextual RGSS checks passed.
The run published only the synthetic evidence artifact
`16471927621`; ordinary native run 48679666551 and P0 guest run
48679666441 likewise published only their evidence artifact classes.
No core, launcher, generated game package or new compiled cache was
published by the reviewed workflows. This is a containment result,
not clearance to resume binary distribution.

## Historical source and archive lineage

For the original 281-artifact inventory:

- 43/43 generated game packages matched the exact historical source
  scripts, the two-entry archive allowlist and Game.ini, and their
  recorded package SHA-256. No donor content was found in those packages.
- 77/77 launcher artifact source identities were mapped to their
  historical workflow and C source blobs across 17 distinct groups.
  This is source-path lineage, not byte verification of every launcher.
- 90/90 core records identify the same pinned build recipe. GitHub's
  archive digests partition them into six groups. Four verified groups
  cover 85 IDs; each representative archive matched its API digest,
  internal checksums, three-entry allowlist, upstream and recipe
  identity, and ELF inspection. The two remaining groups were not
  accepted at this checkpoint.
- Historical source and build-log evidence includes runs 47043534522
  (WASI stage restored, host built) and 47053333517 (WASI and host
  built). Both logs were retained locally. A later successful cold
  build does not reconstruct unknown historical tag or cache inputs.

Audit ledger SHA-256 values (private operator workspace):
- initial inventory: `85aaab58046d5191e024e7c6a5ef1367ac27cfaf990084d708ce7253d3d89362`
- 43-package provenance: `681d6d06624fdfb235a226b6cbc0b3d1ea0009423a7555f7f18996b32380c741`
- 77-launcher source identities: `b66e372d21c0acc698e46275d223aac52987334c6824be7041a1204be4401e61`

### Linked-source inventory and limitations

The pinned upstream source archive was fetched and retained locally
(SHA-256 `3f75da1e9b0260c1dcea2e1d972798d00f8302855eb265397e1fc59bc97b77b8`).
All 36 Meson wrap declarations were inventoried, including source
locations, versions, commit references, source hashes and patch rules
(manifest SHA-256 `6e8ef7aad1500b06f5c1e7c1874a44ae2e6a8f54cfd4e0fd0e5b93c3dc4ff4aa`).
See the pinned [host build](https://github.com/mkxp-z/mkxp-z/blob/ef4d336850bf749b531386522109a165c002354b/src/meson.build),
[wrap files](https://github.com/mkxp-z/mkxp-z/tree/ef4d336850bf749b531386522109a165c002354b/subprojects),
[WASI Makefile](https://github.com/mkxp-z/mkxp-z/blob/ef4d336850bf749b531386522109a165c002354b/libretro/Makefile)
and [embedded asset recipe](https://github.com/mkxp-z/mkxp-z/blob/ef4d336850bf749b531386522109a165c002354b/assets/meson.build).

The completed cold log (SHA-256
`9750e013e6eaf7c67a53e4fd47f71ec57d0dd044d337d4c497fd27b7e2deed59`)
confirms GCC 13.3.0 Ubuntu package 13.3.0-6ubuntu2~24.04.1,
libretro mode, save-state support and static libstdc++. Its completed
subprojects include libretro-common, uchardet, libiconv, libidn, Boost
components, zlib, physfs, OpenAL Soft/fmt, FluidSynth, Ogg, Vorbis, FLAC,
Opus, mpg123, libsndfile, pixman-region, stb, OpenGL/EGL registries,
FreeType, Theora, priority-deque, theoraplay and PicoSHA2. The WASI
build also uses patched Ruby 3.3.10, WABT 1.0.37, libyaml 0.2.5,
zlib 1.3.1, PicoSHA2 and Boost 1.90.0, and downloaded Ruby bundled gems.
These are observed build inputs, not a claim that every downloaded
file is linked or shipped.

The verified historical ELF samples list only libm.so.6,
libgcc_s.so.1, libc.so.6 and ld-linux-x86-64.so.2 as DT_NEEDED.
That list does not identify statically linked dependencies or
embedded guest libraries, fonts, controller database and icon.
The libretro branch is distinct from the standalone OpenSSL branch;
lack of a DT_NEEDED libssl entry alone does not exclude static SSL.
Keep mkxp-z GPL-2.0-or-later and assess the exact resulting license,
including any GPLv3-only requirements, LGPL static-link/relink
obligations, compiler runtime exceptions, embedded assets and
third-party notices.

Remaining acceptance for corresponding-source distribution:
- verify the remaining archive groups and individual historical
  launcher/evidence contents;
- recover historical resolved tag commits, cached guest inputs,
  applied patches and generated-source build steps, and actual linked
  components; classify unavailable or uncertain inputs explicitly;
- preserve the complete applicable source and notices and verify
  source access for recipients for the applicable distribution period;
- review exact historical binary rights, including embedded assets,
  static-library obligations and mixed-license boundaries;
- do not treat a locally preserved upstream tarball, current tag
  lookup, or successful cold build as a complete historical
  corresponding-source delivery mechanism.

The original PolyForm LICENSE, NOTICE and four GPL-2.0-only launcher
exceptions remain unchanged. No donor, deployment or historic artifact
removal is authorized.
