---
type: "Change"
change_type: "fixed"
title: "Keep changed test guarantees in the coder handback"
description: "The coder reports the previous and current expectation and who authorized the change, without a separate explanation of routine fixture setup."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-13T12:40:19-06:00"}
seq: 8
origin: "user"
kind: "user-rule"
components: ["skill/coder-core"]
evidence: ["user rule", "rule meter"]
watches: []
asked: "2026-12-13: Explain material changes to existing tests and their authority without interrupting routine repairs."
impact: {"metric": "quality", "before": 8, "after": 0, "unit": "missing assertion notes per eight handbacks on each task", "better": "lower", "finding": "2026-12-13-a-focused-why-instruction-separates-changed"}
queue: "561"
---

## Change

In `claude/.claude/skills/coder-core/SKILL.md`, a changed test guarantee gets a WHY at the assertion with the old and new expectations and the decision behind it. A fixture move alone does not. The review-finding instructions keep their scope, caller and documentation checks in fewer words. The coder stays below the existing word cap.

## Evidence

User rule and rule meter.

## Result

Sonnet, competing: on 8/8 off 0/8 on the first task and on 8/8 off 0/8 on the held-out task. All repairs passed in both arms. The measured difference is in the coder handback, not the final phase summary. The comparison used the same compact surroundings in both arms. This branch keeps the measured handback line and review-finding text but restores unrelated wording outside those sections.

## Watch

Intake does not compare assertion changes with the authority cited in WHY. The phase summary has not been measured end to end.

## Back-out

Restore the previous coder handoff and review-finding paragraphs together and refresh their anchors.
