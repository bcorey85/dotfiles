---
type: "Change"
change_type: "changed"
title: "Close-branch leads the recap with delivered behavior and material surprises"
description: "The existing branch recap opens with the behavior path and uses existing review evidence to surface material surprises."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-13T10:19:49-06:00"}
seq: 5
origin: "user"
kind: "procedure-rule"
components: ["skill/close-branch"]
evidence: ["user preference", "procedure run"]
proof: ["2026-12-13 manual Step 6 opening replay at 9439bb2a5 using the saved plan-check-tree-1129 recap and D34 at 4addeca8a: the silent second-path miss and workaround came before the change map; the omitted test and unrun review were separate. Rendering the current planning-format change led with the saved queue and omitted an empty surprise section. No new reviewer or native Claude trial."]
watches: []
asked: "2026-12-13: The user preferred the recap that surfaced the practical limitation, the evidence and where to read first, then asked to implement that format."
unmeasured: "The meter cannot grade whether this reader finds the recap more skimmable or sees the important consequence unaided. The historical comparison did not measure either outcome."
queue: "560"
---

## Change

In `claude/.claude/skills/close-branch/SKILL.md`, lead the Step 6 recap with delivered behavior or its practical limit and a reading pointer. Use evidence already gathered to explain material surprises, omit them when absent, and separate material test expectation changes from review and verification gaps.

## Evidence

User preference in the [historical recap comparison](https://github.com/bcorey85/agent-evals/issues/560), followed by explicit implementation authorization. The comparison is not a current defect finding or a blind catch.

## Result

The same recap retains all required fields; its opening gives the reader the behavior and consequence before the change map. No new review, sign-off, adoption, or interruption policy shipped.

## Watch

None. No live recap or reader comparison measured.

## Back-out

Restore the prior Step 6 opening and its rule anchor.
