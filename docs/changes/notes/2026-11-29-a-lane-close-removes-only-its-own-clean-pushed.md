---
type: "Change"
change_type: "changed"
title: "A lane close removes only its own clean, pushed worktree"
description: "herdr-lane-resume --close removes the named lane's worktree when it is clean and pushed, merged or not, and touches no other lane unless --prune is given."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T05:03:47-06:00"}
seq: 5
kind: "fix"
components: ["script/herdr-lane-resume", "script/herdr-worktree-prune", "script/herdr-lane-sweep"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_herdr_lane_resume.py::CloseRemovalTest::test_close_removes_a_dropped_pushed_lane_and_prints_path_branch_and_entry"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`herdr-worktree-prune --remove <path> [--lane <name>] [--wait <seconds>]` removes one worktree: it needs a clean tree and every commit on a head origin lists now, and checks again right before the removal. `--check` judges by the same close rules. `herdr-lane-resume --close` runs the check before it closes a workspace, then the removal, and only then drops the lane entry. It prints the path, the branch and the entry it removed. `--close --prune <name>` also runs the old sweep of merged worktrees. An unmerged branch is kept locally. When the branch is merged and the closing lane has an entry for the tree, a close deletes the lane's untracked plan files only if the entry records a base commit that differs from the branch tip and the branch's reflog holds a commit, cherry-pick, revert, `am` or clean merge of its own that the tip still contains (an ancestor of the tip, or older than a finished rebase, one by `git pull --rebase` included); a lane that only fast-forwarded or reset its commit away, an entry with no base commit, or a reflog that is absent or unreadable keeps the files as `uncommitted changes`. With no entry for the tree, a merged branch's plan files are deleted as before. When a removal deleted plan files, `--remove` prints `deleted plan files: <names>` after the `removed` line. `herdr-lane-sweep` says `closed` after a failed close only when the entry and the folder are both gone.

## Evidence

On 2026-11-27 two closes kept the named lane's own worktree (one branch dropped, one merged only into an integration branch), and the same sweep removed another lane's worktree and branch without saying so.

## Result

The 16 tests CloseRemovalTest had at 0dc5b55e9 fail on the scripts of d3355f7c6 and pass on the new ones. Five later tests (a merge into a local-only branch, a detached head, a submodule, an ignored and an untracked nested repository) pass on the new scripts and were not run on the old ones.

## Watch

Read the next close of a dropped lane: it prints the three removed items and no other worktree goes.

## Back-out

Revert the Phase 3 and Phase 4 commits together: the close calls `--remove`.

