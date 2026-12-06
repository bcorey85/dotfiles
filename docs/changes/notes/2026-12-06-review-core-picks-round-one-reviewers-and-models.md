---
type: "Change"
change_type: "changed"
title: "review_core picks round-one reviewers by the benched rule and models from the agent files"
description: "review_core's first round picks reviewers by the rule it was benched with, written out in review_core.py, and reads each role's model from its agent file."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T15:29:03-06:00"}
seq: 26
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest::test_change_of_forty_added_lines_adds_the_smell_reviewer"
asked: ""
proof: []
unmeasured: "restores the reviewer-pick expression the loop was benched with, word for word; no run compares reviewer picks."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review_core.select_reviewers` uses the rule the loop was benched with, over `diff_summary` (files, new files, lines
added) of the `base_scope` result. Round one splits the code-reviewer into two lensed ones on more than one file with at
least `LENS_SPLIT_MIN_LINES` added lines, and adds the smell-reviewer at `SMELL_MIN_ADDED_LINES` (40) added lines or
with a new file; the test-reviewer joins whenever a changed file's name holds `test` or its path has a `tests` folder.
`review_driver.model_for_role` reads `model:` from the agent file in place of its own table; `--model`, `--review-model` and `--fix-model` still override it.

## Evidence

None: the model table was a second copy of the agent files; the reviewer rule is the benched one, kept as measured.

## Result

Not measured.

## Watch

None.

## Back-out

Revert the `select_reviewers` and `model_for_role` hunks.
