# Design Decisions — ask-outcome-row-scope

> Status: 3/3 resolved, by this lane session, 2026-11-28, inside the queue item's Done when.

## Resolved

### 1. Where the logged identity lives
- **Choice:** on the ask entry (`row_identity`), put on every packet ask by the loop.
- **Reasoning:** every ruling path already passes the ask entry to one writer, so no ruling script's behavior changes.
- **Alternatives rejected:** read the ask row back from the ledger (the ledger is optional); align the scopes of the loop and the ruling scripts (the ask can be ruled by another session with its own context).
- **Trade-off accepted:** asks in packets from before the change keep the old behavior.

### 2. Pass kind, not review_round, on run rows
- **Choice:** the existing ledger field `source` with `round`, `last-pass`, `fix-diff`.
- **Reasoning:** the item allows a pass kind; review_round on a reviewer's row always equals iter, and the ledger refuses an unknown field.
- **Alternatives rejected:** a new ledger field (another repo).
- **Trade-off accepted:** the over-cap watch must read `source`, which is a later agent-evals change.

### 3. Plan review blocker: asks with no ask row (gate coder)
- **Choice:** every packet ask carries the loop run's identity, not only those with a logged row.
- **Reasoning:** the dominant row shape (standalone, gate other) is coder-gate asks, logged late under the ruling run's context.
- **Alternatives rejected:** identity from logged rows only, which leaves that shape wrong.
- **Trade-off accepted:** none; it needs no stop-row change.

## Direction & Constraints

- `review_asks.py`, `review_fix_asks.py` and `handback_store.py` stay untouched; `phase_asks.py` and `review_fix.py` change only in the lines that the spec's Plan Deviations names.
- The research was done in the lane session from the ledger and code, so no goal-blind research or architect ran.
