# Ordinary carrying and release

Size uses hundredths of a dot: portable objects through Size 3 may be stored,
subject to mass and item count limits; above Size 3 through Size 4 occupy the
single hand load. The portable flag remains an authored affordance, not every
fixture or wall is liftable. Known mass and reach required. Taking more while
hands occupied or changing posture while carrying is denied. Torso-centered
load expands swept movement volume and portal fit. Drop validates reach,
collision and occupancy; blocked attempts keep ownership intact. Automatic
native drop uses adjacent grid cells; backend may use fractional offsets.
Carried items retain existing reviewed surface placement.

map7 opts into the crate fixture and combined player/held crate graphic,
plus selectable inventory and item-context Drop. A on the map requests
immediate drop; A in menus still cancels. Previous wire versions unchanged.
Native manifestation supports the reviewed book and crate assets only, not
arbitrary runtime art. No finalized Strength/encumbrance scale, bags,
directional grip, throwing or two-handed equipment. Physical acceptance
remains separate from CI.

## Revised CoD scale (schema 20, map8)

Reviewed examples from CoD core rulebook Size table (p. 26): handheld tool
1, skateboard 2, stool 3, chair 4, adult 5. Imago's human policy: <=1
can share a slot by kind and label, max 4 units per slot; >1 through 2
individual stable slots; >2 through 3 exclusive visible hand load; >3
floor slide only. Old carried Size 4 objects may be dropped, never lost.
Total count and Strength mass budget still apply. Equipment/body-slot
assignment and grouped inventory presentation are not implemented yet.
Slide is an atomic pair translation one metre/cardinal step; requires free
hands, standing, proximity, solid object, floor level, no occupied support,
known mass, and reviewed mobility or portable flag. Friction permille
(default 500) times mass compared with current provisional lifting capacity.
Both swept boxes are checked; no movement through portals or rotation in
this increment. Native A held grips the facing chair, direction pushes or
pulls, releasing A ends grip without further action. Existing A drops a
held Size 3 object, and cancels in menus. Native chair coordinates are
projected from receipts; generic engine slide supports larger reviewed
objects but only chair has the map8 manipulation art and input binding.
No dynamic rigid-body friction, acceleration, or final equipment rules.

`Gameplay.slots` exposes stable positions and constituent IDs to an authorized adapter. Item grouping does not erase individual object state. UI still shows individual items in slot order.
