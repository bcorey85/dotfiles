---
type: "Change"
change_type: "fixed"
title: "Handle git-ignored docs/plans in refactor_flow, adr_flow, and phase_start"
description: "Make refactor_flow branch-prep, adr_flow status, and phase_start --resume handle git-ignored docs/plans folders instead of assuming plans are committed in git."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T15:38:08-06:00"}
seq: 11
kind: "fix"
components: ["script/refactor-flow", "script/adr-flow", "script/phase-start"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_phase_start.py::PhaseStartTest.test_resume_after_ticking_a_git_ignored_plan_starts_a_new_record_at_head"
---

## Change

- `claude/.claude/skills/refactor/scripts/refactor_flow.py`: when `branch-prep` finds no plan in the branch diff and `docs/plans` is git-ignored, print a `Plan structure was not read` note under `## Plan-required structure`.
- `claude/.claude/skills/adr/scripts/adr_flow.py`: in `status_for_unresolved_argument`, allow a deleted git-ignored plan folder or ticket key to reach `adr: done` when `docs/plans` is git-ignored and its ADR is committed in `docs/decisions/`.
- `claude/.claude/scripts/code/phase_start.py`: snapshot done phases of git-ignored plans under `docs/plans/` in `start.json` (`plan_done`) and check them on `--resume` so a phase tick resets the start record at `HEAD`.

## Evidence

Unit tests added in `tests/scripts/test_refactor_flow.py`, `tests/scripts/test_adr_flow.py`, and `tests/scripts/test_phase_start.py` verify all three behaviors in a repo that ignores `docs/plans/`.

## Result

In repos that git-ignore `docs/plans/`, `refactor_flow.py branch-prep` explicitly notes when plan structure was not read, `adr_flow.py status` reaches `adr: done` after `/adr` finishes, and `phase_start.py --resume` detects ticks in git-ignored plans.

## Watch

-

## Back-out

Revert the commit on `fix/git-ignored-plan-scripts`.
