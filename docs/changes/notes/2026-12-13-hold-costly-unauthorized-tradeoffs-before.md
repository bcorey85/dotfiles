---
type: "Change"
change_type: "changed"
title: "Hold costly unauthorized tradeoffs before dependent work"
description: "Keep routine deviations automatic but pause affected work before an unauthorized choice locks in a costly change or defeats the intended outcome."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-13T11:13:38-06:00"}
seq: 6
origin: "user"
kind: "user-rule"
components: ["skill/code", "skill/coder-core", "agent/review-loop", "skill/close-branch"]
evidence: ["user rule", "procedure run"]
watches: []
asked: "2026-12-13: The user directed implementation of a narrow exception to automatic adoption for consequential choices that would be expensive to undo or likely to defeat the intended outcome. Existing approval requirements still bind."
proof: ["2026-12-13 manual handback and resume exercise with synthetic inputs and the real coder_gate.py. Two coder denials survived one shared finish (exit 0). The fork hook denied both a missing review and false completion, but allowed an explicit incomplete stop. The review snapshot stayed stable across the stop write and identified a subsequent independent edit. This checks transport, not agent judgment."]
unmeasured: "The meter can grade a declared next action, not whether contact succeeded before the first dependent edit. It cannot run a frozen matching pair across the implementation, repair and resume paths. No model trials or estimates of prevented rework."
queue: "563"
---

## Change

`claude/.claude/skills/code/SKILL.md` owns the decision rule. Investigate first. Hold only affected work, explain the choice with evidence and a recommendation, and continue independent work. No plan or unchanged acceptance criteria do not authorize an otherwise consequential tradeoff. `claude/.claude/skills/coder-core/SKILL.md` reports it through existing questions and impacts; failing checks grant no authority to change the requirement. `claude/.claude/agents/code-fork.md` applies feedback only to the choices it settles.

`claude/.claude/skills/close-branch/SKILL.md` checks blocking proposals before its first fix pass. `claude/.claude/skills/_shared/review-loop.md` keeps decisions and failed checks open through repairs. `claude/.claude/skills/review/SKILL.md` and `claude/.claude/skills/review-findings/SKILL.md` pass rulings to the loop without changing the saved state before it checks the tree.

## Evidence

Owner direction, caller inspection and a manual run. Previously, a reversible edit could commit the owner to a consequential behavior, and a proposed blocking fix could be taken before checking its scope. This was a conflict in instructions, not an observed rate of missed interruptions.

## Result

In an isolated repository, the check expected a different retention policy. Both simulated coders were denied. `finish` removed the shared gate and printed both failures. The policy stayed unchanged. The fork accepted a stop naming the failure and pending ruling, not a phase-complete claim. With a separate Git index the tree stayed at `1e44c795` across the stop write, then changed to `d165def6` after editing an untracked file. The diff identified that file. No gate or report format changed.

## Watch

The intended two-arm comparison could not measure the requested behavior. A future comparison must observe actual decisions, dependent edits, avoidable interruptions and rework, not just a proposed next action. The separate changed-test reporting rule remains in both versions.

## Back-out

Reverse the seven prompt deltas and their anchor changes relative to `53eff6d860633f915bfde4bd2955e05fa326d2c0`, preserving unrelated edits. The baseline `claude/.claude` tree is `4c4b2e15b05844ab42a5843c9bef63d7871ee4d1`.
