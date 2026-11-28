---
type: "Change"
change_type: "fixed"
title: "A refused lane worktree remove names the plan files it already deleted"
description: "herdr-worktree-prune deletes a lane's untracked plan files before git worktree remove; when the remove then refuses, its failed line now lists those files, so a kept tree is not reported as untouched."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T10:46:04-06:00"}
seq: 1
kind: "fix"
components: ["script/herdr-worktree-prune", "script/hook-input", "script/settings-hook"]
evidence: ["review"]
watches: []
test: "tests/scripts/test_herdr_worktree_prune.py::test_a_refused_worktree_remove_names_the_plan_files_already_deleted"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`delete_plan_files` returns the names it removed and any failure. `remove_one` adds `; plan files already deleted: <names>` to the `failed` line when `git worktree remove` refuses after files were deleted. `lib/hook_input.refusal_reason` skips the gate tag only when the reason already opens with a `[name] ` tag, not for any reason starting with `[`. `settings_hook.py`'s docstring now says an entry with the same command and `--if` but other options exits 1. A stale comment in `review_fix_asks.py` is gone, and `shell_command.runs_through_launcher` moves below the constants block.

## Evidence

The branch-wide code review of weekend-toolkit-fixes-v3 against master, 2026-11-28.

## Result

The prune and hook_input tests pass with the new cases.

## Watch

None: the failed line is read by the person closing the lane, and no count tracks it.

## Back-out

Revert the commit.
