---
type: "Change"
change_type: "fixed"
title: "Recover branch facts after the originating checkout is gone"
description: "Keep the Git facts directory in transcript checkpoints and use it after worktree removal. Preserve known branches on hook failures and keep the tail pending when an append fails."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:08:20-06:00"}
seq: 15
kind: "fix"
components: ["script/branch-facts"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_branch_facts.py::BranchFactsTest.test_sweep_recovers_a_turn_after_its_worktree_is_pruned"
---

## Change

Keep the Git facts directory in transcript checkpoints and use it after worktree removal. Preserve known branches on hook failures and keep the tail pending when an append fails.

## Evidence

census

## Result

Keep the Git facts directory in transcript checkpoints and use it after worktree removal. Preserve known branches on hook failures and keep the tail pending when an append fails.

## Watch

-

## Back-out

-
