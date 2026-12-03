# P2 — Ordinary postures and furniture clearance

Schema 12 adds physical standing (implicit), crouched, seated and lying
postures, with a persistent original standing shape and exclusive seat/bed
occupancy. Trusted ordinary actions are crouch, stand, sit(target), lie(target).
The initial model uses conservative rectangular volumes rather than animated
limbs, with deterministic metric proportions and centered furniture anchors.
The transition validates the destination and proximity, not the entire
biomechanical motion. Standing restores the original dimensions; a crouched
body may move horizontally, but cannot stand inside an obstruction. A supported
body must stand at its saved floor position before moving or traversing.
Generic authoring cannot relocate a posed body, occupied furniture, or a
registered hollow table. Standing remains implicit for migrated worlds.

An explicitly configured tabletop clearance uses five collision primitives:
the top and four corner legs. Unregistered furniture remains solid. The same
collision resolver is used for movement, placement and sight. Eye height and
reach depend on posture. The read-only trusted look_under operation requires
crouching and reveals only ordinarily visible, unobstructed labels in the
clearance volume. This is not skeletal simulation, crawling animation,
arbitrary mesh decomposition, gravity, or a general physics solver.

The existing fixed native fixture cannot project these postures and therefore
does not advertise new commands or acknowledge nonstanding map snapshots.
Native posture input, sprites and dynamic scene projection are separate
acceptance gates. No changes to live TV or donor projects.
