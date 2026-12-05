---
type: "Change"
change_type: "fixed"
title: "Replace stale /verify-branch instructions with /close-branch"
description: "Replace stale user-facing /verify-branch instructions with /close-branch in merge_gate.py, plan_format.py, verify-prep, verify-log, and resolve-task-dir.sh while keeping persisted ledger/state keys unchanged."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T23:45:30-06:00"}
seq: 24
kind: "fix"
components: ["script/merge-gate", "script/plan-format", "script/verify-prep"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_merge_gate.py::MergeGateTest::test_no_credit_fails_verify_branch_check"
---

## Change

- Updated user-facing `/verify-branch` instructions to `/close-branch` in:
  - `claude/.claude/scripts/tools/merge_gate.py` (`RUN_VERIFY_BRANCH`, `NO_CREDIT_DETAIL`, docstring)
  - `claude/.claude/scripts/lib/plan_format.py` (`Verify pass` closing skill mapping)
  - `claude/.claude/scripts/review/verify-prep`, `claude/.claude/scripts/review/verify-log`, `claude/.claude/scripts/tools/resolve-task-dir.sh`
- Kept persisted on-disk/ledger identifiers (`source=verify-branch`, `STATE_ROOT / "verify-branch"`, `REVIEW_SESSION`, `VERIFY_BRANCH` check key) intact.
- Updated matching assertions in `tests/scripts/test_merge_gate.py`, `tests/scripts/test_plan_format.py`, and `tests/scripts/test_verify_branch_script.py`.

## Evidence

- `/verify-branch` was retired and replaced by `/close-branch`, which runs `verify-prep` and `verify-log` directly, so `merge_gate.py` and `plan_format.py` were pointing sessions at a removed skill.

## Result

`merge_gate.py` now tells callers to `run /close-branch`, and `plan_format.closing_skill("Verify pass")` returns `"/close-branch"`.

## Watch

None: covered by deterministic unit tests in `test_merge_gate.py`, `test_plan_format.py`, and `test_verify_branch_script.py`.

## Back-out

Revert the wording replacements in the 5 scripts and 3 test files.
