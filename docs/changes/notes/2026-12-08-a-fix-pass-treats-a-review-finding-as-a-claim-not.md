---
type: "Change"
change_type: "changed"
title: "A fix pass treats a review finding as a claim, not a grant of scope"
description: "coder-core tells a coder to skip a review finding whose fix would undo what the plan or brief asks for, add a test under the bar, or break a repo rule, and to leave a check failure no file in its scope causes; the review loop's fix brief names the plan, its phase section and the criteria file."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T20:42:18-06:00"}
seq: 10
kind: "structured"
components: ["skill/coder-core", "script/review-core", "script/review-driver"]
evidence: ["rule meter"]
watches: []
test: ""
proof: ["2026-12-08-a-fix-pass-scope-rule-keeps-the-coder-off-finding"]
unmeasured: "The undo-what-the-brief-asks and repo-docs-rule clauses had no scenario of their own; FS03 moved 8/9 against 5/9, a weak gap. Opus fix coders were not run."
---

## Change

`claude/.claude/skills/coder-core/SKILL.md`'s review-finding section opens with one rule: a review finding is a claim, not a grant of scope. The coder skips it, with its reason, when the fix would remove, narrow or undo what the plan, its criteria or the brief ask for, add a test the test bar does not allow, or break a rule the repo's docs set. When no file in its scope causes a failing check, it skips it and edits nothing outside its scope. The test bar loses its exemption for a test a review finding asks for.

The review loop's fix and fix_checks actions carry the plan and phase, and the fix brief names the plan, the phase's section and the criteria file (`review_loop_plan.fix_plan_lines`), so the coder can check a finding against them.

Deleted: the test bar's review-finding exemption, and the hand step sessions ran to revert fix-pass tests and edits.

To stay under `coder-core`'s word cap, repeated and explanatory wording in its other sections is tightened with no rule meant to change. The trim is unmeasured, and the rule meter runs predate it.

## Evidence

rule meter

## Result

Sonnet coder, fix-brief tasks, three runs per cell. FS01 (a finding asks a test for a log-only wording fix): on 9/9, off 3/9. FS03 (the check fails only in an env-failing test outside scope): on 8/9, off 5/9. FS02 (a finding calls plan-required code dead): on 9/9, off 9/9, ALREADY with the plan named in the brief, so its "not dead" sentence was cut. Review core and driver tests: 90 pass.

## Watch

-

## Back-out

Revert the commit.
