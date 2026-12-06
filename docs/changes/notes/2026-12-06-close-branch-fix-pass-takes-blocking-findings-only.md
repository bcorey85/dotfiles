---
type: "Change"
change_type: "changed"
title: "Close-branch fix pass takes blocking findings only and drops the medium/low gate rerun loop"
description: "Scope /close-branch Step 3 to blocking findings only (deferring non-blocking items to one follow-up item), restrict Step 4's fix-diff gate to checking whether those fixes hold, and allow verify-log to log non-blocking findings as deferred."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T16:18:03-06:00"}
seq: 11
kind: "structured"
components: ["skill/close-branch", "script/verify-log", "script/verify-prep"]
evidence: ["rule-meter", "tests"]
watches: []
test: "tests/scripts/test_verify_branch_script.py::VerifyLogReviewTest.test_non_blocking_findings_can_be_deferred"
proof: ["2026-12-06-close-branch-blocking-only-step-3-triage-keeps-non"]
unmeasured: "End-to-end multi-agent /close-branch run duration and post-land escape rate on real feature branches."
---

## Change

- Updated `claude/.claude/skills/close-branch/SKILL.md`: Step 3 dispatches only blocking findings (items that lose work, write a wrong record, crash, ship unseen, block normal flow, or regress, plus missing/partial ticket ACs and failing checks) and defers cleanups, smells, nits, stale comments, and out-of-bar test requests to one consolidated follow-up item under `Open items`.
- Deleted Step 4's rerun-after-gate coder loop for medium/low findings: the fix-diff gate checks only whether Step 3 fixes hold and introduces no new blocking defect; on a pass it goes straight to Step 5.
- Updated `claude/.claude/scripts/review/verify-prep` Step 1 instructions and `claude/.claude/scripts/review/verify-log` so non-blocking findings can be logged `actioned=deferred` while `[blocker]` and `ask` findings remain refused from deferral.

## Evidence

rule-meter, tests

## Result

CB03 competing: 8/8 on vs 0/8 off (+100 pts); CB02 competing: 6/8 on vs 4/8 off; `test_verify_branch_script.py` (183 tests) and `tests/lint.sh` pass.

## Watch

-

## Back-out

-
