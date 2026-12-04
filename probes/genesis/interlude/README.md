# Genesis study-window interlude lab

One original eight-second 1967 courtyard rain reel. This is a standalone
local-media webOS **lab app**, not a change to the running native RPG.
No Luna calls, background actions, network/media URLs, synthetic input,
looping playback, settings writes, or access to the game save.

Build a private app stage from appinfo.json, index.html, style.css and player.js.
Run `python render.py /path/to/app-stage` (Pillow and ffmpeg), then package
that stage with the webOS SDK. Do not redistribute the package from the lab.

* Default: OK or click to look outside. A non-Back key or pointer skips.
* Launch param `{"mode":"smoke"}`: once after 24 seconds, for decoder validation.
* `{"mode":"baseline"}`: labelled static viewport, no video.
* `{"mode":"trial"}`: once after 10 minutes, without simulating user input. If
  focus is lost before playback, the test cancels and does not catch up.
* Never compare two runs if the TV setting, foreground, or hands-off
  conditions differ. The automated modes mute the clip. Start each run from the same explicit remote action,
  record when the clock covers the actual TV, and use screenshots / the app
  receipt to establish media completion. A timer reset would move a nominal
  30-minute budget to roughly 40 minutes after the original launch; allow for
  firmware jitter. A web player result is not proof of native RetroArch parity.

[LG screensaver guidance](https://webostv.developer.lge.com/develop/guides/screensaver)
and [fullscreen video sizing FAQ](https://webostv.developer.lge.com/faq?ccm_paging_p=2&faqCategoryID=Technical+FAQ).
[LG developer forum reply](https://forum.webostv.developer.lge.com/t/does-playing-a-fullscreen-video-reset-the-screensaver-timeout-counter/28180)
suggests a reset for a different OLED/Type 2 configuration; our Hyundai Hub
and native engine still need independent verification.
