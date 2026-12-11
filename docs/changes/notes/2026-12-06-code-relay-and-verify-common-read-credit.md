---
type: "Change"
change_type: "changed"
title: "code_relay and verify_common read credit"
description: "code_relay and verify_common read review credit only; verify_common.find_base resolves through review_credit's base-ref resolver."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T23:11:48-06:00"}
seq: 42
kind: "fix"
components: ["script/code-relay", "script/verify-branch"]
evidence: ["tests"]
watches: []
test: ""
---

## Change

- `scripts/code/code_relay.py`: the unreviewed-edit relay note keys on review credit rows and `check_credit(target=None)`; a tree that cannot be fingerprinted still relays.
- `scripts/review/verify_common.py`: the verify carry-forward reads `check_credit`; `find_base` folds onto `review_credit.default_base_ref` and keeps its override and error text.
- `tests/review_gate_unchanged.py` watches `credits.json`.

## Evidence

tests

## Result

Both readers clear on the credit record alone, and the toolkit has one base-ref resolver.

## Watch

-

## Back-out

Revert this commit; both readers return to the saved-HEAD stores.
