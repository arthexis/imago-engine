
# Interactive TV lab

0.2.0 screenshot baseline: the isolated narrow bedroom occupies too little
of the TV viewport. Remote webOS DOWN was delivered but canonical resident
position stayed (1,2). The earlier transport was a separate branch and
the launcher's RetroArch configuration disabled audio. The current change
restores the controller fallback, explicitly enables audio, and brings the
reviewed TV pairing transport into the main development history.

Build a private package with `python3 probes/genesis/build_stock.py
--project DONOR --output PRIVATE.mkxpz --tv-lab`. The normal and desktop
acceptance packages have no test input wrapper. Start the existing
certificate-pinned TV broker with `--lab-input` on the reviewed LAN
topology. Verify the public ID displayed on the actual TV before approving.
The lab does not open another socket or bypass pairing.

On gway-001, use `python3 probes/genesis/tv_lab.py --session SESSION status`
and `... press DOWN --frames 8`. A/B/X/Y are the physical-intent names;
the injected logical buttons reach the actual Input API and stock scenes.
Commands are one at a time, bounded to 30 frames, approved session only.
The guest acknowledges with scene, map, tile, frame and physical controller
lifecycle state after release; compare canonical position and capture the
TV using the existing paired webOS screenshot tool. Acknowledgement is
not a guarantee of successful movement (walls, reach, menus). No direct
world mutation, command execution, or persistent remote input on a
production package. Timeouts are uncertain, never retry automatically.

Physical Bluetooth/controller mapping remains a distinct acceptance check:
injection proves the guest UI/engine path, not Bluetooth. Prior analog and
ground layer prototype is not automatically merged into the new scene.
The apartment's full visual redesign is a separate acceptance step; capture
the actual TV after each change, not an illustrative plan. 
