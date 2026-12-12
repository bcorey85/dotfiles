---
type: "Change"
change_type: "added"
title: "Branch facts hooks: agent commits, asks and turn usage per branch"
description: "Hooks record agent commits, asks and per-turn usage in a per-branch facts file."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-11T17:58:43-06:00"}
seq: 15
kind: "fix"
components: ["script/branch-facts"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_branch_facts.py::BranchFactsTest.test_a_commit_made_inside_a_script_between_pre_and_post_is_recorded_with_sha_and_patch_id"
---

## Change

The new hook script telemetry/branch_facts.py appends to the per-branch facts file under the git common dir. It records each non-merge commit an agent Bash call makes (full sha and stable patch id, scripts included), each AskUserQuestion ask, and per-turn token usage per model with start, end and version. A SessionStart sweep recovers the turn of a crashed session. A user commit that an agent rebased, and a commit pulled from a remote (read from the branch's reflog when the same call also commits), are not recorded as agent commits. The hook always exits 0. It prints failures and records them in `_failed.jsonl` when it knows the Git directory. Readers use `lib/branch_facts.py` `read_facts`. Commit and ask facts use `append_fact`; turn facts append to the remembered path so recovery works after worktree removal.

## Evidence

census: the fixtures under tests/scripts/fixtures/hook_events are built from existing real event shapes. There is no live capture for PostToolUse Bash, PostToolUseFailure, AskUserQuestion, SessionEnd or Stop.

## Result

Tests cover a commit made inside a script, a rebased user commit, a swept crashed turn and a tail-only turn read. The same-call fast-forward pull case is covered by the branch-reflog test. The [hook latency note](2026-12-11-branch-facts-hooks-run-in-about-40-ms-per-bash.md) records the before/after timing.

## Watch

-

## Back-out

-
