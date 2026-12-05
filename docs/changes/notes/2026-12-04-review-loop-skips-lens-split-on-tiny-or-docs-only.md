---
type: "Change"
change_type: "fixed"
title: "Review loop skips lens split on tiny or docs-only diffs and scopes UI lenses to UI files"
description: "Skip the two-reviewer lens split on tiny or docs-only diffs, and send backend lenses instead of UI/CSS lenses when no UI file is in the diff."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T23:07:21-06:00"}
seq: 20
kind: "fix"
components: ["script/review-loop-plan"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_review_loop_script.py::ReviewLoopScriptTest::test_first_round_plan_skips_lens_split_for_tiny_or_docs_diffs_and_scopes_ui_lenses_to_ui_files"
---

## Change

- `claude/.claude/scripts/lib/source_paths.py`: added `UI_SUFFIXES`, `UI_FOLDERS`, and `is_ui_path(path)` to identify UI/frontend files (component/markup/stylesheet suffixes or scripts under UI folders).
- `claude/.claude/scripts/review/review_loop_plan.py`:
  - Added `LENS_SPLIT_MIN_LINES = 10` and `should_split_lenses`: round-one review splits into two lensed `code-reviewer`s only when there are multiple files, at least 10 added counted source lines, and the diff is not docs-only.
  - Added `BACKEND_LENS_A` (callers, state, and failure paths) and `BACKEND_LENS_B` (inputs, data, and contracts), plus `lenses_for_paths`: diffs with no UI files get backend lenses without UI/CSS/layout wording; diffs with any UI file keep `LENS_A` and `LENS_B` unchanged.

## Evidence

- Hillclimb run `11da15ff8f47` showed Python-only diffs receiving UI/CSS lenses (`a631833d`, `ab5a6c4b`, `a1d0b83a`), and branch reviews sending two Opus lens reviewers on 3-line prompt wording diffs and one-word fixes (~680k tokens per tiny round).

## Result

Tiny (<10 counted source lines) and docs-only diffs plan one `code-reviewer`; multi-file backend diffs plan two reviewers with backend lenses; multi-file UI diffs keep the existing UI lenses.

## Watch

None: covered by deterministic unit tests in `tests/scripts/test_review_loop_script.py`.

## Back-out

Revert `should_split_lenses`, `lenses_for_paths`, `BACKEND_LENS_A`, `BACKEND_LENS_B` in `claude/.claude/scripts/review/review_loop_plan.py` and `is_ui_path` in `claude/.claude/scripts/lib/source_paths.py`.
