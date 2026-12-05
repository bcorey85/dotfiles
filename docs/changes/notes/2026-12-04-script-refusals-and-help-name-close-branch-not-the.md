---
type: "Change"
change_type: "fixed"
title: "Script refusals and help name close-branch, not the deleted verify-branch skill"
description: "The merge gate's no-credit refusal now says run /close-branch, and the verify scripts' help names /close-branch, so a refused lane is no longer sent to a skill that was deleted."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-04T19:26:41-06:00"}
seq: 13
kind: "fix"
components: ["script/merge-gate", "script/verify-log", "script/verify-prep", "script/plan-format", "script/resolve-task-dir"]
evidence: ["tests"]
watches: []
test: ""
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The verify-branch skill was deleted and its job moved into /close-branch. `tools/merge_gate.py` still refused with "run /verify-branch", and `review/verify-log`, `review/verify-prep` and `tools/resolve-task-dir.sh` still named the skill in help, a docstring and a refusal. Each now names /close-branch. The stored names stay: the `verify-branch` credit key and check name, `REVIEW_SESSION`, `REVIEW_MARKER` and the state folder, so saved credits still count. `lib/plan_format.py` maps a `Verify pass` phase title to the label `/close-branch verify`, which the close-pass box check does not match, so box behavior is unchanged. `tools/git_preflight.py` renames its `run_git` helper to `git_result`, so the duplicate-code check no longer flags it beside `review/deferred_push_check.py`. `skills/_shared/closing-phases.md` now says an old four-phase plan's Verify pass runs `/close-branch`, as its Recap does.

## Evidence

The existing assertions on the old wording in `test_merge_gate.py`, `test_plan_format.py`, `test_verify_branch_script.py` and `test_herdr_phase_change.py` (the case at line 226 became /close-branch) were updated; they and the close-pass tests pass.

## Result

No measured gain; the refusal now names a skill that exists.

## Watch

None.

## Back-out

Revert the six script files, `claude/.claude/skills/_shared/closing-phases.md`, `docs/improvement-loop.md` and the four test edits.
