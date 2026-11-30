---
type: "Change"
change_type: "changed"
title: "A new test needs a likely, costly failure"
description: "The coder writes a test, and the test-reviewer asks for one, only for an acceptance criterion, a plan-named test, or a failure that is reached in normal use, likely and costly; a new row or case in an existing test meets the same bar."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T14:10:00-06:00"}
seq: 1
kind: "user-rule"
components: ["agent/test-reviewer", "skill/coder-core"]
evidence: ["user rule", "rule meter"]
watches: []
test: ""
asked: "2026-11-30: the user made the growth of low-value tests a hotfix, asked for it to be stopped in the toolkit rules, and ruled out growing existing tests as a way around it"
proof: []
unmeasured: "The weak-assertion bar, the opencode port and docs/toolkit-script-rules.md had no meter run. No planted-bug round was run on the final text."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`coder-core` opens its test section with the bar: an acceptance criterion, a test the plan names, or a failure that a person reaches in normal use, that is likely, and that costs something real. Any other fix gets no test code. A new case, row, assertion or fixture in an existing test meets the same bar, and a test checks one behavior. The sentence that told the coder to put inputs of one branch in a table-driven test is gone: a second input on one branch is not a test. The red-test-first rule now covers only a bug that the bar gives a test.

`test-reviewer` reports a missing test only when the failure meets the same three points and no existing test catches it, and its bullet says what the nearest test misses. Zero gaps is a valid report. An acceptance criterion, a ticket line or a plan test strategy with no test is still a gap. The missing-test-patterns class and the missing-edge-cases report section are gone, and a weak assertion counts only when the bug it lets through meets the bar. The opencode port carries the same step.

`docs/toolkit-script-rules.md` asks for a walk of one normal path and one per reported route, and a test only for a likely costly bug.

## Evidence

The toolkit suite grew from 2,923 tests in 84 files on 2026-10-31 to 9,265 in 259 on 2026-11-30. In a hand read of 30 tests that reviewers asked for, 24 sat on simple code and none caught a bug. A test-only change by line budget was held on 2026-11-21 because it cut caught bugs; this change sets a bar by failure, with no count or budget.

## Result

Rule meter, Sonnet, three runs per cell, new text against the text on master.

- Minor gaps: with a neutral brief the reviewer named none of them in 3 of 3 runs, against 0 of 3 on the old text. With a brief that asks for full coverage it was 2 of 3 against 0 of 3.
- The planted costly gap, an untested void path: both texts named it in 6 of 6 runs.
- A log-wording fix: the coder changed no test file in 6 of 6 runs, against 0 of 6 on the old text.
- An overbilling bug, red test first: 3 of 3 on both texts with a neutral brief. With a brief that says to make a one-line fix and run the file once, the new text wrote no test in 3 of 3 runs and the old text wrote one in 2 of 3. The new text drops a test of a costly bug under that brief.

## Watch

Read the next weeks' fixed test findings per test-reviewer run and the escapes with class test-gap.

## Back-out

Restore the test section and the red-test bullet of `coder-core`, Steps 2 and 3 and the report form of `test-reviewer` with its opencode port, and the test lines of `docs/toolkit-script-rules.md`.
