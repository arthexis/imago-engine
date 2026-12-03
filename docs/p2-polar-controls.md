# P2 tetradic input grammar

Physical face positions: X (top) Veil/♦, Y (left) Thread/♣,
A (right) Dagger/♠, B (bottom) Cup/♥.

- Veil observes. In a contextual choice it shows the selected affordance
  without executing it.
- Thread exposes affordances, enters a navigation branch, or opens the
  decision layer of a leaf. On an observation it opens its contextual menu.
- Cup opens the inner menu during exploration; continues the selected
  branch or commits the chosen leaf; advances or concludes result text.
- Dagger takes priority, cancels the whole local interaction and suppresses
  repeat movement until the directional stick returns to neutral. Already
  submitted actions must still reconcile their canonical receipt before exit;
  cancellation is not rollback.

The inner menu contains Posture and Inventory, both actor-bound, and uses the
existing semantic APIs. No native RPG Maker inventory or stats become
authoritative. A terminal choice remains a one-step Cup action, while Thread
can introduce a decision preview. No arbitrary quick attack is introduced.

RGSS codes are guest bindings, not physical labels: X/ Y preserve the
established look/interact binding, C becomes Dagger and B becomes Cup.
The separate device mapping must deliver physical face positions to these
codes. Default upstream mkxp-z mapping is configurable and differs for
X/Y; do not change a working TV device profile in this PR. Test logical
guest events and verify actual controller position acceptance on hardware.
Stock window cursor navigation remains; native Scene_Map call-menu is
suppressed only while Imago owns the scene. No global input remap.

The actual stock acceptance script now observes the preview layer explicitly,
checks that Thread does not mutate the world, Dagger exits it, and Cup
subsequently commits exactly one action. The hardware binding and actual
stock test still require their respective acceptance runs.
