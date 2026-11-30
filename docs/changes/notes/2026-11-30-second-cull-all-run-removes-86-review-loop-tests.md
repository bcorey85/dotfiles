---
type: "Change"
change_type: "removed"
title: "Second cull-all run removes 86 review loop tests"
description: "The review loop script test file drops from 514 to 428 tests after the second cull-all run, on the user's yes to a shown list."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T11:45:37-06:00"}
seq: 5
kind: "user-rule"
components: ["script/review-loop-script"]
evidence: ["user rule", "tests"]
watches: []
test: ""
asked: "2026-11-30: the user approved deleting the 86 listed tests of the 285 judged in the review loop script test file"
proof: []
unmeasured: "The 59 minor cuts were judged by reading, with no mutation run. The 94 tests at lines 6711 to 7801 of the file before the cut were not judged."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`tests/scripts/test_review_loop_script.py` loses 86 tests: 27 whose behavior another kept test covers, and 59 for rare or low-cost failures. The constant `FIXTURES` went with its last user. No product code and no other test changed. The minor cuts leave unchecked:

- an extra coder, reviewer or lint pass, or an extra repeat ask or repair
- the label and the wording of a stop, and which of two problems a blocker names
- how a long, multi-line or folded item list is shown to the coder, and when a needless `issues.txt` is written
- packet lines: why no test command ran, that the diff is unverified, why the named tests did not run, the log that a setup-fault line names
- the named-test budget of an autofix rerun, and a false stop on a red that formatting clears
- the base run's trees, its gate environment, its reuse per command, and its worktree after a SIGTERM
- a formatter that only the check command turns on, and a formatter that changes nothing or leaves the failure
- an overriding test command around a setup fault
- a fix on a plan line no ruling covers becoming an ask to the user
- the finding id of a refile that shares a title
- rare report shapes: claims listed after an ask, nested tagged bullets, a tag on a line the parser did not take, a finding with two class tags, an ask with an empty question or change, a nit with no file line, a stray cause line
- which reviewer a test file goes to, and what the size bar counts
- malformed user-ruled lines, and the mark on an unruled finding in a run with no ruling
- a repeat of one plan impact, and two findings that share only a path
- prose read as a check command, which of several registered sessions a child session is named after, and the test reviewer's strategy line
- files the check itself made or rewrote, the fix-round count of a one-round run with no later pass, and a usage row with telemetry off

## Evidence

The user asked for a cull of the review loop tests. `test-intent-reviewer` judged 285 tests of the file at e454d6b66. The list with each survivor or lost check is `~/dev/evals/test-cull-all-1130b/proposed.md`.

## Result

39 covered claims went to a mutation run: 27 stood and 12 moved to keep. Every remaining test is byte-identical. The file passes: 514 tests in 74.3 s wall and 238.9 s summed before, 428 tests in 62.0 s and 208.4 s after.

## Watch

An escape in one of the unchecked areas above.

## Back-out

Restore the tests from the parent commit.
