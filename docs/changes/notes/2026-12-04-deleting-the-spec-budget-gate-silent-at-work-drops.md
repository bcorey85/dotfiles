---
type: "Change"
change_type: "removed"
title: "Deleting the spec-budget gate, silent at work, drops its word ceilings"
description: "The spec-budget gate (hard word ceilings on the eng-spec planning tree) fired 97,023 times at work since 2026-08-31 and spoke twice; deleting it removes a PreToolUse hook from every Write/Edit call and the ceilings with it."
generated: {"by": "claude-code/glm-5.3", "at": "2026-12-04T19:25:58-06:00"}
seq: 13
kind: "user-rule"
components: ["script/spec-budget-gate"]
evidence: ["census"]
watches: []
test: ""
asked: "2026-12-04: the user ruled the spec-budget gate dropped after a survey of dormant self-inflicted toolkit scripts"
proof: []
unmeasured: "No edit-watch metric reads per-script hook fires. The visible check is the spec-budget registration row disappearing from hook-fires.txt once work pulls this change; the gate never blocked a recorded run there."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Deleted `gates/spec_budget_gate.py` and `tests/scripts/test_spec_budget_gate.py`. The PreToolUse registration is
gone from `claude/.claude/settings.json` and `pi/.pi/agent/settings.json` (removed through `tools/settings_hook.py`),
the omp security-bridge comment no longer names the gate, and the spec-budget cases are dropped from
`tests/scripts/test_import_guard.py` and `tests/scripts/test_review_fixes.py`. No agent, skill, script or settings
entry names the gate. The work intake's census scripts keep the name so historical rows still credit.

## Evidence

Census. Work `hook-fires.txt`, transcripts modified since 2026-08-31: 97,023 fires, 2 spoke. No row for the gate in
the review-queue block-rule table, and `security-hook-block-log.jsonl` holds no spec-budget block.

## Result

Every Write/Edit call skips one hook. The eng-spec planning tree loses its RESIDENT (1500) and TOTAL (8700) word
ceilings, so edits to it are no longer denied on size.

## Watch

None: see `unmeasured`.

## Back-out

`git revert` the commit.
