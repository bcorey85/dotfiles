---
type: "Change"
change_type: "fixed"
title: "Keep whole scripts CLAUDE.md under standing ruling and allow paired test files in scope guard"
description: "Keep any edit to scripts/CLAUDE.md under the orchestrating session's standing ruling, and let a fix pass edit a test file paired with a source module named by a finding."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T10:29:18-06:00"}
seq: 4
kind: "fix"
components: ["script/review-loop-ruled", "shared/review-loop"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_review_loop_scope_guard.py::ScopeGuardTest.test_a_paired_test_file_for_a_module_named_by_a_finding_stays"
queue: ["review-loop-keeps-only-owner-line-edits-to-the", "review-loop-stops-on-a-critical-blocker-when-a-fix"]
---

## Change

- Removed the `owner_lines_only` filter and pre-pass text check in `review/review_loop_ruled.py` so any edit to `claude/.claude/scripts/CLAUDE.md` stands under the orchestrating session's standing ruling (while other `CLAUDE.md` files stay user-only and reverted).
- Extended `PassScope.holds` in `review/review_loop_scope_guard.py` with `paired_source_name` so a fix pass that a finding directs at `<m>.<ext>` may also edit its paired test file (`test_<m>.<ext>`, `<m>_test.<ext>`, `<m>.test.<ext>`, `<m>.spec.<ext>`) without triggering a scope-guard put-back and critical-blocker stop.
- Synced `tests/folder_ceilings.json` for `lib` (`73927b0da` merged before the ratchet) and `review` (+6 lines for the paired-test check).

## Evidence

census

## Result

`bash tests/lint.sh`, `python3 tests/duplicate_code.py`, `test_review_loop_ruled.py` (184/184), and `test_review_loop_scope_guard.py` (100/100) pass.

## Watch

-

## Back-out

-
