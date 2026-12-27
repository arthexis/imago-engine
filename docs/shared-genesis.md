# One apartment, two clients

Run from the repository root on Linux with Ruby 3.3 and Python 3.12.

```sh
python3.12 -m venv /tmp/genesis-venv
source /tmp/genesis-venv/bin/activate
python -m pip install evennia==6.1.0
bash probes/shared/check.sh
```

The script creates a disposable Evennia game and runs its command test
harness. No listeners or graphics are required. The test logs in a test
session, calls the two character commands, and drives the real RGSS
ImagoContextClient in a separate Ruby process with a silent audio sink.
It exercises the map13 protocol, not rendering, keyboard input or a TV.
The command harness supplies parsed arguments and captures messages.
No chat, telnet or public server is started.

## Local pilot

For an interactive adapter, create a new private directory with mktemp -d
and use a **nonexistent** child as ROOT. Run
`python -m probes.shared.host "$ROOT"` in a terminal. Keep stdin open.
The host seeds a new apartment with the resident at the entrance and runs
the period stride and minute schedule independently of either client.
Tests use --manual and the operator command tick for deterministic strides.
Map pulses only refresh the view. End the host with EOF and discard ROOT.
Never point this pilot at a saved game.

* Connect the map13 client to ROOT/map. For a protocol console run
  `ruby probes/shared/map.rb "$ROOT/map"`. Enter one line per command.
* In a dedicated local Evennia game make this repository importable as
  in check.sh. Add CmdLook and CmdFill from probes.shared.commands via
  self.add(...) after super().at_cmdset_creation() in CharacterCmdSet.
  Configure GENESIS_ROOT as the absolute ROOT/mud path, GENESIS_ACCOUNT
  as the single trusted test account's numeric primary key and
  MULTISESSION_MODE = 0. Evennia handles login, sessions and chat.
  The only projection commands are `look` and `fill jug`.
* Send `sync`, wait for the knock, then `pulse`, `menu door.entrance`,
  `choose visit_request`, `choose visit_fetch`, and `look inventory`.
  Compare with Evennia look. Move with `move left` three times and
  `move down` three times through the kitchen opening. If the clock
  changed the revision, refresh and inspect before deciding what to do.
* Type `handoff` at the host. This one-way operator claim requires the
  loan and an accessible source. The original NPC fixture controller
  used by map13 is replaced by a player binding. The map can now only
  sync, pulse and look. Use `look` then `fill jug` in Evennia. Compare
  `look inventory` in Ruby and `look` in Evennia for neighbor.jug with
  15 portions and 57 remaining at the source.

Both adapters and the filesystem owner are trusted. Keep private mailboxes
local and never expose them to players. The text capability is per fixture.
A session stores only a transient observation cursor. Every look rebuilds
from the authorized actor view. The host serializes requests, uses the
existing gameplay ledger for one fill per loan and accepts no actor IDs or
arbitrary intents from text. A lost confirmation requires a fresh look.
No action is sent on reconnect. Restarting the host creates a new fixture.
The pilot supports one text session and one map runtime, with no durable
client replay or replacement of a disconnected Ruby process.

The only test dependencies added are the external Evennia test environment
and its dependencies. No donor game data, binaries, recordings or private
fixtures are required or uploaded by the shared test workflow.
