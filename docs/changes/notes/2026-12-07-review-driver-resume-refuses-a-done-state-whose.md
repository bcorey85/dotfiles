---
type: "Change"
change_type: "fixed"
title: "review_driver --resume refuses a done state whose tree moved on"
description: "review_driver --resume on a credited done state exits 2 when the work tree moved past what the run covered, so it credits no unreviewed tree."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-07T22:05:32-06:00"}
seq: 34
kind: "fix"
components: ["script/review-driver"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_resume_of_a_done_state_refuses_once_the_tree_moved_past_what_it_reviewed"
---

## Change

review_driver `--resume` on a state in phase `done` with a credited ending now checks the work tree before any driver step. When a path that counts for review credit differs from `review_tree` (at the round cap, from both `review_tree` and `accepted_tree`), it exits 2 with "Start a review without --resume" and writes no credit. Other endings, a resume after `review_core.py rule`, an unchanged tree, and a change only to notes paths or `docs/changes/` still work. Which paths count comes from `review_credit.counts_for_credit`. A work tree that cannot be read refuses the resume the same way.

## Evidence

incident: a resume of a done state credited a tree that no review round had seen.

## Result

The test resumes a done state after a change note (credited), then after a code change: exit 2, empty stdout, the refusal on stderr.

## Watch

-

## Back-out

Revert this commit.
