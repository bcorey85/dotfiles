---
type: "Change"
change_type: "fixed"
title: "Fix four git_discipline_gate push-review and refspec-expansion bugs"
description: "git_discipline_gate blocks expanding push refspecs in main checkouts, refuses push chained after merge/rebase/cherry-pick/pull, judges commit&&push on the working tree, and credits standalone review fix commits."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T21:50:32-06:00"}
seq: 16
kind: "fix"
components: ["script/git-discipline-gate"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_git_discipline_gate.py::PushChainedAndExpansionTest.test_chained_commit_and_push_judges_working_tree"
queue: "push-time-review-check-refuses-a-commit-and-push"
---

## Change

Batched four `git_discipline_gate` / `reviewed_tree` fixes:

- Deny a push whose raw refspec holds an unquoted shell expansion (`$VAR`, `$(...)`, backticks) in a main checkout (`check_push_expansion`), closing the runtime-built protected-branch push bypass.
- Refuse a push chained after `merge`, `rebase`, `cherry-pick`, or `pull` in the same repo when HEAD is reviewed, telling the caller to run the push as its own command.
- Judge a chained commit-and-push on the working tree (`reviewed_tree.work_tree_reviewed`) so a reviewed work tree passes in one line while an unreviewed edit is refused.
- Credit a single-parent non-merge HEAD commit in `reviewed_tree.push_review_state` when its own diff against its parent is in `reviewed-trees.json` (standalone review fix commits).

## Evidence

judgment

## Result

All four push-gate edge cases are covered by `PushChainedAndExpansionTest` in `tests/scripts/test_git_discipline_gate.py`.

## Watch

-

## Back-out

Revert the branch commit on `fix/git-discipline-gate-batch`.
