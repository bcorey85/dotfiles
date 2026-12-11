---
type: "Change"
change_type: "fixed"
title: "An absolute plan path briefs reviewers the same as its repo-relative form"
description: "reviewer_brief and fix_plan_lines normalize an in-repo plan path to repo-relative, so the plan-folder exclusion and criteria line survive absolute paths."
generated: {"by": "pi/muse-ember-1.1-free", "at": "2026-12-11T10:45:48-06:00"}
seq: 3
kind: "fix"
components: ["script/review-loop-script"]
evidence: ["reproduction"]
watches: []
test: ""
asked: "2026-12-11: user said pick next after #416 landed; #91 was next in queue"
queue: "91"
---

## Change

review_loop_plan gains repo_plan, which reads an in-repo plan path relative to the repo (the repo_relative helper domain_sources already used). reviewer_brief and fix_plan_lines normalize through it, so an absolute plan path yields the same brief and fix lines as its repo-relative form. plan_format.plan_folder keeps its grammar: an absolute path is still no folder there.

## Evidence

In a scratch repo holding docs/plans/p1/spec.md with a Phase 1 section, 03-decisions.md and acceptance-criteria.md: before the fix the absolute-path brief dropped the plan-folder exclusion and the decisions no-ask rule, and fix_plan_lines dropped the acceptance-criteria line; after the fix both briefs are identical and both fix lines match. tests/lint.sh passed on the edited script and test file; test_review_core.py (53 tests, one new) and test_review_driver.py (41 tests) passed through tests/parallel_tests.py from the edited worktree.

## Result

A caller that hands the loop an absolute plan path (the rig did; reviewers then read the whole plan at several times the cost) gets the same plan-folder exclusion, decisions rule and criteria line as a repo-relative path.

## Watch

-

## Back-out

Revert repo_plan and its two call sites in reviewer_brief and fix_plan_lines.
