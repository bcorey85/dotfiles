---
type: "Change"
change_type: "fixed"
title: "plan check fails a closing phase with no section; eng-spec names the format files by full path"
description: "plan_check.py check now fails a Phase Status entry with no ## Phase N section for closing phases too, and eng-spec's spec-writing step names plan-format.md and closing-phases.md by full path."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T11:27:29-06:00"}
seq: 1
kind: "fix"
components: ["script/plan-format", "skill/eng-spec"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_plan_check.py::test_closing_phase_entries_with_no_section_fail_the_check"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`plan_format.parse_plan` exempted closing phases (Refactor pass, Test audit, Verify pass, Recap, Close pass) from the missing-section failure. The exemption is gone: only a moved phase may list a Phase Status entry with no `## Phase N` section. Eng-spec phase 6 step 16 now names `~/.claude/skills/_shared/plan-format.md` and `~/.claude/skills/_shared/closing-phases.md` by full path beside the spec template; one redundant pointer to step 16b was cut to stay under the resident word ceiling. The missing decision format file needs no edit: eng-spec names none, since 7259008ec folded that format into `eng-spec/phases/5-decisions.md` (Choice and Trade-off fields), so the reference is already dropped.

## Evidence

census

## Result

Every closing-phase entry in the real plans under `~/dev/*/docs/plans` and the dotfiles plans has its section (no entry lacks its section across `~/dev/*/docs/plans` and the dotfiles `docs/plans`; the count varies with overlapping checkouts), so the stricter check breaks no real plan. The new CLI test and the reworked parse test fail with the exemption and pass without it.

## Watch

—

## Back-out

Restore `and not entry["closing"]` in the missing-section condition of `parse_plan`.
