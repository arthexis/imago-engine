
### TV face button interpreted as Down (0.2.7)
The pinned [mkxp-z WASI binding](https://github.com/mkxp-z/mkxp-z/blob/ef4d336850bf749b531386522109a165c002354b/binding-sandbox/input-binding.cpp)
uses the RGSS key-symbol table for the controller query. Unknown D-pad
symbols resolve to slot 0, the face button A in the
[libretro input translation](https://github.com/mkxp-z/mkxp-z/blob/ef4d336850bf749b531386522109a165c002354b/src/input/input-retro.cpp).
Genesis queries the real integer SDL D-pad slots instead. The labelled TV
Copa mapping remains the same; the corrected direction path no longer
treats that face button as motion. Verify on hardware by tapping labelled
B with the D-pad neutral, closing with A, and pressing Down separately.

### TV Y (Hilo)
The pinned mkxp-z mapping routes RetroPad X to RGSS A, and L3 to RGSS Y.
The labelled TV Y/west face button now uses the former; the desktop profile
keeps its existing binding. Hilo shows the facing object's available actions
and never moves or activates it by itself. Check physical Y at a door, then
use B (Copa) to select an action and A (Daga) to close/cancel.

## Stationary angle and floor inspection (map13)

D-pad still walks. Tilting the left stick aims without taking a step. Y chooses
the adjacent facing cell including diagonals and only offers commands the
engine allows. X can resolve a precise aimed bearing within the current room;
it uses canonical physical placements and ordinary visibility, not the sprite
or a cross-room inventory. Distances are approximate. Walking clears the aim.

Click L3 and release to inspect the floor beneath the character, or tilt before
release to look at the neighboring floor. L3 + X is also available. The result
is a short material description and a glimpse of visible objects resting there,
not object-level detail or permission to operate them. No new clock or tutorial
prompt is shown. The lab's new bounded, authenticated L3 input tests underfoot
inspection on a real guest; it is not a physical-controller or diagonal-axis
acceptance test.
