---
type: "Change"
change_type: "fixed"
title: "Suites-on-GitHub skip reads the repo's own test workflow"
description: "full_check's suites-on-GitHub skip and round_cap_coverage's CI read use github_run.workflow_for, so agent-evals' suite.yml counts; dead helpers and suite_receipt re-exports are gone."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T08:54:44-06:00"}
seq: 9
kind: "user-rule"
components: ["script/full-check", "script/review-driver"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_full_check.py"
asked: "2026-12-07: do the push-gate close-pass follow-ups (#189) items 1, 2 and 6"
proof: []
unmeasured: "No agent-evals run with the setting on yet; the next lane there shows whether the local check is skipped."
---

## Change

full_check reads workflow presence and round_cap_coverage reads the CI run through github_run.workflow_for, so a repo whose suite runs in suite.yml gets the skip. notes_paths.target_notes_entries, which nothing called, is deleted, and the one-caller git_commit_calls.commit_read_steps pass-through is folded into git_commit_dirs. land_lane and its test read RECEIPTS_FILE and the receipt errors from lib/suite_receipts; tools/suite_receipt.py no longer re-exports them.

## Evidence

#189 close-pass findings, checked against callers on 2026-12-07.

## Result

Changed test files pass: 419 tests in 9 files, 0 failed; lint clean.

## Watch

-

## Back-out

Revert this commit.
