---
type: "Change"
change_type: "fixed"
title: "The fix skill puts source and Aikido on the launch and hands back when every launch is refused"
description: "The fix skill passes source, Aikido comments and the PR to the launch, runs the printed packet command with only --escape added, and hands back the no-review and no-reply lines when every launch is refused."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T15:25:44-06:00"}
seq: 3
kind: "fix"
components: ["skill/fix", "skill/code"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_guidance_rules.py::GuidanceRulesTest.test_fix_hands_back_the_no_review_and_no_reply_lines_when_every_launch_is_refused"
---

## Change

skills/fix/SKILL.md step 1 launches with `--source <conversation|cc|handoff>`, `--aikido` and `--pr`; step 2 runs the printed packet command with only `--escape` added; a rule says that when every launch is refused and the call cannot be fixed, no packet runs and the hand-back holds the no-review line and, for Aikido comments, the no-reply line. skills/code/SKILL.md resume launches with `--source conversation`. The rule-anchor rows of both skills are re-hashed and scripts/CLAUDE.md names the owners of the new lines. No opencode copy exists for these skills.

## Evidence

Not run by hand. The gate runs tests/scripts/test_guidance_rules.py and tests/scripts/test_code_skill_text.py, and `rule-anchors.sh check` reads the new hashes. The FX03 rule-meter run was not run: it needs a new detector and scenario in ~/agent-evals, which this pass did not write.

## Result

The skill text carries both marker lines the fix-fork gate reads, and the resume launch names its source.

## Watch

None.

## Back-out

Revert the change.
