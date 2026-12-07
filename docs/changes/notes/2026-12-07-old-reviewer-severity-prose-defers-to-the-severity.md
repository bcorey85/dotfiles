---
type: "Change"
change_type: "changed"
title: "Old reviewer severity prose defers to the severity core"
description: "reviewer-calibration, code-reviewer, test-reviewer and close-branch drop their own severity bars and defer to severity-core.md and its packs; the code and smell packs share one never-firing-guard rule, an ask keeps its defect's level, and the test pack maps every test-intent verdict."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T00:11:38-06:00"}
seq: 1
kind: "user-rule"
components: ["shared/reviewer-calibration", "agent/code-reviewer", "agent/test-reviewer", "skill/close-branch", "shared/severity-core"]
evidence: ["user rule", "bench"]
watches: []
test: ""
asked: "2026-12-07: resolve every conflict between the old reviewer severity prose and the severity core before landing, and fix the two pack gaps the review found"
unmeasured: "The reworded lines defer to the bench-graded core; the rule meter has no scenario for a deferral line and was not run on them."
---

## Change

- `reviewer-calibration.md`: the Anchor grades by the core and pack; an unconfirmed premise is an `ask` (core Gate); Disposition takes its level from the core's ladder; `blocker` = must-fix on that ladder; Self-Check question 1 asks which ladder rule sets the level.
- `code-reviewer.md` (and its opencode port's four-line bar): the four-line bar becomes the core's impact bar, a miss that no should-fix rule in the core or pack matches is left out, never a `nit`; Step 2's query-cost list is graded by the code pack; Step 3 grades dead weight and taste by the smell pack.
- `test-reviewer.md` (and port): drop what the test pack's drop_floor names, a leftover is a `nit`; a must-fix finding carries `[blocker]`.
- `close-branch`: blocking = must-fix by the core; non-blocking = every should-fix and nit.
- Packs: a guard that cannot fire is smell:S3 only (code:N drops it, code hands it to smell); `[smell] ask` keeps its defect's level; the test pack maps `CULL-COVERED`, `REQUIRES-MUTATION`, `UNVERIFIABLE`, `PINS-BUG` and a non-acceptance `WEAK`, and test:S4 covers a standalone test binary; smell:S6 grades comment noise (the opencode code-reviewer reads the smell pack for `[comment-noise]`); an unverified premise is an `ask` throughout reviewer-calibration, and the Self-Check score line exempts an agent with no pack (complexity-reviewer keeps each finding that clears its own floors); audit/review.md checks `[blocker]` against the core's must-fix rules.
- opencode smell-reviewer port: dead weight with a reference count is a `fix`.

## Evidence

User rule, 2026-12-07, after the lane reported 11 conflicts between the old prose and the core.

## Result

Bench in place of rule-meter runs (user ruling 2026-12-07, relayed by agent-evals-e8): off arm, the old ticket-bound rubric on rawkit run 1: the two graders split 7 vs 1 on M1+M3 calls, at most 1 of 7 agreed. On arm, the shipped kit-v4 (byte-identical to these files): round 4 held-out set, 21 of 23 agreed (kappa 0.83); round 1 regrade, 15 of 15 agreed (kappa 1.00).

rule-anchors check clean. Rule meter not run on the deferral lines (unmeasured).

## Watch

Share of review-loop findings tagged `[blocker]`, and of nits, before and after.

## Back-out

Revert this commit: the old severity prose returns beside the core.
