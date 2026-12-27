# SQL as the Imago execution language

Schema 25 begins the transition from the original controlled grammar,
Imago IR, Python planner and SQLite event ledger to reviewed relational
plans. Existing operator inspect, preview, frame checks and cast retain
their trust boundary. The new entry point is an operator rehearsal of
Knowing from a controlled physical perspective. No player grants or costs
are implied. A Sleeper supplies the viewpoint only.

```sh
db=$(mktemp -d)/world
python -m imago_engine --world "$db" seed-playable-apartment
python -m imago_engine --world "$db" rehearse-knowing sleeper.actor \
  --controller sleeper.npc --generation 1 --revision 1 'know book matter.mass'
```

Expected result is 0.5 kg with no operations. Try
`know door.bedroom space.traversable` for a boolean. Forces velocity
requires a known vector. The controlled grammar chooses a fixed SQL
template. Within one read snapshot the engine checks revision, controller,
frame and occlusion, then binds the verified identity into a perspective
relation. Both a compiled template and a matching property_capability row
are required. Unknown, unavailable and hidden requests share one denial.
No free SQL, imported plans, raw envelopes or provenance reach the client.

## One subject, up to ten patterns

Each entity has one subjects row. Each nullable UNIQUE foreign key points
to its own Arcana table. A pattern belongs to at most one subject.
Pattern IDs are local to that table and world. Use stable subject IDs in
requests. The reusable library pattern, aliases, profile name, embodiment
and natural soul keep their separate meanings. Removing a name cannot
remove a subject. A NULL denotes no materialized pattern. Known data
creates a handle which remains stable if a value later becomes unknown.
Death does not establish the existence of a soul.

Each stable scalar has a named column in its Arcana view plus state and
provenance, derived from existing ledger-backed envelopes. Example
operator diagnostic with bound subject ID, outside the player surface

```sql
SELECT u.subject_id, m.mass, m.mass_state, s.dimensions, f.velocity
FROM subjects u
LEFT JOIN matter_property m ON m.pattern_id=u.matter
LEFT JOIN space_property s ON s.pattern_id=u.space
LEFT JOIN forces_property f ON f.pattern_id=u.forces
WHERE u.subject_id=:subject;
```

Space owns names, spatial relations and directed sympathy. Matter owns
material, mass and structure. Forces owns motion and reserves temperature
and physical energy until units and behavior are reviewed. Prime covers
magical energy. Other handles retain Death, Fate, Life, Mind, Spirit and
Time semantics. The pilot binds just three Arcana to scalar views.
Existing normalized profile and relationship facts remain single sourced.
Use child tables for multivalued properties. Fixed vectors represent one
quantity. Catalog definitions specify cardinality and storage. A definition
alone never grants an operation.

## Directed links and writes

Author links only through the trusted world transaction. Example after
the fixture above, using a local operator in Python

```python
world.commit("fixture.link", "operator", 1, [{
    "op": "space.sympathy.add", "id": "edge1", "source": "book",
    "target": "door.bedroom", "kind": "contact", "strength": 310,
    "visibility": "reviewed", "provenance": "fixture.v1"
}], role="operator")
```

At revision 2 rehearse `know book space.sympathy to door.bedroom`.
Both endpoints must be visible. Only reviewed active links from books
qualify in this bounded example. Contact and association are fixture
categories. Strength uses provisional integers 1–1000. End via
`{"op":"space.sympathy.end","id":"edge1"}` at the expected revision.
The active key is unique per source pattern, target subject and kind.
Intervals are half-open ledger revisions. History retains the closed row.
No automatic reverse link, Fate meaning or remote targeting authority.

## Schema 27 · Matter Fraying

The operator grammar now compiles a reduction of known door integrity
to the fixed parameterized SELECT in imago_engine/fraying.py. The query
joins subjects.matter to matter_property, the property definition,
the operation grant and the current world revision. The compiler emits
one audited set from the authorized delta. Rehearse on a disposable seed

```sh
db=$(mktemp -d)/world
python -m imago_engine --world "$db" seed
pid=$(python -m imago_engine --world "$db" preview 'reduce integrity of door.north to 0.7' --fraying-limit 300000 | python -c 'import json,sys; print(json.load(sys.stdin)["preview_id"])')
python -m imago_engine --world "$db" cast "$pid" --fraying-limit 300000
```

