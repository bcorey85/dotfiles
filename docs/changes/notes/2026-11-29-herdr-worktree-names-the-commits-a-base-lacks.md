---
type: "Change"
change_type: "fixed"
title: "herdr-worktree names the commits a base lacks"
description: "herdr-worktree prints how many commits of origin's default branch an explicit base lacks, and still creates the worktree."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T03:45:39-06:00"}
seq: 4
kind: "fix"
components: ["script/herdr-worktree"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_herdr_worktree_base.py::HerdrWorktreeBaseTest::test_base_lacking_default_branch_commits_prints_count_and_base_and_creates"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

An explicit `--base` must resolve. `herdr-worktree` fetches origin's default branch and prints one line with the count and the base when the base lacks commits of it, then goes on. It prints nothing when the base holds them all, and one line when it cannot compare.

## Evidence

Two lanes were branched off a base that lacked a commit on the default branch; CI failed on 9 tests, and each lane needed a merge, a push and a second run, at about 1.25M tokens each. The test fails against the old script.

## Result

85 tests pass in test_herdr_worktree.

## Watch

Read the next lane start with `--base`: the line appears only when the base lacks commits.

## Back-out

Revert the Phase 2 commit; `base-gap.bash` goes away with it.

