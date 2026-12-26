# Workbench P0-A2 / P0-B1

Refs #35. Stock acceptance trace schema 2 separates normalized fixture input
sample frame from observation frame. Bridge evidence records the exact
ordinary/direct ledger identities (redacted to identity family) for legacy
stock fixture requests, not inferred commits from revision movement.
Screenshot hashes and bridge sequence tie captured files to their checkpoints.
No live session replay, no changes to production TV scripts.

Existing deterministic map13 adapter-double regressions in
test_stock_hook.rb cover seated A arbitration and portal transfer buffering;
test_controller_lifecycle.rb covers face/D-pad isolation. These are not actual
native runtime acceptance. A new map13 native fixture, exact cadence/setup
request families and correlation to guest application remain pending.

Read-only inspection starts with
`python -m imago_engine.workbench_cli --world /path/to/existing.db`.
It uses a single read transaction and SQLite mode=ro without invoking World or
migrations; returns bounded counts and revision/event summaries. It is local
operator tooling only; typed MCP and browser authorization remain pending.
No provider activation or deployment.
