---
type: "Change"
change_type: "fixed"
title: "Keep agent commit credit after a same-command rebase"
description: "Branch recaps retain agent credit when the same command creates and rebases a commit whose patch changes."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T12:15:37-06:00"}
seq: 38
kind: "fix"
components: ["script/branch-facts", "script/log-branch-row"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_branch_facts.py::BranchFactsTest.test_recap_credits_the_commit_created_and_rebased_in_one_call_after_its_patch_changes"
---

## Change

The recap follows recorded commits through unambiguous completed rebases in the branch reflog, even when the rewritten patch differs. It starts looking for a replay only after the recorded commit appears in the reflog, stops tracking it when resolved or dropped, and leaves upstream and unrecorded user commits without replay credit.

## Evidence

census: A CLI regression runs the hooks around one command that commits and rebases onto a base that already contains part of the new change.

## Result

The recap counts the rewritten agent commit as agent work and the rewritten user commit as user work.

## Watch

-

## Back-out

-
