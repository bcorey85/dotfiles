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

Implementation and review-repair packets name the scoped rule read. An incomplete coder report after a denial keeps the check failed; the caller collects both reports before finalizing a shared gate. Stops retain the original scope and outstanding work. Resume applies only the decisions given, verifies changes from independent work, and retains failed checks and completed fix dispositions. Review validates its saved tree before applying a ruling.

## Evidence

User rule. Source inspection traced the implementation handback, repair dispatch, targeted check retries and existing resume paths. The earlier ticket investigation found conflicting instructions, not a confirmed missed or needless interruption.

Independent static review of the candidate identified delivery and ordering gaps. The hand-back hook denies the tool call before it can deliver the report; the foreground final reply can report the hold, but cannot stand in for a passing check. `finish` can print stored denials with exit 0. A changed review snapshot still requires fresh review before a pending ruling may be applied.

## Result

Unshipped candidate; behavior has not been measured. No new gate, agent or report field.

## Watch

Before shipping, compare avoidable interruptions and silent costly choices in both arms. Keep observed rework separate from hypothetical savings. Coordinate the per-phase handback change separately; do not combine this decision rule with #561's test-expectation authority.

## Back-out

The integrated baseline is `ce37508df3595971db116705d12e26758ef782fb`. Reversing only the original seven-file prompt diff (`7c895906c..64c218f88`) in a scratch index restored exactly its `claude/.claude` tree `44788e024cbb61e4a6c02fde68ec6ea05e377222`, retaining the changed-test handback and close-pass duplication rule. This is a source comparison, not proof of what a meter arm loads. Restore only these clauses:

- `claude/.claude/skills/code/SKILL.md`: restore **Files & stops**, **Resume**, the plan-impact introduction and no-AC bullet, Step 3's packet and no-plan instructions, and Step 4's intro, question and gate handling, review inputs, result routing and parallel note. Remove **Tradeoff decisions**.
- `claude/.claude/skills/coder-core/SKILL.md`: restore the role line, delegated-check instruction, no-AC/other-AC rule and `OPEN QUESTIONS` line.
- `claude/.claude/skills/_shared/review-loop.md`: remove the added Step 4 routing and Step 5 post-reply instructions. Restore Step 5's packet, targeted checks and fix dispositions, Step 6's ask handling, and **The result**'s phase-credit condition.
- `claude/.claude/agents/code-fork.md`: restore the feedback instruction. Restore ask/resume routing in `claude/.claude/skills/{review,review-findings,close-branch}/SKILL.md`.

To abandon the candidate, remove its changes relative to the integrated baseline, including the note and corresponding anchors. Keep unrelated changes.
