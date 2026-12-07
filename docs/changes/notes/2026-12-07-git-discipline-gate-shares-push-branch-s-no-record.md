---
type: "Change"
change_type: "fixed"
title: "git discipline gate shares push_branch's no-record push decision"
description: "git_discipline_gate rule 8 denies a raw push or PR open from a repo with no review record when push_branch would refuse it."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T13:16:17-06:00"}
seq: 17
kind: "fix"
components: ["script/git-discipline-gate", "script/review-credit"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_git_discipline_gate.py::PushReviewedTreeTest.test_push_is_denied_in_a_repo_with_no_review_record_when_it_changes_code"
queue: "230"
---

## Change

Rule 8 no longer passes every push from a repo with no credit row. It asks `review_credit.unreviewed_push`, the decision push_branch uses, and denies with its reason when the push adds code. A push that does not send the checked-out branch (a deletion, tags only, another branch) passes there. `gh pr create` is judged against the base, not the tracking ref, so a pushed branch with unreviewed code is denied. A push chained after a commit is judged on the work tree; one chained after merge, rebase, pull or cherry-pick is denied in every repo. An unreadable base (no base ref resolves) passes in the gate, which fails open there; push_branch still refuses it. The pinned test that expected a pass in a repo with no record now expects a denial.

## Evidence

incident: the gate let a raw push of unreviewed code through where push_branch refused it (#230, split from #222).

## Result

Gate replay on a copy of a long-lived branch: a raw push of a docs/ commit over its remote copy passes; a raw push of a new branch with code and no record is denied.

## Watch

-

## Back-out

Revert this commit.
