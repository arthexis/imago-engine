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
