# Nested tetradic conversation (first increment)

A conversation is a bounded interaction frame, not a blocking string. B
advances its beats; X explicitly observes the current speaker; Y explores
a highlighted term; A interrupts the entire interaction. B from an
observation or association returns to the same beat without consuming it.
The current fixture exposes one term per beat; future versions support a
focusable ordered collection, nested queries and a bounded context stack.

The host performs the ordinary talk action once, then serves a transient
session bound to the actor, controller, target and exact canonical revision.
Every nested request revalidates visibility, reach, living speaker and
agency. Unrelated requests close the frame; stale revision denies it;
replays return the same receipt. Closing and browsing are read-only, so
there is no duplicate world action or automatic knowledge grant.

Only speech and an optional literal highlighted token are sent initially.
The X observation and Y association are requested on demand. Observations
describe authored visible behavior; a reviewed Empathy threshold adds a
tentative interpretation, never lie detection or access to private Mind.
Associations are public fixture knowledge, not an unrestricted search.
The map4 protocol opts into this capability; map/map2/map3 remain unchanged.
The first implementation is the neighbor's three-beat authored exchange,
with one nested detail at a time. No persistent dialogue tree, NPC agenda,
quest effects, psychic inference, dice or arbitrary knowledge generation.

The native text window draws highlighted words literally, no RGSS escape
evaluation. Audio feedback uses the existing cue catalog; no new music
state. Actual stock runtime and physical controller acceptance remain
separate from host and Ruby interface tests.

## Discovery-first extension

The production native window contains no button legends or tutorial prompts.
Literal narrative highlights remain an in-world affordance, with a brighter
underlined focus among multiple words. Directional left/right changes focus;
Thread explores the focused word. Cup unwinds one frame at a time; Dagger
interrupts the entire conversation. map5 adds ordered bounded WORDS lists
and a checked ordinal target; map4 preserves its single-word contract.
The host never transmits child text until requested. The stack is capped at
four details and the reviewed fixture has a two-level association chain.
No arbitrary query text, persistent memory grants, or hidden truth leakage.

Associations must not manufacture personal memories or establish facts not
provided by the authored world. The night association only contextualizes
the speaker's claim. Moving word focus brings its wrapped line into view.

## Sequential Thread and terminal overlay (map6)

Production uses map6. A dialogue has n+1 focus positions (the last is
neutral). Left from the first and right from the last reach neutral;
neutral wraps in either direction. Y opens a focused association; Y or B
closes its single brief upper panel and advances focus by one. After the
last association focus is neutral and Y acts like B. X opens an observation
panel and restores focus unchanged on dismissal. A interrupts the entire
conversation. No extra keywords, scrolling or nested branches inside notes.
The lower dialogue remains visible through request and dismissal. map5's
experimental nested stack remains compatible but is not the production UX.

## Mind thought context (schema 13)

Production map6 resolves a stable semantic subject against the current Mind's explicitly authored known facts. No sentence-dependent inference. A thought commits a canonical event and upserts its unique (Mind, subject) recency row. Repetition moves the subject to the top; the event ledger retains immutable history. Dialogue revision advances on that receipt. The thought view returns bounded ordered subject identities for future spell context, not spell authorization or new knowledge. Only known subjects appear as affordances. Existing worlds need explicit knowledge grants; the fixture uses a generic stairs concept, not a fabricated specific staircase. Legacy map4/map5 remain compatibility probes.

## Unified Mind stack (schema 14, supersedes schema 13)

One table `mind_stack` holds all known semantic subjects, facts and order.
No separate knowledge inventory, active thought field, or fresh flag is
stored. Explicit authored additions enter at the bottom; recalled subjects
move to the top. Updates to facts do not reorder an existing subject.
The first entry is active (even before any recall); the first N entries
are fresh, with N=max(1,effective Intelligence dots) as provisional policy.
Everything deeper remains known; no eviction or time-based decay. Rank and
freshness are derived at query time, so Intelligence changes immediately
alter the boundary. Missing sheet defaults to one active slot. Ledger
retains historical recall events, distinct from current stack state.
The migration folds both v13 tables together and removes them, preserving
actual recall order and all dormant entries. Own-Mind queries are authorized
by existing controller context; future magical access to another Mind must
have a separate spell authorization contract. No spell effects implemented.

## Intrinsic self and thought-directed behavior (schema 15)

Every Mind gets its own semantic identity as subject `Yo` (empty subjective
facts until authored). It is an ordinary unique stack entry, movable to the
top, never a second active field. Detached Minds retain the entry. Migration
adds it at the bottom when missing. Current creature support is reviewed human
Mind; no artificial Mind is manufactured for mindless bodies.

The NPC scheduler promotes the known sleep concept on entry to the schedule
window, or the NPC can recall it independently. Active sleep drives the home
and bed goal, one collision-checked cardinal step, door action or posture
transition per simulation tick; no teleport or automatic player control.
Leaving the schedule window can recall Yo, and the routine stands after
rest. Other active thoughts interrupt the goal. Initial local navigation is
greedy and may report blocked; complex obstacle routing is deferred. No
wall-clock driver or native NPC animation added by this increment.

## Life pressure and temporary thoughts (schema 16)

Life adds thirst, fatigue and disease references alongside hunger/health. Explicit simulation clock and per-body physiology ticks use provisional 0..100 need values; 70 introduces/promotes a subject, 40 releases the influence (hysteresis). Multiple sources may hold one unique stack entry; existing permanent knowledge is never deleted by release. Newly introduced temporary entries vanish when the last influence ends; Yo is never removed. Explicit timed influences expire at simulation minute, or a condition is released explicitly. All changes retain before/after in Time ledger indexed by Mind and subject. No wall-clock loop, physiological rate model, disease progression, food/water actions or spell authorization yet. Diseases are references only. Life fatigue can preserve a sleep goal beyond the scheduled window. The operator drives time and physiology in this increment.
