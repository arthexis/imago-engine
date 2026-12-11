# Licensing boundaries and dependency audit

Baseline: main `ac5c38abac37d020ede470ee246cdad209abb27b`, December 10, 2026.
This is an engineering inventory and release policy, not a legal opinion or
a certification of complete binary license compliance.

## Original project and existing exceptions

The root LICENSE is the unmodified official PolyForm Noncommercial 1.0.0
Markdown at the upstream release tag:
https://github.com/polyformproject/polyform-licenses/blob/1.0.0/PolyForm-Noncommercial-1.0.0.md
SHA-256: c0ea4a896d2c8c394b29f9427589996db826cd501c512279ff0ed3ef48fabbe5.

The main history's author identities use the same arthexis email; four
tracked files declare GPL-2.0-only explicitly (see NOTICE). No vendored
Mongoose or mkxp-z source was identified in the main tracked file list.
This is not proof of sole ownership or provenance of every line, generated
asset, or dependency. Existing grants cannot be revoked by a root license.
The noncommercial restriction covers project-owned material except separately
licensed components; it cannot restrict GPL rights. No new GPL exception
is granted by this policy.

## Dependencies and boundaries

| Component | Observed integration / license | Policy |
| --- | --- | --- |
| Mongoose | Pinned `02bdbb9ed6f0a8f7c42228c6e7cb35d748b60551`; GPLv2 or separate commercial license; compiled into four existing GPL-2.0-only launchers | Preserve GPL rights and notices. Combined launcher distributions need complete corresponding source and build instructions. Do not link PolyForm code into GPL components without a compatible separate grant or dependency replacement. |
| mkxp-z | Pinned `ef4d336850bf749b531386522109a165c002354b`; GPL-2.0-or-later per pinned README and source headers; upstream specifies GPLv3 for HTTPS/OpenSSL-enabled builds. The pinned libretro branch has no gitlinks but builds Meson wrap and patched WASI dependencies | Keep core and its sources under their own terms. Verify the exact linked configuration and all component licenses; COPYING alone is not the binary license inventory. A standalone interpreted game or separate process is not automatically GPL, but assess actual interfaces and packaging; no blanket combined-work clearance. |
| RetroArch and libretro | RetroArch GPLv3; libretro API MIT; external frontend invoked by subprocess/launcher | Preserve independent licenses and source obligations; review any bundled binary and actual linkage, not merely the process name. |
| Python, SQLite, Ruby, Pillow, websockets | Host tools/libraries; standard library and isolated dependencies, websockets pinned 15.0.1 in CI | No relicensing; preserve respective Python/Ruby/Pillow/BSD-style notices as applicable and SQLite public-domain status. Inventory exact versions and transitive components before redistribution. |
| WASI SDK 30, Binaryen 126, webOS SDK | Downloaded pinned toolchain inputs; toolchain license mix, not assumed to cover output | Do not redistribute SDK contents under PolyForm. Audit runtime libraries copied or statically linked into output and preserve their obligations. |
| GitHub Actions and OS packages | External CI tooling | Not licensed by this repository; verify bundled files, if any, independently. |
| Planet Aeon / RPG Maker VX Ace | Private licensed donor; stock builder reads local scripts and data and generates an independent package | No rights granted. Do not include donor sources, stock scripts, RTP assets, private data or generated donor-containing packages in this public repository, CI artifacts or releases. Use only isolated authorized private acceptance. Screenshots/logs require review before publication. |

Sources:
- https://polyformproject.org/licenses/noncommercial/1.0.0
- https://github.com/cesanta/mongoose/blob/02bdbb9ed6f0a8f7c42228c6e7cb35d748b60551/LICENSE
- https://github.com/mkxp-z/mkxp-z/blob/ef4d336850bf749b531386522109a165c002354b/COPYING
- https://github.com/mkxp-z/mkxp-z/blob/ef4d336850bf749b531386522109a165c002354b/README.md
- https://github.com/mkxp-z/mkxp-z/blob/ef4d336850bf749b531386522109a165c002354b/src/core.cpp
- https://github.com/mkxp-z/mkxp-z/blob/ef4d336850bf749b531386522109a165c002354b/assets/LICENSE.mkxp-z-with-https.txt
- https://docs.libretro.com/development/licenses/
- https://docs.libretro.com/development/libretro-overview/
- https://www.gnu.org/licenses/gpl-faq.html#MereAggregation
- https://www.gnu.org/licenses/gpl-faq.html#IfInterpreterIsGPL

## Release gate / outstanding artifact review

Do not publish new bundled games, IPKs, mixed-license distributions or
commercial builds without an explicit maintainer license review. Public
CI artifacts are also distributions when accessible to third parties;
labeling a job a test does not waive obligations. Existing workflows
publish native runtime and launcher artifacts, including Mongoose-linked
executables and generated probe packages. Their source/notice coverage
and historical artifacts require a dedicated follow-up audit; this PR does
not authorize deleting historical evidence, claim binary compliance, or
change existing runtime tests. Before further external distribution of
those binaries, verify the corresponding source for the exact artifact,
including build scripts and applicable linked code/submodules, license
texts and notices, and durable access to corresponding source for the
required period. If coverage cannot be established, stop publication
or replace the dependency through reviewed changes. No donor material
may enter public artifacts. Preserve rights previously granted.

See [public artifact audit and publication hold](public-artifact-audit.md)
for #38 inventory, containment and outstanding release gates.
