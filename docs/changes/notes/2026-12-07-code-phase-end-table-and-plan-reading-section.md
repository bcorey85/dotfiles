---
type: "Change"
change_type: "changed"
title: "/code phase-end table and plan-reading section collapse"
description: "/code's phase-end table, step 6 and its Reading a plan section collapse into one line each, and plan change becomes plan impact in /code, coder-core and the phase-end block."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:59:48-06:00"}
seq: 8
kind: "user-rule"
components: ["skill/code", "skill/coder-core"]
evidence: ["user rule"]
watches: ["code-skill-phase-end-collapse-stop-share"]
asked: "2026-12-07: ship the /code phase-end and plan-reading cuts and the plan impact renames unmeasured"
unmeasured: "No rule-meter rule ids exist for these lines. The cuts drop repeated rules: every row of the phase-end table already ended in a STOP, step 6 restated step 2, the Reading a plan section restated coder-core's phase-scoped rule, and one sign-off sub-bullet restated the line above. Shipped unmeasured with the user's approval of 2026-12-07."
queue: ["157", "186"]
---

## Change

`skills/code/SKILL.md`: the six-row phase-boundary decision becomes one line (block C after the last phase, else block B naming the next phase's gate condition); step 6 and the `## Reading a plan` section are cut, and step 2 points at coder-core's phase-scoped rule; the repeated sign-off sub-bullet is cut. `phase-end-block.md` drops the decision-rule numbers, fills Risk from the phase's risk tag, and names its lists plan impacts. `coder-core` says plan impact, and its phase-scoped rule reads `## Testing Strategy` to the end of the file, so `## Plan Deviations` stays in range. `_shared/plan-format.md` points at coder-core's phase-scoped rule.

## Evidence

user rule: the orchestrating session relayed the user's approval to ship these cuts unmeasured on 2026-12-07.

## Result

Unmeasured. The four files the lane measures (loop_transcript.py, code/SKILL.md, coder-core/SKILL.md, fork_write_scope.py) fall from 775 to 689 lines together.

## Watch

`code-skill-phase-end-collapse-stop-share`: the share of code-fork runs that stop holds.

## Back-out

Revert the commit.
