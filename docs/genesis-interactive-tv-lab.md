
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
