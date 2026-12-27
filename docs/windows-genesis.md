# Windows x64 Genesis pilot (#46)

## Platform decision

The current P1 native job pins mkxp-z at
`ef4d336850bf749b531386522109a165c002354b`. The script in
`probes/projection/runtime-build.sh` checks for Ubuntu 24.04 x86-64,
uses Linux WASI/Binaryen tools and builds a libretro .so. The runtime
overlay in builds/runtime.py checks generated Ruby types and excludes
the bundled GMGSx bank. The native job renders under RetroArch/Xvfb.
The ARM webOS launchers and owner-only POSIX mailboxes (getuid, directory
fsync) also assume a different host. Copying those builds to Windows
would leave both the loader and filesystem contracts unresolved.

A Windows mkxp-z build would preserve RGSS execution. It would require
a separate dependency recipe, graphics and controller checks, Windows
mailbox semantics and a rights review for any runtime or stock scripts.
For the first playable slice, a native x64 CPython process with pygame-ce
uses SDL2 for windowing, software surfaces, keyboard and mapped controllers.
It calls the existing trusted adapter in process. The console remains
available for diagnostics. This client runs no Ruby or donor project.
It is silent, including the text-only radio. It does not open an audio
device, load a SoundFont, start a network listener or run user scripts.

The Windows client uses the same fresh fixture, period.setup, world
transactions, map13 snapshot, movement resolver, interaction menus and
period cadence as the apartment. Assets come from the original pixel
generators in build_stock.assets and period_cutaway. The donor builder
is never called. Only the local controller drives this save. Do not point
two runtimes at the same file. Shared sessions (#40) need host arbitration.
The fixed smoke trace is a regression check for #35, not a general replay
tool or a remote-control endpoint. GWay Remote #1270 is separate.

## Build and play

Use an isolated non-admin Windows x64 Python 3.12.10 environment.
In PowerShell 7 from a fresh checkout:

```powershell
py -3.12 -m venv .venv
$env:PATH = "$PWD\.venv\Scripts;$env:PATH"
python -m pip install --only-binary=:all: -r probes/windows/requirements.txt
./probes/windows/check.ps1
```

The check prints a temporary app directory, its total bytes and the
executable hash. Launch Genesis.exe there with no arguments. Keep the
whole folder together. PyInstaller onedir avoids extracting an embedded
runtime on every launch. The recipe pins packages for repeatable builds,
without claiming byte identity or a signature. The Linux comparison build
was about 51 MiB. Windows reports its own footprint in CI.

The 1080 x 640 window targets 60 FPS. Press one arrow or D-pad direction
per step. Tab or controller B cycles choices. Enter or A activates the
highlighted choice. Open a door, then step through it. Esc or closing the
window exits. There is no analogue aim or key repeat. The clock advances
one minute per 60 active seconds, limiting each frame contribution to
100 ms. The neighbor approaches after 12 seconds. Time between sessions
is ignored. Partial minute and stride timers reset on launch.

Committed changes persist immediately in
`%LOCALAPPDATA%\Imago\Genesis1967\apartment.sqlite3`. Pass
`--directory "C:\path with spaces\Nueva partida"` for another local
fixture. Use a new folder for a fresh game. Do not copy an open database
without its SQLite WAL state.

## Evidence and limits

The Windows job builds a private disposable folder and launches the
actual executable twice from outside the checkout. It requires the
Windows SDL driver. The walk injects SDL keyboard/controller events,
opens and crosses the bedroom door, uses the radio, drinks from the
thermos and advances a synthetic minute through the normal update loop.
Both launches check scene pixel diversity, position, door, two portions,
09:01 and the knock. The second process must reopen the Unicode save
without a revision change. Frame counts and elapsed seconds include
startup rendering and test work, so they are not a performance benchmark.

No physical gamepad, ThinkPad GPU, high-DPI scaling, sleep/resume or
hardware audio acceptance is implied. There is no upload step. Before
distribution, review the exact CPython, PyInstaller bootloader, pygame-ce,
SDL, default font, DLLs and associated notices/source obligations under
#38. No distribution approval follows from a successful build.
