# Four herdr lane script queue items

Source: ~/agent-evals/queue/herdr-worktree-fork-bases-a-lane-on-a-local-branch.md
Source: ~/agent-evals/queue/herdr-worktree-warns-when-the-base-lacks-commits.md
Source: ~/agent-evals/queue/herdr-lane-resume-close-leaves-the-named-lane-s.md
Source: ~/agent-evals/queue/herdr-tests-fail-when-mise-cannot-reach-nodejs-org.md

## Context

### 1. herdr-worktree fork bases a lane on a local branch behind its upstream

herdr-worktree --fork ran from a main checkout whose local base branch sat 117 commits behind its upstream and held
unpushed commits from other sessions. The lane started on that stale base; resetting and force-pushing were denied, so
the lane was re-cut from the upstream tip and the first remote branch was left for the user to delete. Cost about
0.9M tokens plus a stranded branch.

### 2. herdr-worktree warns when the base lacks commits already on the default branch

2026-11-28: lanes fix/ask-outcome-row-scope and fix/review-resume-overturned-ask were branched with `--base origin/weekend-toolkit-fixes` (be9a5807d), which lacked 2cf6d8e60. CI failed on 9 tests in test_lane_status.py. The orchestrator's diagnosis is that 2cf6d8e60 fixed those tests; that was inferred, not rerun at the base. Each lane needed a merge, a user push and a second run. Orchestrator blocks 3762-3829: 11 calls, 9 min, 1,250,191 tokens (inside the window priced on the suites-on-GitHub item). Ask lane block 1985: 11 calls, 2 min, 1,243,203 tokens. `--base` (lines 102-122, 191-199, 257-263) takes any ref with no check against the default branch.

Lets the toolkit delete: nothing.

### 3. herdr-lane-resume close leaves the named lane's worktree when its branch was dropped or merged only into an integration branch

On 2026-11-27, two lane closes each ran a sweep that kept the named lane's own worktree: one branch was ruled dropped and one was merged into weekend-toolkit-fixes-v3, not master. Both needed a hand `git worktree remove` and a pane close. The same sweep also removed another, already merged worktree and deleted its local branch, which the close never said it would do.

### 4. herdr tests fail when mise cannot reach nodejs.org

In a full suite run, 55 tests failed: test_herdr_lane_resume (45), test_herdr_worktree_watch (7), test_herdr_wake_limited (2) and test_herdr_lane_sweep (1). mise timed out fetching the node@lts version list and printed WARN lines into a script's output. jq then failed to parse that output, and herdr-lane-resume exited 1. The same four files pass with MISE_OFFLINE=1: 205 tests OK.

## Done when

- A test in tests/scripts runs herdr-worktree against a repo whose base branch is behind its upstream, and the script either bases the lane on the upstream tip or refuses with a message naming the gap. It fails today and passes after.
- A test that fails before and passes after: herdr-worktree with a `--base` that lacks commits on origin's default branch prints the count and the base, still creates the worktree, and prints nothing when the base holds them all.
- `--close <name>` removes the named lane's worktree when the tree is clean and the branch is pushed, whether or not the branch is merged, and it prints what it removed. It touches no other lane unless a flag asks it to. Tests cover a dropped branch, a branch merged into an integration branch, and a dirty tree that is kept.
- With the network blocked, the four files pass with no MISE_OFFLINE set by the caller. The test harness or the scripts set it themselves.
