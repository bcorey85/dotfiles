---
type: "Change"
change_type: "fixed"
title: "Exclude fetched rebase ancestry from agent commit facts"
description: "Read the actual onto commit from the branch reflog so fetched ancestors do not count as agent commits."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:08:18-06:00"}
seq: 12
kind: "fix"
components: ["script/branch-facts"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_branch_facts.py::BranchFactsTest.test_fetched_rebase_base_is_not_recorded_as_an_agent_commit"
---

## Change

Read the actual onto commit from the branch reflog so fetched ancestors do not count as agent commits.

## Evidence

census

## Result

Read the actual onto commit from the branch reflog so fetched ancestors do not count as agent commits.

## Watch

-

## Back-out

-
