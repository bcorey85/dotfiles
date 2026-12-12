---
type: "Change"
change_type: "fixed"
title: "Count agent-created merge commits in branch recaps"
description: "Branch recaps count merge commits created by agent commands without crediting the history they bring in."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:49:50-06:00"}
seq: 36
kind: "fix"
components: ["script/branch-facts", "script/log-branch-row"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_branch_facts.py::BranchFactsTest.test_agent_pull_merge_counts_only_the_new_merge_as_an_agent_commit"
---

## Change

The branch-facts hook records a newly created merge, but not its fetched or existing history. The recap credits merges by recorded SHA or by an unambiguous rebase replay identified from the branch reflog, including merges with empty diffs. It does not match merge patch IDs.

## Evidence

census: A CLI regression runs the pre- and post-command hooks around a divergent pull, then writes the branch recap.

## Result

The recap counts the pull's new merge as one agent commit and leaves the two existing commits user-owned.

## Watch

-

## Back-out

-
