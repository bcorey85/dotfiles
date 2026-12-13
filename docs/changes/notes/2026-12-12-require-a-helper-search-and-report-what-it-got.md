---
type: "Change"
change_type: "changed"
title: "Require a helper search and report what it got right or wrong"
description: "Coders and reviewers must use helper discovery during the trial and report useful leads, false positives, known misses or incomplete coverage separately from findings."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T18:16:41-06:00"}
seq: 49
kind: "procedure-rule"
components: ["script/refactor-flow", "skill/coder-core", "skill/code", "agent/review-loop", "agent/smell-reviewer", "skill/review", "skill/review-findings", "skill/refactor", "skill/close-branch"]
evidence: ["procedure run", "user ruling"]
watches: []
asked: "2026-12-12: The user required trial use of duplicate-helper discovery with an explicit caution about reliability and feedback on both successes and failures."
proof: ["2026-12-12: Ran refactor_flow.py helpers -- claude/.claude/skills/refactor/scripts/refactor_flow.py on the edited toolkit. It returned six neighbors for two additions, the reliability warning and a HELPER TRIAL reporting instruction; land_lane.py:583 lands branches, not a helper lookup.", "2026-12-12: Git walkthrough of helpers, helpers --base main and branch-prep --base main. app/view.py:3 matched app/stock.py:1, a different zero boundary was one edit away, and app/cart.py:1 produced no candidates for a repeated accessor. The batch containing an empty package file kept the valid match and reported incomplete. A malformed Python file gave the parse warning; a missing-only request exited 1."]
queue: "503"
---

## Change

`claude/.claude/skills/refactor/scripts/refactor_flow.py` adds a read-only `helpers` command over the same work-tree diff and shape scanner as branch preparation. It selects changed sites by literal path, searches the repo for neighbors and returns one reporting instruction. `branch-prep` uses the same instruction with its existing results. The command does not run jscpd, start a review, install a hook or write a report into the project.

`claude/.claude/skills/coder-core/SKILL.md` calls it after independent search on Python, TypeScript/TSX, Rust and SQL edits. `claude/.claude/skills/code/SKILL.md` keeps the lookup when a hook owns checks and carries results into stops. `claude/.claude/skills/code/phase-end-block.md` includes them in the phase handoff.

`claude/.claude/skills/_shared/review-loop.md` assigns the review-base lookup to one already selected reviewer on its first code review, except at branch close. It returns feedback from reviewers and fix coders separately from findings. `claude/.claude/skills/review/SKILL.md` and `claude/.claude/skills/review-findings/SKILL.md` relay it on either outcome. `claude/.claude/skills/refactor/SKILL.md` and `claude/.claude/skills/close-branch/SKILL.md` surface the finder and coder feedback, even with no findings.

## Evidence

A prior trial required a response for every function and narrowed review. This procedure asks for one line per lookup, not per function. The search is required, not reuse. Candidates can differ in behavior, and a silent report does not rule out duplication.

## Result

In the local walkthrough, staged, unstaged, untracked and already committed changes worked against the appropriate base. TypeScript, Rust and SQL controls each surfaced the related helper or CTE. A missing base and missing-only or ignored-only paths failed visibly. The trial instruction distinguishes a successful run with no evidence from an incomplete one. The 187 focused tests and full lint passed. These checks establish the handoff procedure, not an improvement in reuse or a recall estimate.

## Watch

Read the trial lines for specific useful leads, misleading pairs and independent misses. Watch for incomplete scans, excess time or lost independent findings. The report is not a finding, a veto, an instruction to consolidate, or a substitute for checking behavior.

## Back-out

Revert the command, handoff instructions and anchors together. No stored state or settings to migrate.
