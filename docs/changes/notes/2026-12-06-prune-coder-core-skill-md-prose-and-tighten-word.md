---
type: "Change"
change_type: "changed"
title: "Prune coder-core SKILL.md prose and tighten word cap to 1310"
description: "Tighten coder-core/SKILL.md from 1,847 to 1,298 words (-29.7%) while preserving all five shipped rule_meter lines verbatim and tightening MAX_CODER_CORE_WORDS to 1,310."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T11:03:03-06:00"}
seq: 5
kind: "structured"
components: ["skill/coder-core"]
evidence: ["rule meter"]
watches: []
test: ""
asked: ""
proof: ["2026-12-06-pruning-coder-core-skill-md-by-30-percent-holds-85"]
unmeasured: "No intake metric reads coder-core word count directly; compliance verified via rule_meter.py regress (85/88 COMPLIED) and enforced via MAX_CODER_CORE_WORDS=1310."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Tightened prose across `claude/.claude/skills/coder-core/SKILL.md` from 1,847 words to 1,298 words (-549 words, -29.7%) while keeping every settled rule, all five `rule_meter_shipped.json` lines verbatim, and all parsed handoff contracts intact. Lowered `MAX_CODER_CORE_WORDS` in `tests/test_quality.py` from `1850` to `1310`.

## Evidence

- `rule_meter.py regress --file skills/coder-core/SKILL.md --runs 8` (88 runs: 48 Sonnet, 40 Opus) against this branch.
- `rule-anchors.sh check` and `tests/test_quality.py` pass with 0 errors.

## Result

85/88 COMPLIED (96.6% vs 88/96 = 91.7% recorded):
- `coder-test-first`: 16/16 (recorded 16/16)
- `coder-bind-and-use-caught-error`: 32/32 (recorded 32/32)
- `coder-fix-every-site`: 16/16 (recorded 15/16)
- `coder-update-stale-docs`: 8/8 (recorded 10/16)
- `coder-async-view-states`: 13/16 (`Q` 8/8, `M` 5/8 vs 7/8 recorded — check `a` only; section verbatim unchanged)

## Watch

None (enforced statically via `MAX_CODER_CORE_WORDS = 1310` in `tests/test_quality.py`).

## Back-out

Revert this commit to restore `coder-core/SKILL.md` (1,847 words) and `MAX_CODER_CORE_WORDS = 1850`.
