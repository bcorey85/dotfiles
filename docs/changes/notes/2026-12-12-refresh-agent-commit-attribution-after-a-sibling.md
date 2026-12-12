---
type: "Change"
change_type: "fixed"
title: "Refresh agent commit attribution after a sibling worktree push"
description: "A push in a sibling worktree refreshes the recap there even when another checkout already appended the shared commit fact."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:40-06:00"}
seq: 25
kind: "fix"
components: ["script/branch-facts"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_push_branch.py::PushBranchCli.test_commit_and_push_to_a_sibling_worktree_refreshes_agent_attribution"
---

## Change

A push in a sibling worktree refreshes the recap there even when another checkout already appended the shared commit fact.

## Evidence

Focused local command run. Reproducer: `tests/scripts/test_push_branch.py::PushBranchCli.test_commit_and_push_to_a_sibling_worktree_refreshes_agent_attribution`.

## Result

A push in a sibling worktree refreshes the recap there even when another checkout already appended the shared commit fact.

## Watch

-

## Back-out

-
