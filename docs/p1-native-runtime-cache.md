# Native runtime cache policy

The former warm-cache proposal is suspended under #38 and #41. P0 and P1
build from pinned source in private staging. Existing binary and stage caches
lack corresponding-source receipts. Neither workflow restores or saves them.
See [build storage and recovery](build-storage.md) for verified download
reuse, limits and cold-build instructions.
