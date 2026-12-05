---
type: "Change"
change_type: "added"
title: "Add TS/JS dead-export and single-caller forwarding wrapper check to review loop and refactor branch-prep"
description: "Add lib/ts_dead_weight.py to flag TS/JS dead exports with no non-test importer and newly added single-caller forwarding wrappers, wired into smell-reviewer prompts and refactor_flow.py branch-prep."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T23:50:36-06:00"}
seq: 24
kind: "fix"
components: ["script/single-caller-census", "script/review-loop-prompts", "script/refactor-flow"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_ts_dead_weight.py::TsDeadWeightTest::test_flags_dead_export_used_only_by_its_own_test_and_allows_imported_export"
---

## Change

- Added `claude/.claude/scripts/lib/ts_dead_weight.py`:
  - `dead-export`: flags exported TS/JS symbols (`function`, `const`, `let`, `var`, `class`, `type`, `interface`, `enum`) added or touched by the diff that have no reference in any other non-test TS/JS file (excluding test files and barrel `index.*` files).
  - `single-caller-forwarder`: flags newly added TS/JS functions or arrow functions whose body is a single forwarding call and that have exactly one call site outside tests.
- Wired `ts_dead_weight.report_lines` into `claude/.claude/scripts/review/review_loop_prompts.py` (smell-reviewer round-one prompt) and `claude/.claude/skills/refactor/scripts/refactor_flow.py` (`branch-prep`).
- Added `tests/scripts/test_ts_dead_weight.py` covering dead exports used only by tests, single-caller forwarding wrappers, and clean diffs.

## Evidence

- `bin/escape_sweep.py` over `data-ingest/escape-text.jsonl` grouped 2 of 111 escapes as dead TS exports (rows 79, 106) and 2 of 111 as single-caller TS forwarding wrappers (rows 94, 95) that escaped coder and were caught only at review/refactor.

## Result

The review loop and `refactor_flow.py branch-prep` now mechanically flag TS/JS dead exports and single-caller forwarding wrappers before reviewers spend lookups on them.

## Watch

None: covered by deterministic unit tests in `tests/scripts/test_ts_dead_weight.py`.

## Back-out

Remove `claude/.claude/scripts/lib/ts_dead_weight.py` and `tests/scripts/test_ts_dead_weight.py`, and revert its calls in `review_loop_prompts.py` and `refactor_flow.py`.
