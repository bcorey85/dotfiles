---
type: "Change"
change_type: "fixed"
title: "full_check reports not run when a single-part Quality check misses the diff"
description: "full_check returns not run with a note naming the untouched changed part instead of running and reporting passed when a resolved Quality check command stays inside one subfolder and the diff touches only another."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T20:27:39-06:00"}
seq: 14
kind: "fix"
components: ["script/full-check", "script/check-parts"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_full_check.py::ResolvedPartMismatchTest::test_frontend_only_quality_check_on_backend_only_diff_is_not_run_with_note"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`lib/check_parts.py` adds `command_part_folders()` and `uncovered_diff_parts()` over `shell_steps.placed_commands()` and runner directory flags (`npm --prefix`, `pnpm -C/--dir`, `yarn --cwd`, `make -C/--directory`, `uv --directory/--project`, `poetry -C/--directory`). When every step of a resolved check command stays inside one or more repo subfolders and none of the non-notes changed paths against `--base` lie under them, `review/full_check.py` skips running the mismatched command, writes an unsatisfied receipt (`satisfied=False`), returns `not run (the check covers <covered>, not <untouched>)`, and prints a `note:` line (also fed into `fault_note()`) naming the untouched part. Whole-repo commands, runs without `--base`, notes-only diffs, and diffs touching at least one covered folder run as before.

## Evidence

Unit test `test_frontend_only_quality_check_on_backend_only_diff_is_not_run_with_note` in `tests/scripts/test_full_check.py` runs `full_check.py --base HEAD` with a machine-local `Quality check` entry scoped to `frontend` on a `backend`-only diff and verifies `not run` (never `passed`), the `note:` naming `backend`, and that the frontend command did not run.

## Result

The new test passes in 0.11 s, `tests/lint.sh` (including the C901 complexity gate on `full_check.py`) and `tests/duplicate_code.py` pass, and the full script test suite (`bash tests/run.sh`) passes.

## Watch

Next backend-only review run on a repo with a frontend-only `Quality check` entry: `full_check` reports `not run` naming the backend part instead of `passed`.

## Back-out

Revert the `uncovered_diff_parts` helpers in `claude/.claude/scripts/lib/check_parts.py`, the pre-run check in `claude/.claude/scripts/review/full_check.py`, and the test in `tests/scripts/test_full_check.py`.
