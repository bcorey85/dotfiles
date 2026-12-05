---
type: "Change"
change_type: "fixed"
title: "Clear master CI blockers: deduplicate run_git and shape_rust_sql helpers, update herdr lane close test"
description: "Deduplicate run_git into script_utils, deduplicate shape_rust_sql tokenizer helpers, and update test_herdr_lane_resume for base_branch credit."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T23:48:26-06:00"}
seq: 24
kind: "fix"
components: ["script/deferred-push-check", "script/git-preflight", "skill/refactor", "script/herdr-worktree-prune"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_herdr_lane_resume.py::EntrylessCloseTest.test_close_removes_a_lane_merged_into_a_linked_integration_worktree_with_its_plan_files"
---

## Change

Fixes three CI blockers on `master`:
1. Moved the duplicate `run_git` helper shared by `claude/.claude/scripts/review/deferred_push_check.py` and `claude/.claude/scripts/tools/git_preflight.py` into `claude/.claude/scripts/lib/script_utils.py`.
2. Extracted shared `_skip_ws_and_line_comment` and `_scan_common_token` helpers in `claude/.claude/skills/refactor/scripts/shape_rust_sql.py` so `duplicate-check` passes.
3. Updated `test_close_removes_a_lane_merged_into_a_linked_integration_worktree_with_its_plan_files` in `tests/scripts/test_herdr_lane_resume.py` to record `--base-branch integration` and `--base-commit`, matching `2fd0a1cb2`'s stricter `base_branch` credit rule.

## Evidence

`tests/duplicate_code.py` exits 0, `tests/lint.sh` passes, `test_deferred_push_check.py` (16/16), `test_duplicate_code.py` (11/11), `test_shape_clones.py` (60/60), and `test_herdr_lane_resume.py` (107/107) all pass.

## Result

`script-tests.yml` passes `duplicate-check` and `test_herdr_lane_resume.py` cleanly on `master`.

## Watch

-

## Back-out

Revert this commit.
