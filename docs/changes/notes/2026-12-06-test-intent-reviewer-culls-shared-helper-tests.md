---
type: "Change"
change_type: "added"
title: "Test-intent reviewer culls shared-helper tests repeated at callers"
description: "test-intent-reviewer Step 4 (and test-reviewer Step 5 via delegation) names shared-helper-at-caller as an explicit cull shape so callers get at most one wiring test."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T15:49:52-06:00"}
seq: 11
kind: "structured"
components: ["agent/test-intent-reviewer", "agent/test-reviewer"]
evidence: ["rule meter"]
watches: ["cull-shared-helper-at-caller"]
proof: ["2026-12-06-only-one-of-six-test-keeping-cull-rules-clears"]
unmeasured: "Multi-layer duplicate and redundant-table-row cull shapes were already complied with 3/3 without new prose; coder rules and standalone trivial/mock-args culling did not clear KEEP (the latter lost 0/1/7 on blind quality) and did not ship."
impact: {"metric": "tokens", "before": 4294, "after": 3179, "unit": "median output tokens", "finding": "2026-12-06-only-one-of-six-test-keeping-cull-rules-clears"}
overlap: "reviewer-likely-bug-bar-escapes watches code-reviewer behavior-defect findings; this change touches only test-intent-reviewer cull checks on shared-helper duplication."
---

## Change

`agents/test-intent-reviewer.md` Step 4 (which `agents/test-reviewer.md` Step 5 already delegates to) gains one sentence naming `shared-helper-at-caller` as a cull shape: a shared helper or base class is tested once where it lives, not at each caller, and a caller gets at most one wiring test.

## Evidence

rule meter

## Result

Opus neutral runs: compliance rose from 3/8 to 7/8 (+50 points), blind Sonnet quality held even (3 wins, 2 ties, 3 losses), and median output tokens fell 26% (4294 to 3179).

## Watch

`cull-shared-helper-at-caller` in `edit-watches.json`: tracks branch cull rate against the 18% baseline and review escapes per review run.

## Back-out

Remove the `shared-helper-at-caller` sentence from `agents/test-intent-reviewer.md` Step 4 and revert its row in `docs/rule-anchors.md`.
