---
type: "Change"
change_type: "removed"
title: "First cull-all run removes 65 review loop tests"
description: "The review loop script test file drops from 579 to 514 tests after the first cull-all run, on the user's yes to a shown list."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T09:47:02-06:00"}
seq: 3
kind: "user-rule"
components: ["script/review-loop-script"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-11-30: the user approved deleting the 65 listed tests of the first 200 in the review loop script test file"
proof: []
unmeasured: "The 53 minor cuts were judged by reading, with no mutation run. The other 379 tests of the file were not judged."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`tests/scripts/test_review_loop_script.py` loses 65 tests: 12 whose behavior another kept test covers, and 53 for rare or low-cost failures. The helper `coder_models_of_a_fix_run` and the constant `PLAIN_ASK` go with them. No product code and no other test changed. The minor cuts leave unchecked: rare git failures, some put-back naming, some hand-back fields, the coder-model and reviewer-model header wiring, duplicate listings, a session-accepted plan-drift item that is held or filed again, a fix-first run that calls a reviewer it was not asked for, a blank finding text that reaches the coder, the plan lines in the loop brief, the narrowing of the full check, formatters that run with no time left, `ci_run` set with no header, extra judge calls, leftover backups, rare malformed replies, and note wording.

## Evidence

The user asked for a cull of the review loop tests. `test-intent-reviewer` judged tests 1 to 200 of 579. The list with each survivor or lost check is `~/dev/evals/test-cull-all-1130/proposed.md`.

## Result

18 covered claims: 12 stood, 6 moved to keep (3 were mutation runs where the survivor did not fail on an assertion or the test to cut did not fail, 2 were ruled by reading a different input shape, 1 by reading a crash). Every remaining test is byte-identical. The file passes: 579 tests in 82.2 s wall and 272.0 s summed before, 514 tests in 77.1 s and 250.7 s after.

## Watch

An escape in one of the unchecked areas above.

## Back-out

Restore the tests from the parent commit.
