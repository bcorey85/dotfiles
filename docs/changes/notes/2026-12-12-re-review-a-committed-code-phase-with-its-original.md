---
type: "Change"
change_type: "fixed"
title: "Re-review a committed code phase with its original scope"
description: "An explicit phase re-review uses the saved phase base and the same reviewer selection as /code."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T13:22:31-06:00"}
seq: 39
kind: "procedure-rule"
components: ["skill/review", "agent/review-loop"]
evidence: ["reproduction"]
watches: []
asked: "2026-12-12: The user approved issue 338 to retain phase reviewer selection after commit."
proof: ["2026-12-12: In a temporary Git checkout phase_start.py --phase plan.md 1 and plan_edit.py review-base plan.md 1 printed 5c8709517b919aeabd42db822c1e04b15675889e before and after the phase commit. The diff named plan.md and test_app.py. Phase 2 returned 02ff15a3606c63966947aa74625ba90a5726fd05 and its diff named plan.md and readme.md. A close pass was refused."]
queue: "338"
---

## Change

`claude/.claude/skills/review/SKILL.md` accepts `/review plan=<path> phase=<N>` for a committed `/code` phase. `claude/.claude/scripts/code/plan_edit.py review-base` checks the saved run and returns its base. `claude/.claude/skills/_shared/review-loop.md` uses phase scope: only the test reviewer when a test changed, otherwise no reviewer. The full check and credit steps still apply.

## Evidence

Issue #338: a post-commit re-review used standalone reviewer selection even though the original phase review used only the test reviewer.

## Result

The Git walkthrough recovered the original base for a phase with tests and one without. A dirty tree, a later commit, a different phase and a closing phase stopped the lookup. Plain `/review`, `base=` and `/close-branch` retain their existing scopes.

## Watch

Use this route only for the saved, ticked phase on a clean checkout with one ordinary commit directly on the phase base.

## Back-out

Revert this change. The original `/code` review and phase tick need no migration.
