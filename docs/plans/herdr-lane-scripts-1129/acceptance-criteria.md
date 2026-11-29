# Acceptance Criteria — herdr-lane-scripts-1129

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — A test in tests/scripts runs herdr-worktree against a repo whose base branch is behind its upstream, and the script either bases the lane on the upstream tip or refuses with a message naming the gap. It fails today and passes after.
- **AC2** — A test that fails before and passes after: herdr-worktree with a `--base` that lacks commits on origin's default branch prints the count and the base, still creates the worktree, and prints nothing when the base holds them all.
- **AC3** — `--close <name>` removes the named lane's worktree when the tree is clean and the branch is pushed, whether or not the branch is merged, and it prints what it removed. It touches no other lane unless a flag asks it to. Tests cover a dropped branch, a branch merged into an integration branch, and a dirty tree that is kept.
- **AC4** — With the network blocked, the four files pass with no MISE_OFFLINE set by the caller. The test harness or the scripts set it themselves.
- **AC5** — A lane whose base branch is both behind its upstream and holds unpushed commits is refused before anything changes, and the message names both counts and the two ways forward.
- **AC6** — A `--base` the caller names is never moved or refused for being behind.
- **AC7** — A lane close keeps the worktree, changes nothing, closes no workspace and exits nonzero with the reason when the tree is dirty, the branch has commits that are not on origin (including a branch merged only into a local integration branch or whose remote copy was deleted), or the check cannot reach origin.
- **AC8** — A close keeps a clean, pushed lane, with its reason and a nonzero exit, when it has a stash, is locked, detached, on the default branch, holds a submodule or an ignored nested repository, the caller stands inside it, a process or agent is still in it after a bounded wait, under plain herdr a workspace with no checkout path carries its folder's name (refused before any workspace closes), or another lane entry names the same path.
- **AC9** — A close of an unmerged pushed lane removes the worktree, keeps the local branch and says so.
- **AC10** — A close whose main checkout is gone while the worktree folder remains is refused with the entry kept.
- **AC11** — The lane entry is dropped only after the worktree is gone; a removal that fails leaves the entry and names the rerun command.
- **AC12** — The lane sweep reports a lane as closed only when the close succeeded or the entry and folder are both gone, and reports `kept <name>: <reason>` otherwise.
- **AC13** — A warning on a helper's stderr no longer breaks a lane close or the worktree watch, and a real failure still prints its reason.
