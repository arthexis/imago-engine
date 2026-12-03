# P0 isolated TV test

This increment tests whether an app-owned **native** writer and the pinned WASI RGSS guest can exchange records on the physical ARM32 target. It is not yet the gway-001 remote transport. No listening socket, credential, microphone, pairing, system configuration, core modification, or installed game library update. The diagnostic app is separate: com.arthexis.imago.p0probe, v0.1.0.

The launcher starts the exact accepted 0.2.4 RetroArch and mkxp-z core with explicit private save/system/state directories in a fresh run directory under .imago-p0-target (in app-visible /media/internal if writable, otherwise app HOME). It does not touch .aeon-rpg-player. It waits for initial closed/ready acknowledgement, holds the display for 12s, writes open, verifies exact ack, holds 12s, writes close, verifies ack and holds 12s. All in one child process. B may exit the game, early exit is failure; timeout fails closed. Only its owned child is terminated, and status is recorded privately. Each run retains small diagnostic files; keep only a bounded number of runs via reviewed app-owned cleanup before wider use. The native app is not a persistent relay or user-facing product.

## Preparation

- Build ARM32 launcher via private workflow; verify CI exact revision, artifact digest, SHA256SUMS, ELF interpreter/dependencies.
- On 001 assemble a private staged app directory with `python3 probes/webos/assemble.py --base <accepted 0.2.4 IPK> --launcher <verified launcher> --launcher-sha <verified sha> --fixture <verified CI fixture> --output <new directory>`. Uses only allowlisted runtime files and licenses; verifies pinned core/frontend/fixture/base and explicit launcher hash. Do not redistribute. Use existing ares-package to produce a distinct IPK and inspect package metadata/payload before any installation.
- Only install/launch after agreed TV test window; preserve existing apps, existing rollback, pairing and current playback. Capture start closed, open at rev1 and closed at rev2, no restart. Compare installed core/frontend hashes. Receipt from guest display and native parent are distinct evidence; app-private receipt may be unavailable to developer shell. Do not claim independent parent receipt if inaccessible. No root or jail bypass. If child cannot become foreground or effective save path mismatches, report actual failure and investigate supported interfaces.

## Next

If accepted, keep this probe independent of production and integrate an authenticated, session-bound native relay via the existing reviewed scoped transport design. Remote CLI/MCP through 001 is a separate gate: this scripted diagnostic cannot be used to claim remote casting. P1 semantic core can proceed independently; TV test remains pending.
