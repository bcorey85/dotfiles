---
type: "Change"
change_type: "changed"
title: "review_driver with no --base reviews every change since the last reviewed commit on the branch, else the whole branch"
description: "review_driver with no --base now starts from the newest branch commit whose tree a recorded review credit matches, else the branch's merge base with the default branch, else HEAD; uncommitted work is always reviewed."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-08T19:37:50-06:00"}
seq: 9
kind: "fix"
components: ["script/review-driver"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_no_base_after_a_credited_review_reviews_only_the_commits_since_the_reviewed_commit"
asked: ""
proof: ["2026-12-08, collapse/review-driver-scope: review_driver.start_base with no --base printed `No --base was given: reviewing every change since bb2219986964bcce54db571200260c6cb090dad3, the branch's merge base with the default branch (the whole branch).`"]
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`scripts/review/review_driver.py`:

- With no `--base`, `start_base` picks the newest first-parent branch commit whose tree a recorded credit matches (`review_credit.last_reviewed_commit`), else the branch's merge base with the default branch (the whole branch), else HEAD. Uncommitted work is always reviewed.
- When the newest reviewed commit cannot be folded because of a merge conflict, the driver falls back to the merge base and prints why.
- The clean-tree helpers `default_base` and `clean_tree_base` are removed, and `--base` help and `claude/.claude/skills/review/SKILL.md` state the new default.

`scripts/lib/review_credit.py` gains `last_reviewed_commit`; an unused helper is dropped from `scripts/lib/plan_format.py`.

## Evidence

judgment

## Result

A launch with no `--base` after a credited review reviews only what changed since that review, and a launch on a branch with no credit reviews the whole branch. Procedure rule, no meter run (METHOD.md Rule-meter runs): the SKILL.md no-base= line names a step. Proof is one real run on 2026-12-08: review_driver.start_base on this branch with no base printed `review_driver: No --base was given: reviewing every change since bb2219986964bcce54db571200260c6cb090dad3, the branch's merge base with the default branch (the whole branch).`

## Watch

None set.

## Back-out

Revert this commit.
