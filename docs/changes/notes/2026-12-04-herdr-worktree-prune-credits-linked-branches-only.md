---
type: "Change"
change_type: "fixed"
title: "herdr-worktree-prune credits linked branches only for recorded lane base and allows empty gitlinks"
description: "Record base_branch in lane entries so prune credits a linked branch only when it is the judged lane's base, and allow removing clean worktrees whose 160000 gitlinks are all empty folders with no modules dir."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T23:17:40-06:00"}
seq: 21
kind: "fix"
components: ["script/herdr-worktree-prune"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_herdr_worktree_prune.py::LinkedIntegrationMergeTest::test_plain_child_of_linked_integration_keeps_it_while_recorded_lane_credits_it"
---

## Change

- `claude/.claude/scripts/lib/lane_entries.py`, `claude/.claude/scripts/tools/lanes.py`, `scripts/.local/bin/herdr-worktree`: added optional `base_branch` field and `--base-branch` flag, populated automatically from the base ref when `herdr-worktree` opens a lane.
- `scripts/.local/bin/herdr-worktree-prune`:
  - `credited_worktrees` now credits a non-open-lane linked worktree branch only when the judged worktree has a lane entry recording that branch as its `base_branch`, so a plain worktree descending from a linked integration branch no longer causes the integration branch to be deleted as merged.
  - `check_gitlinks` allows clean worktrees whose `160000` index entries are all empty folders with no `<git-dir>/modules` folder (passing `--force` to `git worktree remove` only for those trees after all checks pass), while keeping any populated or real submodule.

## Evidence

- Branch-wide review of `weekend-toolkit-fixes-v3` caught that a plain worktree `C` descending from a linked integration branch `I` could cause `herdr-worktree-prune` to treat `I` as merged into `C`.
- `herdr-lane-resume --close` on `agent-evals` lanes failed with `holds a submodule` on all 16 empty gitlink folders tracked without `.gitmodules`.

## Result

Plain child worktrees no longer cause linked integration branches to be deleted, recorded lanes still credit their integration base, and clean `agent-evals` lane worktrees with empty gitlinks close cleanly while real submodules remain protected.

## Watch

None: covered by deterministic unit tests in `tests/scripts/test_herdr_worktree_prune.py`.

## Back-out

Revert the `base_branch` additions in `lane_entries.py`, `lanes.py`, `herdr-worktree`, and the `credited_worktrees` / `check_gitlinks` changes in `herdr-worktree-prune`.
