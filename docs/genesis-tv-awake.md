# Genesis TV keep-awake
Issue #16. The paired HYLED3256WiM goes idle after ~1–2 minutes even
while the game session runs. Moving a sprite or receiving gamepad input
in RetroArch is not equivalent to TV playback activity.

The optional TV-only SDL2 helper runs inside the existing Genesis frontend.
After its normal SDL event pump, it uses the SDK's focused, shown window
and actual mapped non-virtual controllers. A connected stationary controller
qualifies; loss of focus, a minimized window, disconnect, video/joystick
shutdown, and normal exit release the request. The launcher starts with
native idle enabled and suppresses the frontend's separate blanket request
when this helper is bundled. Missing symbols or a missing supported foreground
window keep normal TV idle. No synthetic events, TV settings, root, or daemon.

This requests an SDL inhibitor, not proof that the firmware honors it. Keep
the real TV test separate from fake SDL testing and ARM checks: with the app
foreground and a connected physical controller, leave the controller untouched
for longer than the previously observed timeout; then verify normal idle after
disconnect, and repeat with app switch/reconnect. If the exact device cannot
honor the SDL request, leave normal TV protection enabled and report that
limitation.

Reference API: [SDL screensaver](https://wiki.libsdl.org/SDL2/SDL_DisableScreenSaver),
[window focus](https://wiki.libsdl.org/SDL2/SDL_GetKeyboardFocus), and
[virtual joystick detection](https://wiki.libsdl.org/SDL2/SDL_JoystickIsVirtual).

## Failed hardware run and next diagnostic
0.2.7 still entered the actual TV clock screensaver after a three-minute
hands-off window even though the exact app remained foreground in the
paired inventory and canonical state still reconciled. A reported SDL hold
is still not an OS acknowledgement. The additional private lab receipt
records only focus/controller and SDL hold transitions (at most 16 in the
paired launch); it does not transmit controller data, affect the world or
change display settings. This distinguishes uninitialized or unfocused SDL,
no physical gamepad, an SDL state mismatch, and a requested hold that
firmware does not honor. No automatic wake/retry.
