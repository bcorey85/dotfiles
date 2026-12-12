---
type: "Change"
change_type: "fixed"
title: "Preserve agent merge ownership through rebases"
description: "Branch recaps follow agent merges through rebases without crediting incoming merges with the same patch."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T12:02:59-06:00"}
seq: 37
kind: "fix"
components: ["script/branch-facts", "script/log-branch-row"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_branch_facts.py::BranchFactsTest.test_recap_does_not_credit_the_upstream_merge_with_the_same_patch"
---

## Change

The hook records the original merge even when the same command rebases it. Recaps count the recorded SHA first, then use the branch reflog and Git's preserved merge metadata to identify unambiguous replays, rather than matching merge patches.

## Evidence

census: CLI regressions cover matching upstream merge patches, a merge and rebase in one call, changed patch context, and an empty merge diff.

## Result

Replayed agent merges still count when their diff changes or is empty. Incoming merges and replayed user side commits do not gain agent credit.

## Watch

-

## Back-out

-