The provisional cost is the absolute reduction in millionths of normalized
integrity. Both endpoints must be representable at six decimals. Trusted
operators can set a per-cast limit from 0 to 1000000 (default 1000000).
This is a change budget only. There is no Mana balance or player grant.
The preview binds the exact cost. Cast recomputes the plan, checks the
current limit and verifies the complete semantic frame. The event, preview
completion and matter_fraying receipt share one transaction. Repeating
the cast returns the same receipt. Re-preview pending pre-27 reductions.
Committed historical receipts remain readable. The new policy covers
door integrity reductions only. Other target kinds fail closed for this
operation. Existing cracking and resistance plans keep their own rules.

## Next relational plans

1. Add explicit resource accounts once costs are reviewed. Perfecting
   needs its own inverse bounds. Weaving requires reviewed edge deltas,
   Making validated inserts. No SQL supplied by users.
2. Give effects stable instance IDs, atomic start, expiry and dispel.
   Time joins local rates and scheduler boundaries to the existing minute
   kernel. Forces resolves bounded spatial fields and movement consequences.
   Each cross-Arcana effect requires a separate reviewed dependency.
3. Prime maintains authorized effect links with idempotent debit.
   Spirit consumes canonical resonance for filtered cues and later
   event contributions. Fate predicates can select eligible quest seeds
   without determining choices. No renderer owns simulation state.

## Schema 28 · player authorization and reservations

The first player rehearsal accepts only a visible door and an explicit
operator-authored Fraying grant. New and upgraded worlds start with zero
accounts and grants. The normal Genesis character sheet is a Sleeper and
is denied even if controlled by a player. This pilot only supports a
synthetic observer without a Genesis sheet, with an explicitly provisioned
fixture account and a separate grant. There is no Awakening operation.
A missing sheet alone confers nothing.

The trusted adapter supplies the authenticated principal, controller,
generation and actor to player_magic.execute. game-fraying is a **local
CLI rehearsal** of that adapter. Never trust player-supplied controller
arguments on a server. No network endpoint or automatic grant is installed.

Run the isolated fixture and real CLI test from the repository root

```sh
python -m unittest discover -s tests -p test_player_magic.py -v
```

The test constructs a temporary world and invokes this command with
reserve, then confirm, then confirm again in independent processes

```sh
python -m imago_engine --world "$db" game-fraying demo.actor reserve door.bedroom \
  --controller demo.player --principal demo.user --generation 2 \
  --grant permit --request one --revision 2
```

Only trusted World.commit operations configure the fixture. The illustrative
values below are test inputs. No Mana conversion, price schedule, starting
balance, progression, recharge or automatic rank follows from them.

* magic.fixture_account binds an actor's Prime pattern to opening units
  and an explicit policy ID. The test uses 5 units of test.tokens.v1.
* magic.grant_fraying names the actor, control generation, door, grant ID,
  positive price and exact reduction in millionths of integrity. The test
  spends 3 units for 100000 millionths. The server supplies both numbers.
* magic.revoke_fraying takes the actor and immutable grant ID. Reissue uses
  another ID. No reverse authorization follows from a relationship.

The observer's Prime pattern pays. The target's Matter pattern receives
the delta. Both are reached through subjects. Authorization checks current
volitional control, visibility, the specific grant and a separate player
capability. No operator preview, baseline, source ID or SQL is projected.
Unavailable authority, missing targets, insufficient funds and hidden
targets share the same denial.

The request key is scoped to a grant. A reservation binds it to one
world revision and plan. SQLite serializes admission with BEGIN IMMEDIATE.
magic_available subtracts settled charges and live holds from opening
units. Cancel releases a hold. Any world revision invalidates outstanding
holds, so concurrent unrelated actions require a fresh request. Abandoned
holds otherwise persist until cancellation, revocation or a revision
change. No wall-clock timeout or background worker runs.

Confirmation rechecks authority and the SQL delta, verifies the semantic
frame and commits the world event, matter_fraying receipt and settlement
together. Failure preserves the prior hold for retry or cancellation.
The charge remains after revocation. An authorized retry returns the
original public receipt without another debit. The operator can audit
settlements through magic_reservation.settled → matter_fraying.revision
→ events.revision. Player receipts omit the internal mutation log.
