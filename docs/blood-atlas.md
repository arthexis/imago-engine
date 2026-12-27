# Atlas · Genesis author view (#49)

Atlas opens a bounded read-only diagnostic trace before any frontend
projection. It is intended for **authorized synthetic fixtures only**.
The plan can reveal hidden walls, actor identities, clearance and
unobserved placements. Never serve it through a player session or copy
a private save or snapshot into a pull request.

## Linux x86-64

From the repository root on Ubuntu 24.04, prepare Clang 18, g++, binutils,
curl, GNU tar, libsdl2-dev, libcairo2-dev, fonts-dejavu-core, Python 3.12
and python3-pil. The first command retrieves a checksum-pinned compiler.
Everything after setup works offline.

```bash
work=$(mktemp -d)
bash probes/atlas/compiler.sh "$work/blood"
export PATH="$work/blood:$PATH"
bash probes/atlas/build.sh "$work/view"
python3 -m probes.atlas.fixture > "$work/trace.json"
"$work/view/atlas" "$work/trace.json"
SDL_VIDEODRIVER=dummy "$work/view/atlas" "$work/trace.json" --capture ']]g' > "$work/plan.png"
bash probes/atlas/check.sh
```

For the additional virtual display test, install xvfb, xauth and xdotool
and run `ATLAS_WINDOW=1 bash probes/atlas/check.sh`. The checks compare
two builds, generated headers, traces and final PNGs on the same runner.
The pixel oracle verifies both sides of the door transition and the
resident's new position independently of rasterized fonts. Different
hosts, fonts, linkers or library versions can produce different hashes.
CI records checksums only. It has no upload, deployment or service step.

Click a footprint or press Tab to cycle selectable objects, including
overlapping items. Ceiling outlines are selectable with Tab and never
intercept a click on the furniture below. WASD pans, + and - or the wheel zoom. G toggles the
metre grid, collision boxes and pink portal anchors. C includes ceiling
outlines. P switches between physical and twilight. An empty plane
means no exported placements there. Brackets step between snapshots.
Esc exits. For PNG capture the second argument after --capture is a
sequence of up to 128 ASCII control keys, applied from the first frame.
Use an empty string for the opening view. To replay a click, include
`@` in the sequence and append integer pixel coordinates, for example
`--capture 'c@]]' 280 548` selects the bedroom door under the ceiling
overlay and advances two snapshots. No commands are evaluated.

## Contract and ownership

* The exporter creates one in-memory Genesis 1967 fixture. It invokes
  the normal gameplay resolver to approach and open the bedroom door,
  and the period operations for five neighbor strides and a minute.
  Captures at revisions 3, 10 and 12 retain the same IDs. The viewer
  never opens a database. A snapshot can be replayed indefinitely
  without advancing time, consuming resources or issuing actions.
* The schema 24 or 25 SQLite world contains frame-local metric geometry,
  physical and twilight placements, postures, portals, actor bindings,
  support relations, ordinary interactions and a simulation clock.
  The map13 wire projection and session sprite streams select fields
  for a client. Neither provides a complete diagnostic scene. The
  independent `imago.author.mm.v1` envelope names this synthetic fixture,
  stores ordered revisions and preserves simulation minutes and phase.
  It is not a production world identifier or a save format.
* Geometry.transform maps canonical bounds and anchors into building
  millimetres, +X right and +Y down. The exporter uses the existing
  collision_boxes and traversable state. An open door keeps its actual
  footprint but has no blocking box. Table legs and top overlap in plan.
  Inspect the table for underside clearance. Teal furniture has collision
  geometry, pale objects have none, yellow indicates actors. A missing
  traversable value is unknown (purple). Missing support is reported as
  unrecorded. Doors without a portal do not gain a destination.
* The lower stairs have their own disconnected frame. They are listed
  as unmapped, without invented coordinates. There is no inferred 3D
  level, carried-item position, movement clearance verdict or occlusion
  model. Only the active Mind influence count is included. The menu
  summary comes from ordinary interactions in the resident's authorized
  view. It is not a list of every scenario-specific action.
