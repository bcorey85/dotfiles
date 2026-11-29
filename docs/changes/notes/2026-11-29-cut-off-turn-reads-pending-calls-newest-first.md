---
type: "Change"
change_type: "changed"
title: "cut_off_turn reads pending calls newest first"
description: "pending_calls takes the records from the decided one on and scans for open calls newest first, so three helpers and the search for the decided record by identity go."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T10:43:24-06:00"}
seq: 11
kind: "fix"
components: ["shared/cut-off-turn"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_cut_off_turn.py::CutOffTurnTest::test_the_result_run_stops_at_the_first_record_that_is_no_result"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

pending_calls flipped the newest-first records, then searched them again for the newest end_turn and for the decided record. It now takes the records from the decided one on, scans for open calls newest first, stops at the first real end_turn and reads the answered run from the front. Three helpers are deleted.

## Evidence

Behavior is unchanged: the 50 tests of `test_cut_off_turn.py`, four of them new, pass on the module before and after the change. Each new test fails on one mutation of the new code.

## Result

The pending-call read is shorter and has no search by identity.

## Watch

None.

## Back-out

Revert the commit.
