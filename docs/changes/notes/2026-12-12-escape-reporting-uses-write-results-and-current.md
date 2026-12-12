---
type: "Change"
change_type: "fixed"
title: "Escape reporting uses write results and current row fields"
description: "Escape reports distinguish write failures from logged rows, and audits read present-day escape fields."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T10:51:33-06:00"}
seq: 11
kind: "procedure-rule"
components: ["skill/escape", "skill/review-findings", "skill/refactor", "skill/audit", "skill/stage"]
evidence: ["reproduction"]
watches: []
proof: ["The 2026-12-12 targeted command run passed the primary/text row split, unwritable text stream, and strict escape append cases in test_log_escape.py and test_append_jsonl_row.py. `refactor_flow.py simplify-prep` printed the complexity-reviewer run row in test_refactor_flow.py.", "On 2026-12-12 `python3 claude/.claude/scripts/telemetry/log_escape.py --help` showed --findings and no gate argument; `sh claude/.claude/scripts/tools/rule-anchors.sh check` exited 0."]
---

## Change

Use the qualifying credit boundary, confirm writes only from output, offer one unlogged guard per class group, and leave gate fields out of the escape call in `claude/.claude/skills/stage/SKILL.md`. Audit grades from primary rows, legacy gate comparisons only on legacy rows, and plan-review or simplify activity from review-findings rather than escape counts.

## Evidence

The 2026-12-12 targeted command run passed the primary/text row split, unwritable text stream, and strict escape append cases in test_log_escape.py and test_append_jsonl_row.py. `refactor_flow.py simplify-prep` printed the complexity-reviewer run row in test_refactor_flow.py.

## Result

Escape reports distinguish write failures from logged rows, and audits read present-day escape fields.

## Watch

-

## Back-out

Revert the changed paths together.
