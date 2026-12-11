---
type: "Change"
change_type: "fixed"
title: "Audit review lane reads escapes and plans from their files, not retired ledger queries"
description: "The audit review lane's planning-denominator and escapes steps read the escape and plan log files; they no longer call the retired ledger readers or a --recall output no script prints, and the steps run 1a-1d with no gap."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T07:48:01-06:00"}
seq: 4
kind: "fix"
components: ["skill/audit"]
evidence: ["census"]
watches: []
test: ""
queue: "293"
---

## Change

`claude/.claude/skills/audit/review.md`: step 1e (now 1d) read `ledger query` over `spec_run` and took its numerator from a `--recall` output that no script prints; step 2's Escapes bullet read `ledger query` over `review_escape`. Both now read the plans and escapes files, and the numerator is the `gate_missed=eng-spec` rows from the recall step's missed side. Step 1d is renumbered 1c, so the steps run 1a to 1d. The smell-never-firing row now points at `SMELL_MIN_ADDED_LINES` in `scripts/review/review_core.py`, where the trigger lives, not at `review_loop_plan.py`.

## Evidence

census: bc1a2e12d moved the audit lanes from ledger reads to the jsonl files; `rg -- --recall` finds no toolkit script that prints it; `review_loop_plan.py` holds no smell size trigger.

## Result

No step of the lane reads the ledger. The writers still send escape, scan and plan rows to an installed ledger, so on such a machine those files are partial and the lane reports their numbers as partial.

## Watch

-

## Back-out

Revert the review.md hunks for steps 1d and 2 and the smell row.
