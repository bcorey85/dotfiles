---
type: "Change"
change_type: "changed"
title: "Hold costly unauthorized tradeoffs before dependent work"
description: "A candidate rule keeps routine plan deviations automatic and holds dependent work for a concrete, consequential tradeoff the user has not authorized."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-13T11:13:38-06:00"}
seq: 6
origin: "user"
kind: "user-rule"
components: ["skill/code", "skill/coder-core", "agent/review-loop"]
evidence: ["user rule"]
watches: []
asked: "2026-12-13: The user directed implementation of a narrow exception to automatic adoption for consequential choices that would be expensive to undo or likely to defeat the intended outcome. Existing approval requirements still bind."
queue: "563"
---

## Change

`/code` and the coder use the same decision rule during implementation and review repair, including runs without a plan and deviations that leave all criteria unchanged. The coder reports the discovery, practical impact and decision needed before dependent work, and continues independent work. Review repair carries the decision through the existing ask and resume path. Routine deviations still proceed and required sign-offs still apply.

## Evidence

User rule. Source inspection traced the implementation handback, repair dispatch, targeted check retries and existing resume paths. The earlier ticket investigation found conflicting instructions, not a confirmed missed or needless interruption.

## Result

Unshipped candidate; behavior has not been measured. No new gate, agent or report field.

## Watch

Before shipping, compare avoidable interruptions and silent costly choices in both arms. Keep observed rework separate from hypothetical savings. Coordinate the per-phase handback change separately; do not combine this decision rule with #561's test-expectation authority.

## Back-out

For the off arm restore the following prompt clauses from `7c895906c`, leaving unrelated changes in place:

- `claude/.claude/skills/code/SKILL.md`: **Resume** (line 33), the plan-impact introduction and no-AC bullet (35, 38), and Step 4b (137). Remove **Tradeoff decisions** and the early-stop instruction under Step 4b.
- `claude/.claude/skills/coder-core/SKILL.md`: the role line (8) and the no-AC/other-AC rule in **PLAN-IMPACT findings** (101).
- `claude/.claude/skills/_shared/review-loop.md`: remove the tradeoff routing after Step 4's plan-impact bullet (184) and the post-reply instructions before Step 5 verification (236). Restore Step 5's targeted-check retry and round disposition (250, 258) and Step 6's ask handling (274–279).

To abandon the candidate rather than run the off arm, revert its commit, including the note and corresponding anchors.
