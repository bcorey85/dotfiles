---
type: "Change"
change_type: "changed"
title: "/fix logs escape rows through review_core.py escape"
description: "/fix logs a user-reported escape for each fixed file once, through review_core.py escape, and states a proposed guard."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T18:53:08-06:00"}
seq: 27
kind: "user-rule"
components: ["skill/fix", "script/review-core"]
evidence: ["user ruling"]
watches: []
test: "tests/scripts/test_review_core.py::FixFollowUpTest.test_escape_logs_one_row_for_a_fixed_file_across_reruns"
asked: "2026-12-06: the user ruled that /fix escape logging comes back on review_core."
---

## Change

New `review_core.py escape --state F --escape "file=..|class=..|severity=..|gate_missed=..|guard=..|desc=.." [--lane L]` logs one `log-escape` row per file a finding of the loop fixed, skips a file already logged or not fixed, and skips all on a blocker, as old `review_fix.py escape` did. /fix step 2 runs it on a done result, picks `guard` from escape-ratchet.md and states a proposed guard in its closing line. Issue #107. escape-ratchet.md's consumer list names `/fix` again.

## Evidence

user ruling

## Result

The test logs one row across two runs.

## Watch

-

## Back-out

-
