---
type: "Change"
change_type: "fixed"
title: "herdr-worktree-prune credits linked branches only by lane base_branch and allows empty gitlinks"
description: "Record optional base_branch on lane entries so prune credits a linked branch only for lanes recorded on it, and allow removing clean worktrees whose only 160000 entries are empty gitlinks with no modules dir."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T23:08:37-06:00"}
seq: 20
kind: "fix"
components: ["script/herdr-worktree-prune"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_herdr_worktree_prune.py::LinkedIntegrationMergeTest::test_a_plain_worktree_descending_from_linked_integration_keeps_integration_while_recorded_lane_credits_it"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `claude/.claude/scripts/lib/lane_entries.py`, `claude/.claude/scripts/tools/lanes.py`, `scripts/.local/bin/herdr-worktree`:
  - Add optional `base_branch` field to lane entries (`--base-branch` on `lanes.py add`, populated by `herdr-worktree`).
- `scripts/.local/bin/herdr-worktree-prune`:
  - `credited_worktrees` credits a linked worktree branch only when the judged tree's lane entry records `base_branch` equal to that branch, preventing a plain worktree descending from a linked integration branch from causing the integration branch to be deleted.
  - `check_tree_state` allows 160000 index entries that are empty folders (or absent) when the worktree's git dir has no `modules` directory, while still keeping any populated submodule; `remove_one` uses `git worktree remove --force --force` only for trees with such empty gitlinks after all other checks pass.

## Evidence

- Branch-wide review of `weekend-toolkit-fixes-v3` found that a plain worktree descending from a linked integration branch caused prune to treat the integration branch as merged and delete it.
- Closing `agent-evals` lanes failed with `holds a submodule:` because `agent-evals` tracks 16 empty gitlinks with no `.gitmodules` or `modules` directory.

## Result

Integration branches stay kept when plain worktrees descend from them while lanes recorded with `base_branch` still credit them, and clean `agent-evals` lane worktrees with empty gitlinks pass `--check` and remove cleanly.

## Watch

None: covered by `tests/scripts/test_herdr_worktree_prune.py`.

## Back-out

Revert the `base_branch` option and `credited_worktrees`/gitlink changes in `lane_entries.py`, `lanes.py`, `herdr-worktree`, and `herdr-worktree-prune`.
