---
type: "Change"
change_type: "fixed"
title: "merge_gate_revert reads the main checkout from the merge's history row"
description: "merge_gate records each merge's main checkout in its history row, and merge_gate_revert reverts in that checkout; DEFAULT_MAIN is gone."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T23:56:13-06:00"}
seq: 15
kind: "fix"
components: ["script/merge-gate"]
evidence: ["review"]
watches: []
test: "tests/scripts/test_merge_gate_revert.py::MergeGateRevertTest.test_revert_without_main_uses_the_checkout_the_merge_row_records"
queue: "344"
---

## Change

`claude/.claude/scripts/lib/merge_gate_state.py` `record_merge` writes the main checkout into the merge row, and `newest_unreverted_merge(main)` passes over rows of another checkout. `claude/.claude/scripts/tools/merge_gate_revert.py` drops `DEFAULT_MAIN`: `--main` is optional and the revert runs in the row's checkout; an old row with no checkout stops and asks for `--main`.

## Evidence

review

## Result

A revert after an agent-evals lane landed through the gate runs in the agent-evals checkout, not in ~/dotfiles. Four new merge_gate_revert tests pin the revert in the row's checkout, the pass over another checkout's row, the stop of a legacy row with no checkout that asks for `--main`, and a legacy row with `--main` given.

## Watch

-

## Back-out

Revert the commit.
