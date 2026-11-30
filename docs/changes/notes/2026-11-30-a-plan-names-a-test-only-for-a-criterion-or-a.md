---
type: "Change"
change_type: "changed"
title: "A plan names a test only for a criterion or a likely, costly failure"
description: "A plan names at least one test for each acceptance criterion a unit test can check, and any other test only for a failure that is reached in normal use, likely and costly."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T07:51:12-06:00"}
seq: 2
kind: "user-rule"
components: ["shared/plan-format", "skill/eng-spec", "skill/architect-core"]
evidence: ["user rule", "rule meter"]
watches: []
test: ""
asked: "2026-11-30: the user asked for the test bar to reach plans, with at least one test for each ticket criterion that a unit test can practically check"
proof: []
unmeasured: "The architect-core line, the edits to the test-file line, the Test-verified line and the Testing Strategy template line have no scenario of their own. The ticket in the meter was small, and no planted-bug round was run on code built from such a plan."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`skills/_shared/plan-format.md` gives each criterion that a unit test can practically check at least one test, gives one that only an integration or end-to-end test can check that test, and lists one that no test can check under `## Manual only` with the reason. Any other test needs a failure that a person reaches through normal use or a normal state, that is likely and that costs something real. A test checks one behavior, a case table never holds an input the bar leaves out, and an exact value where a rule flips counts as a behavior of its own. The sentence that gave a rule a case table at one layer is gone; each other entry point keeps at most one wiring test. `architect-core` no longer orders a test for every shared helper.

## Evidence

Plans are the source of 40 to 45% of new test lines (finding 2026-11-19). The 2026-11-21 plan test budget was held; this sets a bar by failure, with no count.

## Result

Rule meter PT01 on the final wording and PT01M on master's text, Sonnet, three runs per cell. Both testable criteria had a test, and the log-only helper and the phone criterion had none, in 6 of 6 runs on the new text and 4 of 6 on master's (3 of 3 neutral, 1 of 3 when asked to cover everything). The new text named 4 tests a plan, master's 4 to 9. The test at the exact limit was named in 6 of 6 runs. Two earlier wordings were measured and reworded: with no exact-limit line the plans named 3 tests and left that test out; the next one named it in 4 of 6 runs.

## Watch

Read the tests named per plan in the next weeks, and the escapes with class test-gap at an exact limit.

## Back-out

Restore the case-table bullet and the three template lines of `plan-format.md`, and "exported and tested there" in `architect-core`.
