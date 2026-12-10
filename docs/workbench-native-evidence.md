# P0 Workbench — native evidence increment A1

Refs #35. The existing stock VX Ace acceptance runner now records every
reviewed logical fixture input before writing it and correlates its serial,
bridge sequence, canonical revision and native scene/map/position/observation
frame. A timeout or failure before observation leaves an unknown step and
stops the scenario; it is never retried. An observation is not a claim of
transaction causality or physical controller acceptance.

Run the existing private donor fixture in a fresh output directory using
`probes/genesis/run_stock.py`. The existing receipt JSON now includes
`native_trace` (schema 1). A second fresh run may use
`--reference-receipt /path/to/previous/receipt.json` to compare the reviewed
scenario's stable observations. Frame count is diagnostic and excluded from
equality. The reference cannot inject commands or select a live world.
Existing screenshots remain separate. The trace excludes the runtime nonce,
raw mailbox payloads and donor paths. It is bounded to 128 inputs.

Unit coverage runs in geometry CI. Actual stock donor acceptance still needs
the protected private runtime job. The public pinned guest job is not proof
of stock donor or physical TV acceptance.

Still pending: normalized sample frame/phase and terminal request correlation,
map13 scenario fixtures including portal buffering and chair arbitration,
visual digest linkage, reconnect/disconnect scenarios, actual native CI
integration for the stock runner, and all P0-B/C work. No deployment.
