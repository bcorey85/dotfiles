---
type: "Change"
change_type: "fixed"
title: "review_core reads renamed files as plain paths"
description: "review_core reads the changed files through review_loop_plan.base_scope and review_loop_scope_guard.paths_differing_from_head, which pass --no-renames -z, so a renamed file reads as a delete and an add with plain paths."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T15:27:41-06:00"}
seq: 24
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest::test_renamed_file_reads_as_the_plain_new_path_in_the_diff_summary"
asked: ""
proof: []
unmeasured: "found by the /close-branch review of this branch; no run has hit a rename yet."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review_core.py` reads the changed files through `review_loop_plan.base_scope` and the stray-file guard through `review_loop_scope_guard.paths_differing_from_head`. Both pass `--no-renames -z`, so a rename gives the new path as a plain path and the old one as a delete.

## Evidence

None: the /close-branch code-reviewer found that a rename gave `old => new` path text that the parsers took as one path.

## Result

Not measured.

## Watch

None.

## Back-out

Go back to review_core's own git calls for the numstat, name-status and guard name-only reads.
