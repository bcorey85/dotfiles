# Plan review round 1, shard B (Phases 2-5)

VERDICT: NEEDS CHANGES (1 blocker, 3 gap)

- BLOCKER: Phase 2 step 6 commits the bump onto the caller's HEAD. A rerun then reads the new pin and prints `is at`,
  never `already pins`, and a run by hand moves the user's local default branch. Fix: build the commit without
  touching HEAD or the index.
- GAP: the workflow passes TAG and DRY_RUN as env, but the script contract defines only flags. A dropped DRY_RUN goes
  unseen, and the string "false" could read as a dry run.
- GAP: no repo is named for the script to act on (cwd, or the repo holding the script). If it is the repo holding the
  script, the demo pushes to the real remote.
- GAP: Phase 3's claim about entryless_close is false. Prune (`herdr-worktree-prune:261`, `list_worktrees(None)[0]`)
  is a second reader of the porcelain first entry, and the plan does not name it.
- NIT: main_checkout_of has no caller. NIT: the new test does not assert --cwd. NIT: test_post_merge_hook.py is listed
  but no check runs it.