* Blood owns typed JSON decoding, version and bounds checks, camera,
  mm-to-pixel math, plane and layer filtering, selection by stable ID,
  debug overlays, color and layout, inspection and replay. Inputs are
  capped at 2 MiB and 64 snapshots with up to 512 entries per snapshot.
  Use locally generated data only. The pre-alpha compiler is not an
  untrusted document sandbox. Invalid traces fail with a nonzero exit.
* The Linux C++ host links the generated static library and header. Its five
  callbacks draw a rectangle, draw UTF-8 text, present/wait for input
  and read pointer X/Y. SDL2 owns window and input, Cairo a software
  surface and PNG encoding. No Python process, game engine, second
  clock or network service is needed to open the trace. Unlike the
  player projection in #40 or #46 this author view cannot request an
  action. The snapshots can serve as a diagnostic baseline for #35.

## Portability and rights

The Linux build uses the same Blood 0.0.22 release digest, generic CPU
setting and static-library ABI pattern as the prior reproducible Blood
work. No service code or OCPP dependency is involved. The compiler has
an MIT notice and separate third-party notices. SDL2, Cairo, fonts,
compiler runtime and linked system libraries need their own distribution
review under #38. This is a source-only probe using primitives.

The [pinned Windows bootstrap notes](https://github.com/anomalyco/blood/blob/v0.0.22/docs/windows-bootstrap.md)
describe experimental x86-64 MSVC support with LLVM, lld-link and the
Windows SDK. Run `bash probes/atlas/windows-probe.sh` from Linux with Clang 18
and the pinned compiler to reproduce the cross-target checks.

* Blood 0.0.22 rejects `--emit staticlib --target x86_64-pc-windows-msvc`
  before compilation. The static archive used on Linux is unavailable
  for that target.
* The same sources with `--emit cdylib` reach lld-link on Ubuntu 24.04.
  The Linux runner lacks the Windows SDK and runtime import libraries,
  including kernel32.lib, ucrt.lib and vcruntime.lib. The probe checks
  these specific diagnostics and rejects unrelated linker failures.
  A green probe establishes this boundary, not a Windows build.

## Experimental Windows x64 host

The native route uses the Windows SDK directly. It leaves the Linux
static-library path intact. The Win32 executable exports the five canvas
callbacks and MSVC generates AtlasView.lib. Blood links against that import
library and produces atlas.dll. The executable locates the DLL beside
itself, uses the generated header for a compile-time signature check and
calls imago_draw. Keep the executable name AtlasView.exe unchanged.
GDI renders the rectangles and text into a 32-bit bitmap. A window
displays that bitmap, or --capture sends a BMP to binary stdout. Atlas
does not load a game project, query storage or use the Python Windows
game client.

Use a disposable x64 Visual Studio 2022 Developer PowerShell 7.4+ session
with LLVM, the Windows SDK, MSVC C++ tools, Python 3.12.10 and Pillow
11.3.0. From the repository root run the following commands.

```powershell
./probes/atlas/win/check.ps1
# Set $work to the local test directory printed above.
& "$work/a/AtlasView.exe" "$work/México 1967.json"
```

The script downloads the official Blood 0.0.22 Windows x64 archive,
checks its SHA-256 before extraction and runs it from a temporary directory.
Keep compiler examples outside the source tree because Blood discovers
sources recursively. The Windows Server 2022 trial used MSVC 14.44.35207,
Clang 19.1.5 and SDK 10.0.26100.0. The runner image can change. Tool
versions and executable hashes are logged. Two clean builds must agree
on the EXE, DLL and initial RGB frame on the same runner. Matching Linux
glyph rasterization or byte identity across toolchain versions is not required.

The window smoke sends synthetic click, replay, zoom, selection and quit
messages and requires revision 12. The capture suite uses the same
coordinate, door, actor, selection, plane and malformed-input assertions
as Linux. These checks do not establish physical keyboard layout, DPI,
display, ThinkPad or ARM64 acceptance. No build folder or trace is uploaded.
Distribution of any Windows package remains subject to #38.
