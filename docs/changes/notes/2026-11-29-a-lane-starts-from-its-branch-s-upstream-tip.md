---
type: "Change"
change_type: "fixed"
title: "A lane starts from its branch's upstream tip"
description: "herdr-worktree starts a lane from the upstream tip when the branch is behind it, and refuses a branch that is both behind and ahead."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T03:45:39-06:00"}
seq: 3
kind: "fix"
components: ["script/herdr-worktree"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_herdr_worktree_base.py::HerdrWorktreeBaseTest::test_a_lane_from_a_branch_behind_its_upstream_starts_from_the_upstream_tip"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

With no `--base` and the base still HEAD, `herdr-worktree` fetches the branch's upstream. A branch behind it starts from the upstream tip, and one line gives the count. A branch both behind and ahead is refused; the message gives both counts and names `--base <upstream>` and `--base HEAD`.

## Evidence

A fork once based a lane on a local branch 117 commits behind its upstream. The lane was cut again and a remote branch was left over, at about 0.9M tokens. The test fails against the old script.

## Result

85 tests pass in test_herdr_worktree.

## Watch

Read the next refusal in a lane start: both counts match `git rev-list --count`.

## Back-out

Revert the Phase 2 commit; `base-gap.bash` goes away with it.

